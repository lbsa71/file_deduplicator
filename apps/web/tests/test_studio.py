"""Studio runs against synthetic media. No real library or network required."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient
from photoflow.metadata import resolve
from photoflow.model import Record
from photoflow_web.app import create_app
from photoflow_web.core import atomic
from PIL import Image


class StudioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "library"
        atomic(
            self.root / ".photoflow/library.json",
            {"schema_version": 2, "library_id": "test"},
        )
        self.role = 3
        self.app = create_app(
            self.root,
            self.root.parent / "state",
            auth=lambda _: {"ok": True, "uid": 99},
            role_resolver=lambda _: self.role,
        )
        self.lib = self.app.state.library
        self.client = TestClient(self.app, base_url="https://testserver")
        self.addCleanup(self.client.close)
        self.headers = {"Origin": "https://testserver"}
        self.headers["X-CSRF-Token"] = self.client.post(
            "/api/v1/auth/login",
            headers=self.headers,
            json={"username": "editor", "password": "test"},
        ).json()["csrf"]

    def add(self, name="IMG_1234.jpg", *, parent="inbox", embedded=None, **values):
        path = f"{parent}/{name}"
        record = Record.create(str(uuid4()), "test", path)
        photo = self.root / path
        photo.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (50, 50), (23, 24, 25)).save(photo, "JPEG")
        record.file.update(
            sha256=hashlib.sha256(photo.read_bytes()).hexdigest(),
            fingerprint=self.lib.fs.stat(path).to_dict(),
        )
        record.data["overrides"].update(values)
        record.data["stages"]["embedded_metadata"] = {
            "input_key": "test",
            "completed_at": "2021-01-02",
            "result": embedded or {},
        }
        record.data["resolved"] = resolve(record)
        sidecar = Path(str(photo) + ".photo.json")
        atomic(sidecar, record.data)
        self.lib.put_index(record.data, sidecar)
        return self.lib.get(record.id)

    def queue(self, queue="inbox", **params):
        response = self.client.get("/api/v1/studio", params={"queue": queue, **params})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def post(self, row, action="review", **kwargs):
        return self.client.post(
            "/api/v1/studio/" + (row.get("id") or row["record_id"]) + "/" + action,
            headers={**self.headers, "If-Match": row["revision"]},
            json=kwargs,
        )

    def test_partial_takeout_never_processed_or_listed_even_after_failed_import(self):
        stage = ".takeout-20261109T094604Z-partial-gdvx56_h"
        old = self.add(parent=stage + "/Takeout")
        (self.root / old["file"]["relative_path"]).unlink()
        live = self.add("live.jpg", parent=stage)
        real = self.add(parent="inbox/takeout-20261109T094604Z")
        ordinary = self.add(parent="inbox/" + stage)
        self.lib.rebuild()
        self.assertEqual(
            {i["id"] for i in self.lib.listing()["items"]},
            {real["record_id"], ordinary["record_id"]},
        )
        self.assertNotIn(live["file"]["relative_path"], self.lib.fs.list_files())
        self.assertIn(ordinary["file"]["relative_path"], self.lib.fs.list_files())
        self.assertTrue((self.root / live["file"]["relative_path"]).exists())
        self.assertTrue(
            Path(str(self.root / old["file"]["relative_path"]) + ".photo.json").exists()
        )

    def test_real_date_sources_rank_before_unknown_without_faking_precision(self):
        self.add(
            "no.jpg",
            embedded={
                "System:FileModifyDate": "2026:03:04 15:03:03",
                "QuickTime:CreateDate": "0000:00:00 00:00:00",
                "Composite:GPSDateTime": "1970:01:01 00:00:00Z",
            },
        )
        self.add("ignore.jpg", capture_time="2021-01-02", people=["Ellen"])
        self.add(
            "movie.mts",
            embedded={"H264:DateTimeOriginal": "2019:03:15 11:10:00+02:00 DST"},
        )
        self.add(
            "image.png", embedded={"XMP-photoshop:DateCreated": "2017:08:15 13:15:16"}
        )
        self.add("video-1514764800 (1).mp4")
        self.add("IMG_20190229_131516.jpg")
        self.add("IMG_20200229_131516.jpg")
        self.add("scan.jpg", parent="inbox/2016")
        queue = self.queue()
        self.assertEqual(queue["counts"]["inbox"], 7)
        self.assertEqual(queue["counts"]["dates"], 5)
        self.assertIn("Ellen", queue["people"])
        self.assertTrue(queue["items"][0]["hints"])
        self.assertEqual(
            {x["hints"][0]["value"] for x in self.queue("dates")["items"]},
            {
                "2019-03-15T11:10:00+02:00",
                "2017-08-15T13:15:16",
                "2018-01-01T00:00:00Z",
                "2020-02-29T13:15:16",
                "2016",
            },
        )
        self.assertEqual(len(self.queue(limit=2, offset=2)["items"]), 2)
        self.assertEqual(self.client.get("/api/v1/studio?queue=bad").status_code, 422)

    def test_archive_is_local_reversible_and_never_uses_trash(self):
        item = self.add(tags=["Travel"], people=["Ellen"])
        response = self.post(item, decision="archive")
        self.assertEqual(response.status_code, 200, response.text)
        self.lib.rebuild()
        self.assertEqual(self.lib.listing()["total"], 0)
        self.assertEqual(self.lib.facets()["date_unknown"], 0)
        self.assertEqual(self.lib.matching(), [])
        self.assertEqual(self.lib.listing(trash=True)["total"], 0)
        archived = self.queue("archived")["items"][0]
        self.assertEqual(self.post(item, decision="reopen").status_code, 409)
        self.assertEqual(self.post(archived, decision="reopen").status_code, 200)
        self.assertEqual(self.lib.listing()["total"], 1)
        self.assertEqual(
            self.lib.get(item["record_id"])["resolved"]["tags"], ["Travel"]
        )
        self.assertFalse((self.root / ".photoflow/photo-decisions").exists())

    def test_review_is_durable_and_additive(self):
        first = self.add(people=["Ellen"], tags=["Trip"])
        self.assertEqual(
            self.post(
                first,
                decision="keep",
                date="2016-03",
                people=["Ellen", "Jo"],
                tags=["Beach"],
            ).status_code,
            200,
        )
        self.lib.rebuild()
        self.assertFalse(self.queue()["items"])
        reviewed = self.queue("reviewed")["items"][0]
        self.assertEqual(reviewed["date"], "2016-03")
        self.assertIsNone(self.lib.listing()["items"][0]["metadata"]["capture_time"])
        self.assertEqual(
            self.post(reviewed, decision="keep", date="2016-03-17").status_code, 200
        )
        self.assertEqual(self.lib.facets()["date_unknown"], 0)
        saved = self.lib.get(first["record_id"])
        self.assertEqual(saved["resolved"]["people"], ["Ellen", "Jo"])
        self.assertEqual(saved["resolved"]["tags"], ["Trip", "Beach"])
        self.assertEqual(saved["resolved"]["capture_time"], "2016-03-17")
        self.assertEqual(self.queue("reviewed")["items"][0]["date"], "2016-03-17")

    def test_review_requires_current_media_and_authority(self):
        item = self.add()
        self.role = 1
        self.assertEqual(self.post(item, decision="archive").status_code, 403)
        self.role = 2
        self.assertEqual(
            self.post(item, decision="keep", date="2018-02-30").status_code, 422
        )
        self.assertEqual(
            self.post(item, decision="keep", date="2018-14").status_code, 422
        )
        self.assertEqual(
            self.post(item, decision="archive", people=["Me"]).status_code, 422
        )
        self.assertEqual(self.post(item, decision="trash").status_code, 422)
        self.assertEqual(self.post(item, "analyze").status_code, 403)
        (self.root / item["file"]["relative_path"]).write_bytes(b"changed")
        self.assertEqual(self.post(item, decision="keep").status_code, 409)

    def test_ai_preview_is_optional_cached_and_protected(self):
        item = self.add()
        studio = self.app.state.studio
        studio.analyze = Mock(
            return_value={
                "category": "blank",
                "confidence": "high",
                "people": "none",
                "date": None,
                "reason": "Uniform frame",
                "tags": [],
            }
        )
        rendered = self.root.parent / "preview.webp"
        Image.new("RGB", (512, 300)).save(rendered, exif=b"secret")
        studio.media.variant = Mock(return_value=(rendered, "ready"))
        self.assertEqual(self.post(item, "analyze").status_code, 200)
        self.assertNotIn(b"secret", studio.analyze.call_args.args[0])
        self.assertEqual(self.post(item, "analyze").status_code, 200)
        self.assertEqual(studio.analyze.call_count, 1)
        self.assertEqual(self.lib.get(item["record_id"]), item)
        junk = self.queue("junk")["items"][0]
        self.assertTrue(junk["auto_archive"])
        self.assertEqual(self.post(item, decision="auto_archive").status_code, 200)
        self.assertEqual(self.queue("archived")["counts"]["archived"], 1)
        for i, overrides in enumerate(
            (
                {"favorite": True},
                {"people": ["Jo"]},
                {"albums": ["Wedding"]},
                {"tags": ["Important"]},
            )
        ):
            protected = self.add(f"img{i}.jpg", **overrides)
            self.assertEqual(
                self.post(protected, decision="auto_archive").status_code, 409
            )
        movie = self.add("movie.mp4")
        self.assertEqual(self.post(movie, decision="auto_archive").status_code, 409)
        self.assertEqual(self.queue()["counts"]["inbox"], 5)

    def test_local_rule_only_archives_small_unprotected_saved_web_graphics(self):
        small = {"PNG:ImageWidth": 256, "PNG:ImageHeight": 256}
        folder = "inbox/example-filer/map"
        item = self.add("tile.png", parent=folder, embedded=small)
        blocked = [
            self.add("unknown.png", parent=folder),
            self.add(
                "big.png", parent=folder, embedded={**small, "PNG:ImageHeight": 768}
            ),
            self.add("tile.png", parent="inbox/photos", embedded=small),
            self.add("tile2.png", parent=folder, embedded=small, favorite=True),
            self.add("IMG_20200809.png", parent=folder, embedded=small),
        ]
        queue = self.queue("junk")
        self.assertEqual(len(queue["items"]), 5)
        self.assertEqual(
            [r["id"] for r in queue["items"] if r["web_graphic"]], [item["record_id"]]
        )
        self.assertEqual(self.post(item, decision="archive_web").status_code, 200)
        for row in blocked:
            self.assertEqual(self.post(row, decision="archive_web").status_code, 409)
        restored = self.queue("archived")["items"][0]
        self.assertEqual(self.post(restored, decision="reopen").status_code, 200)
        self.assertFalse(any(i["web_graphic"] for i in self.queue("junk")["items"]))

    def test_model_and_decision_are_invalidated_when_content_changes(self):
        item = self.add()
        self.assertEqual(self.post(item, decision="keep", date="2014").status_code, 200)
        now = self.lib.get(item["record_id"])
        now.pop("revision")
        now["file"]["sha256"] = "5" * 64
        atomic(Path(str(self.root / now["file"]["relative_path"]) + ".photo.json"), now)
        self.lib.rebuild()
        self.assertEqual(self.queue()["items"][0]["date"], "")

    def test_partial_dates_survive_rebuild_sort_and_match_only_containing_ranges(self):
        item = self.add("month.jpg")
        self.add("old.jpg", capture_time="2003-01-02")
        self.assertEqual(
            self.post(item, decision="keep", date="2014-07").status_code, 200
        )
        self.lib.rebuild()
        self.assertEqual(
            self.lib.listing()["items"][0]["metadata"]["approximate_date"], "2014-07"
        )
        self.assertEqual(self.lib.facets()["date_unknown"], 0)
        self.assertEqual(
            self.lib.listing(filters={"from": "2014-01-01", "to": "2014-12-31"})[
                "total"
            ],
            1,
        )
        self.assertEqual(
            self.lib.listing(filters={"from": "2014-07-01", "to": "2014-07-31"})[
                "total"
            ],
            1,
        )
        self.assertEqual(self.lib.listing(filters={"from": "2014-07-05"})["total"], 0)
        self.assertEqual(
            self.lib.listing(filters={"from": "2014-01-01", "to": "2014-07-12"})[
                "total"
            ],
            0,
        )
        year = self.add("year.jpg")
        self.assertEqual(self.post(year, decision="keep", date="2014").status_code, 200)
        self.assertEqual(
            self.lib.listing(filters={"from": "2014-01-01", "to": "2014-12-31"})[
                "total"
            ],
            2,
        )
        self.assertEqual(
            self.lib.listing(filters={"from": "2014-07-01", "to": "2014-07-31"})[
                "total"
            ],
            1,
        )
        self.assertEqual(self.lib.listing(filters={"date": "unknown"})["total"], 0)

    def test_ai_requires_live_revision_and_csrf_and_never_uses_missing_media(self):
        item = self.add()
        studio = self.app.state.studio
        studio.analyze = Mock()
        path = "/api/v1/studio/" + item["record_id"] + "/analyze"
        self.assertEqual(self.client.post(path, json={}).status_code, 403)
        self.assertEqual(
            self.client.post(path, headers=self.headers, json={}).status_code, 428
        )
        self.assertEqual(
            self.post({**item, "revision": "stale"}, "analyze").status_code, 409
        )
        (self.root / item["file"]["relative_path"]).unlink()
        self.assertEqual(self.post(item, "analyze").status_code, 409)
        self.assertEqual(self.post(item, decision="archive").status_code, 409)
        studio.analyze.assert_not_called()

    def test_pending_render_never_analyzes_and_changed_revision_discards_result(self):
        item = self.add()
        studio = self.app.state.studio
        studio.analyze = Mock()
        studio.media.variant = Mock(return_value=(None, "pending"))
        self.assertEqual(self.post(item, "analyze").status_code, 202)
        studio.analyze.assert_not_called()
        preview = self.root.parent / "preview.webp"
        Image.new("RGB", (512, 300)).save(preview)
        studio.media.variant.return_value = (preview, "ready")

        def changed(_):
            self.lib.metadata(
                item["record_id"], item["revision"], {"tags": ["New"]}, [], "editor"
            )
            return {
                "category": "blank",
                "confidence": "high",
                "date": None,
                "people": "none",
                "tags": [],
                "reason": "Nothing visible",
            }

        studio.analyze.side_effect = changed
        self.assertEqual(self.post(item, "analyze").status_code, 409)
        self.assertIsNone(self.queue()["items"][0]["ai"])

    def test_studio_decisions_reject_invalid_portable_state(self):
        item = self.add()
        for choice in (
            None,
            {},
            {"status": "archived", "sha256": "unknown"},
            {
                "status": "reviewed",
                "sha256": item["file"]["sha256"],
                "approximate": "2020-15",
            },
        ):
            item["studio"] = choice
            with self.assertRaises(ValueError):
                Record.parse(Record(item).to_bytes(), self.lib.id)

    def test_changed_inode_requires_identical_content_before_preview_and_review(self):
        item = self.add()
        ident = item["record_id"]
        media = self.app.state.studio.media
        item.pop("revision")
        item["file"]["fingerprint"]["inode"] += 1
        path = self.root / item["file"]["relative_path"]
        sidecar = Path(str(path) + ".photo.json")
        atomic(sidecar, item)
        self.lib.rebuild()
        queued = self.queue()["items"][0]
        self.assertIn(media.variant(item, 256)[1], ("pending", "ready"))
        media.pool.shutdown()
        self.assertEqual(media.variant(item, 256)[1], "ready")
        self.assertEqual(
            self.post(queued, decision="keep", date="2012").status_code, 200
        )
        saved = self.lib.get(ident)
        self.assertEqual(saved["file"]["fingerprint"]["inode"], path.stat().st_ino)
        self.assertEqual(saved["file"]["sha256"], item["file"]["sha256"])

    def test_changed_inode_with_wrong_hash_never_renders_or_sends(self):
        item = self.add()
        ident = item["record_id"]
        item.pop("revision")
        item["file"]["fingerprint"]["inode"] += 1
        item["file"]["sha256"] = "1" * 64
        path = self.root / item["file"]["relative_path"]
        atomic(Path(str(path) + ".photo.json"), item)
        self.lib.rebuild()
        queued = self.queue()["items"][0]
        studio = self.app.state.studio
        studio.analyze = Mock()
        self.assertEqual(self.post(queued, "analyze").status_code, 409)
        self.assertEqual(self.post(queued, decision="archive").status_code, 409)
        with self.assertRaises(ValueError):
            studio.media.variant(item, 256)
        self.assertEqual(self.lib.get(ident)["revision"], queued["revision"])
        studio.analyze.assert_not_called()
