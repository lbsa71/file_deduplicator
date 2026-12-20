"""Review undated originals. Suggestions are disposable, decisions are portable."""

import io
import json
import re
import threading
from datetime import UTC, datetime
from pathlib import PurePosixPath

from fastapi import Request
from fastapi.responses import JSONResponse
from photoflow.metadata import valid_date
from PIL import Image

from . import studio_ai
from .core import Conflict
from .query import VIDEO_EXTENSIONS, approximate_date
from .workspace import labels

QUEUES = ("inbox", "dates", "people", "junk", "reviewed", "archived")
EMBEDDED = {
    "H264:DateTimeOriginal": "Video recording time",
    "XMP-photoshop:DateCreated": "XMP creation date",
    "XMP-xmp:CreateDate": "XMP file creation",
    "Composite:GPSDateTime": "GPS clock",
}
STAMP = re.compile(
    r"(?<!\d)((?:19|20)\d{2})[-_]?([01]\d)[-_]?([0-3]\d)"
    r"(?:[ T_-]([0-2]\d)[.:_-]?([0-5]\d)[.:_-]?([0-5]\d))?(?!\d)"
)
JUNK_NAME = re.compile(
    r"^(?:screen[ _-]?(?:shot|capture)|skärmavbild|skärmbild)\b|^screenshot_",
    re.IGNORECASE,
)


def date_hints(record):
    """Report clues independently, including conflicts. Never use mtime or export dates."""
    hints = []

    def add(value, source):
        if value and not any(h["value"] == value for h in hints):
            hints.append({"value": value, "source": source})

    embedded = record["stages"].get("embedded_metadata", {}).get("result", {})
    for key, source in EMBEDDED.items():
        raw = embedded.get(key)
        if not isinstance(raw, str):
            continue
        if key == "H264:DateTimeOriginal":
            raw = raw.removesuffix(" DST")
        value = valid_date(raw)
        if value and value[:10] not in ("1970-01-01", "2001-01-01", "1904-01-01"):
            add(value, source)
    for occurrence in record["sources"]:
        name = occurrence["original_filename"]
        if match := STAMP.search(name):
            year, month, day, hour, minute, second = match.groups()
            value = f"{year}-{month}-{day}"
            if hour:
                value += f"T{hour}:{minute}:{second}"
            add(valid_date(value), "Original filename")
        if match := re.match(r"^video-(1\d{9})(?:[ (._-]|$)", name, re.IGNORECASE):
            value = datetime.fromtimestamp(int(match[1]), UTC)
            add(value.isoformat().replace("+00:00", "Z"), "Video filename · UTC")
        parent = PurePosixPath(occurrence["original_relative_path"]).parent.name
        if match := re.fullmatch(
            r"(?:Photos from )?((?:19|20)\d\d)", parent, re.IGNORECASE
        ):
            add(match[1], "Source folder")
    return hints


def content_key(record):
    return f"{studio_ai.RECIPE}:{record['file']['sha256']}:{record['resolved'].get('display_rotation', 0)}"


def web_source(record):
    return any(
        re.search(r"(?:-filer|_files|\.files)$", part, re.IGNORECASE)
        for part in PurePosixPath(
            record["sources"][0]["original_relative_path"]
        ).parent.parts
    )


def small_web_graphic(record):
    if not web_source(record):
        return False
    info = record["stages"].get("embedded_metadata", {}).get("result", {})
    for prefix in ("File", "PNG"):
        size = [
            str(info.get(prefix + ":Image" + axis, "")) for axis in ("Width", "Height")
        ]
        if all(re.fullmatch(r"[1-9][0-9]{0,2}", v) and int(v) <= 256 for v in size):
            return True
    return False


def status(record):
    choice = record.get("studio", {})
    if choice.get("sha256") == record["file"]["sha256"] and choice.get("status") in (
        "reviewed",
        "archived",
    ):
        return choice["status"]
    return "inbox"


def protect(record, hints):
    meta = record["resolved"]
    return bool(
        hints
        or record.get("studio")
        or record["overrides"]
        or meta.get("favorite") is not False
        or any(meta.get(k) != [] for k in ("albums", "people", "tags"))
        or any(meta.get(k) for k in ("title", "description", "capture_time"))
        or PurePosixPath(record["file"]["relative_path"]).suffix.lower()
        in VIDEO_EXTENSIONS
    )


def index_item(db, record, day, media_type):
    ident = record["record_id"]
    state = status(record)
    if (
        record.get("lifecycle") == "trashed"
        or not record["file"].get("sha256")
        or not record["file"].get("fingerprint")
        or (day and state == "inbox")
    ):
        db.execute("DELETE FROM studio_items WHERE id=?", (ident,))
        return
    meta = record["resolved"]
    name = record["sources"][0]["original_filename"]
    hints = [] if day else date_hints(record)
    protected = protect(record, hints)
    details = {
        "name": name,
        "media": media_type,
        "hints": hints,
        "protected": protected,
        "web": web_source(record),
        "web_graphic": not protected and small_web_graphic(record),
        "folder": PurePosixPath(
            record["sources"][0]["original_relative_path"]
        ).parent.name,
        "date": meta.get("capture_time") or approximate_date(record),
        "people": meta.get("people", []),
        "tags": meta.get("tags", []),
        "favorite": meta.get("favorite") is True,
        "screenshot": bool(JUNK_NAME.search(name)),
    }
    db.execute(
        "INSERT OR REPLACE INTO studio_items VALUES(?,?,?,?)",
        (ident, state, content_key(record), json.dumps(details)),
    )


def current(library, record):
    file = record["file"]
    if (
        not library.available()
        or record.get("duplicate_of")
        or record.get("lifecycle") == "trashed"
        or not file.get("sha256")
        or not file.get("fingerprint")
        or (status(record) == "inbox" and record["resolved"].get("capture_time"))
    ):
        raise Conflict(
            "Photo changed or unavailable. Refresh Studio or rescan the library."
        )
    try:
        file["fingerprint"] = library.preview_signature(file)
    except FileNotFoundError:
        raise Conflict("Original missing. Rescan the library.") from None


def check_date(value):
    if not isinstance(value, str) or len(value) <= 10:
        return studio_ai.valid_day(value)
    if not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?", value
    ) or not valid_date(value):
        raise ValueError("Use a calendar date, optionally followed by T and a time")
    return value


def cached(library, key):
    with library.db() as db:
        row = db.execute(
            "SELECT suggestion FROM studio_ai WHERE content=?", (key,)
        ).fetchone()
    return studio_ai.validate(json.loads(row[0])) if row else None


def apply_review(library, record, review):
    """Called under the same writer lock as revision validation and metadata updates."""
    current(library, record)
    decision = review.get("decision")
    allowed = {"decision"}
    if decision == "keep":
        allowed.update(("date", "people", "tags"))
    if set(review) - allowed or decision not in (
        "keep",
        "archive",
        "auto_archive",
        "archive_web",
        "reopen",
    ):
        raise ValueError("Invalid review decision")
    meta = record["resolved"]
    state = status(record)
    choice = {"sha256": record["file"]["sha256"], "status": "reviewed"}
    if state == "archived" and decision != "reopen":
        raise Conflict("Restore this item before editing")
    if estimate := approximate_date(record):
        choice["approximate"] = estimate
    changes = {}
    if decision == "keep":
        for key in ("people", "tags"):
            if key in review:
                merged = labels(meta.get(key, []) + labels(review[key]))
                if merged != meta.get(key, []):
                    changes[key] = merged
        if "date" in review:
            value = check_date(review["date"])
            if len(value) < 10:
                if meta.get("capture_time"):
                    raise Conflict(
                        "Reset the exact date in the viewer before setting an estimate"
                    )
                choice["approximate"] = value
            else:
                changes["capture_time"] = value
                choice.pop("approximate", None)
    elif decision == "reopen":
        if state == "inbox":
            raise Conflict("Already in review")
        if not meta.get("capture_time"):
            choice["status"] = "inbox"
    else:
        if decision == "archive_web":
            if (
                state != "inbox"
                or protect(record, date_hints(record))
                or not small_web_graphic(record)
                or cached(library, content_key(record))
            ):
                raise Conflict("Local web graphic criteria not met")
            choice["rule"] = "small-web-graphic"
        if decision == "auto_archive":
            suggestion = cached(library, content_key(record))
            if (
                state != "inbox"
                or protect(record, date_hints(record))
                or not suggestion
                or not studio_ai.eligible(suggestion)
            ):
                raise Conflict("Automatic archive criteria not met")
            choice.update(rule=suggestion["category"], recipe=studio_ai.RECIPE)
        choice["status"] = "archived"
    record["studio"] = choice
    return changes


class Studio:
    def __init__(self, library, media):
        self.library = library
        self.media = media
        self.analyze = studio_ai.ask_helper
        self.lock = threading.Lock()

    def queue(self, queue, offset, limit, admin):
        if queue not in QUEUES or offset < 0 or not 1 <= limit <= 50:
            raise ValueError("Invalid review queue or page")
        counts = dict.fromkeys(QUEUES, 0)
        items = []
        with self.library.db() as db:
            db.execute("BEGIN")
            people = [
                r[0]
                for r in db.execute("""
                SELECT value FROM query_labels JOIN listing USING(id)
                WHERE facet='people' AND trashed=0 AND duplicate=0
                GROUP BY value ORDER BY count(*) DESC,value LIMIT 500""")
            ]
            for r in db.execute("""
                SELECT s.id,l.revision,s.status,s.details,a.suggestion
                FROM studio_items s JOIN listing l ON l.id=s.id
                LEFT JOIN studio_ai a ON s.content=a.content
                WHERE l.trashed=0 AND l.duplicate=0"""):
                state = r["status"]
                counts[state] += 1
                if state != "inbox" and queue != state:
                    continue
                item = json.loads(r["details"])
                ai = (
                    studio_ai.validate(json.loads(r["suggestion"]))
                    if r["suggestion"]
                    else None
                )
                if ai and ai["date"] and not item["date"]:
                    item["hints"].append(
                        {"value": ai["date"], "source": "Visible date · AI", "ai": True}
                    )
                junk = (
                    ai["category"] in ("screenshot", "blank", "document")
                    if ai
                    else item["screenshot"] or item["web"]
                )
                groups = [state]
                if state == "inbox":
                    if item["hints"]:
                        groups.append("dates")
                    if item["people"] or (ai and ai["people"] == "present"):
                        groups.append("people")
                    if junk:
                        groups.append("junk")
                    for group in groups[1:]:
                        counts[group] += 1
                if queue in groups:
                    item["web_graphic"] = item["web_graphic"] and not ai
                    auto = bool(ai and studio_ai.eligible(ai) and not item["protected"])
                    item.update(
                        id=r["id"],
                        revision=r["revision"],
                        ai=ai,
                        auto_archive=auto,
                        junk=junk,
                    )
                    items.append(item)
        items.sort(
            key=lambda i: (
                not (i["auto_archive"] or i["web_graphic"])
                if queue == "junk"
                else False,
                not i["hints"],
                not i["favorite"],
                i["junk"],
                i["folder"].casefold(),
                i["name"].casefold(),
                i["id"],
            )
        )
        return {
            "counts": counts,
            "items": items[offset : offset + limit],
            "people": people,
            "ai_enabled": admin and studio_ai.SOCKET.is_socket(),
        }

    def suggest(self, ident, revision):
        if not self.lock.acquire(blocking=False):
            raise Conflict("Another preview is being analyzed. Try again shortly.")
        try:
            record, _ = self.library.checked(ident, revision)
            current(self.library, record)
            if status(record) != "inbox":
                raise Conflict("Analyze an unreviewed item")

            def result(suggestion):
                return {
                    "suggestion": suggestion,
                    "auto_archive": studio_ai.eligible(suggestion)
                    and not protect(record, date_hints(record)),
                }

            key = content_key(record)
            previous = cached(self.library, key)
            if previous:
                return result(previous)
            path, state = self.media.variant(record, 512)
            if state == "pending":
                return JSONResponse({"pending": True}, status_code=202)
            if not path:
                raise ValueError("Preview unavailable")
            with Image.open(path) as image:
                if max(image.size) > 512:
                    raise ValueError("Invalid preview size")
                pixels = image.convert("RGB")
                pixels.info.clear()
                preview = io.BytesIO()
                pixels.save(preview, format="JPEG", quality=85)
            if preview.tell() > studio_ai.MAX_BYTES:
                raise ValueError("Preview too large")
            suggestion = studio_ai.validate(self.analyze(preview.getvalue()))
            self.library.checked(ident, revision)
            current(self.library, record)
            with self.library.db() as db:
                db.execute(
                    "INSERT OR REPLACE INTO studio_ai VALUES(?,?)",
                    (key, json.dumps(suggestion)),
                )
            return result(suggestion)
        finally:
            self.lock.release()


def install_studio(app, library, media, session, revision):
    studio = app.state.studio = Studio(library, media)

    @app.get("/api/v1/studio")
    def queue(req: Request, queue: str = "inbox", offset: int = 0, limit: int = 16):
        user = session(req, 2)
        return studio.queue(queue, offset, limit, user["role"] >= 3)

    @app.post("/api/v1/studio/{ident}/review")
    def review(ident: str, req: Request, body: dict):
        user = session(
            req,
            3 if body.get("decision") in ("auto_archive", "archive_web") else 2,
            True,
        )
        result = library.metadata(
            ident, revision(req), {}, [], user["username"], review=body
        )
        return {"id": ident, "revision": result["revision"], "status": status(result)}

    @app.post("/api/v1/studio/{ident}/analyze")
    def analyze(ident: str, req: Request):
        session(req, 3, True)
        return studio.suggest(ident, revision(req))
