import React, { useEffect, useRef, useState } from "react";
import { labels, reviewPayload, runAnalysis, dateProposals } from "./studio.js";
import "./studio.css";

const queues = {
  inbox: "To review",
  dates: "Date clues",
  people: "People",
  junk: "Possible junk",
  reviewed: "Reviewed",
  archived: "Archive",
};
const empty = {
  inbox: "All undated photos and videos have been reviewed.",
  dates: "No outstanding date clues. Try To review for the remaining items.",
  people:
    "No unreviewed people tags or positive detections. Add names in To review, or analyze a selection.",
  junk: "No current screenshot, blank frame or document suggestions.",
  reviewed:
    "Saved items appear here, including those with only a year or month.",
  archived:
    "Archived photos will appear here. You can restore them at any time.",
};
const pageSize = 16;
const blank = { date: "", people: "", tags: "" };
const formatDate = (value) => value.replace("T", " ").replace(/Z$/, " UTC");
const display = (n) => n.toLocaleString();

function Options({ items, value, onChange }) {
  const values = labels(value);
  return (
    <div className="studio-options">
      {items
        .filter((t) => !values.includes(t))
        .map((item) => (
          <button
            type="button"
            key={item}
            onClick={() => onChange([...values, item].join(", "))}
          >
            + {item}
          </button>
        ))}
    </div>
  );
}

function DateDialog({ rows, Thumb, close, save }) {
  const dialog = useRef(null);
  const [picked, setPicked] = useState(rows);
  useEffect(() => {
    dialog.current.showModal();
  }, []);
  return (
    <dialog
      className="studio-dialog studio-dates"
      ref={dialog}
      onCancel={close}
    >
      <h3>Check suggested dates</h3>
      <p>
        These items have one local date clue each. Uncheck any that look wrong.
        Saving marks the checked items reviewed.
      </p>
      <div className="studio-date-list">
        {rows.map((r) => (
          <label key={r.id}>
            <input
              type="checkbox"
              checked={picked.includes(r)}
              onChange={(e) =>
                setPicked(
                  e.target.checked
                    ? [...picked, r]
                    : picked.filter((t) => t.id !== r.id),
                )
              }
            />
            <Thumb id={r.id} level={256} />
            <span>
              {r.name}
              <small>{r.hints[0].source}</small>
            </span>
            <strong>{formatDate(r.hints[0].value)}</strong>
          </label>
        ))}
      </div>
      <div className="studio-buttons">
        <button onClick={close}>Cancel</button>
        <button
          disabled={!picked.length}
          className="studio-save"
          onClick={() => save(picked)}
        >
          Save {picked.length} suggested dates
        </button>
      </div>
    </dialog>
  );
}

function AnalyzeDialog({ count, enabled, close, run }) {
  const dialog = useRef(null);
  const [auto, setAuto] = useState(false);
  useEffect(() => {
    dialog.current.showModal();
  }, []);
  return (
    <dialog ref={dialog} onCancel={close} className="studio-dialog">
      <h3>Analyze with OpenAI</h3>
      {enabled ? (
        <>
          <p>
            Send {count} selected {count === 1 ? "preview" : "previews"} to
            OpenAI for date clues, scene tags and signs of people or junk. This
            uses your paid API account.
          </p>
          <p>
            Each image is reduced to 512 pixels or less. Videos use one frame.
            No filenames, saved tags or metadata are sent. Images may still show
            private details.
          </p>
          <label className="studio-auto">
            <input
              type="checkbox"
              checked={auto}
              onChange={(e) => setAuto(e.target.checked)}
            />{" "}
            Auto-archive obvious junk in this selection
          </label>
          <p>
            Only high-confidence blank frames and screenshots without people,
            date clues or existing curation qualify. Videos stay in review. You
            can restore items in Archive.
          </p>
        </>
      ) : (
        <p>
          The optional vision helper is offline. Ask the server administrator to
          configure PhotoFlow Studio with an OpenAI API key. Local date clues
          and editing work offline.
        </p>
      )}
      <div className="studio-buttons">
        <button onClick={close}>{enabled ? "Cancel" : "Close"}</button>
        {enabled && (
          <button className="studio-save" onClick={() => run(auto)}>
            Analyze {count} {count === 1 ? "preview" : "previews"}
          </button>
        )}
      </div>
    </dialog>
  );
}

export function Studio({ api, Thumb, admin }) {
  const [queue, setQueue] = useState("inbox"),
    [data, setData] = useState(null);
  const [offset, setOffset] = useState(0),
    [index, setIndex] = useState(0);
  const [draft, setDraft] = useState(blank),
    [selected, setSelected] = useState([]);
  const [busy, setBusy] = useState(""),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const [showDates, setShowDates] = useState(false);
  const [showAI, setShowAI] = useState(false),
    [analyzing, setAnalyzing] = useState(false);
  const [recent, setRecent] = useState([]),
    [lastDate, setLastDate] = useState("");
  const [playing, setPlaying] = useState(false);
  const dateRef = useRef(null),
    peopleRef = useRef(null),
    stripRef = useRef(null);
  const stop = useRef(false),
    serial = useRef(0);
  const rows = data?.items || [],
    item = rows[index],
    count = data?.counts[queue] || 0;
  const targets = selected.length
    ? rows.filter((row) => selected.includes(row.id))
    : item
      ? [item]
      : [];
  const batch = targets.length > 1,
    archived = queue === "archived",
    reviewed = queue === "reviewed";
  const canAnalyze = targets.filter((t) => !t.ai).length;
  const dirty = Object.values(draft).some(Boolean);
  const discard = () => !dirty || confirm("Discard the unsaved changes?");
  const update = (field, value) => setDraft((d) => ({ ...d, [field]: value }));

  async function load(
    nextQueue = queue,
    start = offset,
    position = 0,
    focus = null,
  ) {
    const sequence = ++serial.current;
    setBusy("Loading…");
    try {
      const result = await api(
        `/studio?queue=${nextQueue}&offset=${start}&limit=${pageSize}`,
      );
      if (sequence !== serial.current) return;
      if (!result.items.length && start > 0)
        return await load(
          nextQueue,
          Math.max(
            0,
            Math.floor((result.counts[nextQueue] - 1) / pageSize) * pageSize,
          ),
        );
      const found = result.items.findIndex((r) => r.id === focus);
      setQueue(nextQueue);
      setOffset(start);
      setData(result);
      setIndex(
        found >= 0
          ? found
          : Math.max(0, Math.min(position, result.items.length - 1)),
      );
      setDraft(blank);
      setSelected([]);
      setPlaying(false);
    } catch (e) {
      if (sequence === serial.current) setError(e.message);
    } finally {
      if (sequence === serial.current) setBusy("");
    }
  }
  useEffect(() => {
    stop.current = false;
    load();
    return () => {
      serial.current++;
      stop.current = true;
    };
  }, []);
  useEffect(() => {
    stripRef.current
      ?.querySelector("[aria-current=true]")
      ?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [item?.id]);
  function openQueue(q, start = 0, pos = 0) {
    if (busy || !discard()) return;
    setError("");
    setNotice("");
    load(q, start, pos);
  }
  function focusRow(next) {
    if (busy || next === index || !discard()) return;
    setError("");
    setNotice("");
    setPlaying(false);
    setSelected([]);
    setDraft(blank);
    if (next < 0) load(queue, offset - pageSize, pageSize - 1);
    else if (next >= rows.length) load(queue, offset + pageSize);
    else setIndex(next);
  }
  function select(ids) {
    if (!discard()) return;
    setDraft(blank);
    setSelected(ids);
    if (ids.length && !ids.includes(item.id)) {
      setIndex(rows.findIndex((r) => r.id === ids[0]));
      setPlaying(false);
    }
  }
  const proposals = dateProposals(selected.length ? targets : rows);
  const graphics = rows.filter((r) => r.web_graphic);
  async function save(decision, affected = targets) {
    if (!item || busy || showAI) return;
    const individualDates = decision === "dates";
    const payload = individualDates
      ? { decision: "keep" }
      : reviewPayload(decision, draft);
    if (!individualDates && decision !== "keep" && !discard()) return;
    const verb =
      decision === "keep"
        ? "Save and mark reviewed"
        : decision === "reopen"
          ? "Restore"
          : "Archive";
    if (decision === "archive_web") {
      if (
        !confirm(
          `Archive ${affected.length} small graphics on this page? These came from saved web pages, measure at most 256 × 256 pixels and have no date clues, AI results or curation. Restore them from Archive at any time.\n\n${affected.map((r) => r.name).join("\n")}`,
        )
      )
        return;
    } else if (
      batch &&
      !individualDates &&
      !confirm(
        `${verb} for ${affected.length} selected items?${payload.date ? " Apply " + payload.date + " to each." : ""}`,
      )
    )
      return;
    setError("");
    setNotice("");
    setBusy("Saving…");
    let done = 0;
    try {
      for (const target of affected) {
        if (stop.current) return;
        await api(
          `/studio/${target.id}/review`,
          "POST",
          individualDates
            ? { ...payload, date: target.hints[0].value }
            : payload,
          target.revision,
        );
        done++;
      }
      if (payload.people)
        setRecent([...new Set([...payload.people, ...recent])].slice(0, 6));
      if (payload.date) setLastDate(payload.date);
      const action =
        payload.decision === "keep"
          ? "Saved"
          : decision === "reopen"
            ? "Restored"
            : "Archived";
      setNotice(`${action} ${done === 1 ? affected[0].name : done + " items"}`);
    } catch (e) {
      setError(
        (affected.length > 1 ? `Saved ${done} of ${affected.length}. ` : "") +
          e.message,
      );
      if (!done) {
        setBusy("");
        return;
      }
    }
    const after = rows
      .slice(index + 1)
      .find((r) => !affected.some((t) => t.id === r.id));
    if (!stop.current) await load(queue, offset, index, after?.id);
  }
  async function analyze(auto) {
    setShowAI(false);
    setAnalyzing(true);
    setError("");
    setNotice("");
    stop.current = false;
    try {
      const result = await runAnalysis(
        api,
        targets,
        auto,
        (n, total) => setBusy(`Analyzing ${n} of ${total}…`),
        () => stop.current,
      );
      setNotice(
        stop.current
          ? "Stopped. Completed suggestions are saved."
          : `Analyzed ${result.analyzed}. Archived ${result.archived}.`,
      );
    } catch (e) {
      setError(e.message + " Completed suggestions are saved.");
    } finally {
      setAnalyzing(false);
      if (serial.current === analysisSequence.current) {
        stop.current = false;
        await load(queue, offset, index, item.id);
      }
    }
  }
  const analysisSequence = useRef(0);
  function openAnalysis() {
    if (discard()) {
      analysisSequence.current = serial.current;
      setShowAI(true);
    }
  }
  const hasPrev = offset + index > 0,
    hasNext = offset + index + 1 < count;
  useEffect(() => {
    function key(e) {
      if (
        busy ||
        showAI ||
        showDates ||
        !item ||
        playing ||
        e.metaKey ||
        e.altKey ||
        e.ctrlKey ||
        e.repeat ||
        e.isComposing
      )
        return;
      if (e.target.matches("input,textarea,select,[contenteditable=true]"))
        return;
      if (e.key === "ArrowLeft" && hasPrev) focusRow(index - 1);
      else if (e.key === "ArrowRight" && hasNext) focusRow(index + 1);
      else if (e.key === "d" && !archived) dateRef.current?.focus();
      else if (e.key === "p" && !archived) peopleRef.current?.focus();
      else if (e.key === "a" && !archived) save("archive");
      else if (e.key === "k" && !archived) save("keep");
      else return;
      e.preventDefault();
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  const names = [...new Set([...recent, ...(data?.people || [])])];
  const options = names
    .filter((name) => batch || !item?.people.includes(name))
    .slice(0, 4);
  return (
    <>
      <div className="studio-heading">
        <h2>Review studio</h2>
        <div role="status" title={notice}>
          {busy || notice}
        </div>
        {analyzing ? (
          <button
            onClick={() => {
              stop.current = true;
              setBusy("Stopping…");
            }}
          >
            Stop
          </button>
        ) : (
          admin &&
          !archived &&
          !reviewed && (
            <button disabled={!!busy || !canAnalyze} onClick={openAnalysis}>
              {canAnalyze ? "Analyze with OpenAI" : "No new previews"}
            </button>
          )
        )}
      </div>
      <nav className="studio-queues" aria-label="Review queues">
        {Object.entries(queues).map(([id, label]) => (
          <button
            key={id}
            disabled={!!busy}
            aria-pressed={id === queue}
            onClick={() => openQueue(id)}
          >
            {label} <span>{data ? display(data.counts[id]) : "–"}</span>
          </button>
        ))}
      </nav>
      {queue === "dates" && proposals.length > 0 && (
        <div className="studio-rule">
          <span>
            One date clue per item ·{" "}
            {selected.length ? "Your selection" : "This page"}
          </span>
          <button
            disabled={!!busy}
            onClick={() => {
              if (discard()) setShowDates(true);
            }}
          >
            Check {proposals.length} suggested dates
          </button>
        </div>
      )}
      {queue === "junk" && admin && graphics.length > 0 && !selected.length && (
        <div className="studio-rule">
          <span>
            Small graphics from saved web pages · up to 256 × 256 pixels
          </span>
          <button
            disabled={!!busy}
            onClick={() => save("archive_web", graphics)}
          >
            Archive {graphics.length} small graphics on this page
          </button>
        </div>
      )}
      {error && (
        <div role="alert" className="error">
          {error}{" "}
          <button onClick={() => openQueue(queue, offset, index)}>
            Refresh
          </button>
        </div>
      )}
      {item ? (
        <div className="studio-layout">
          <div className="studio-lightbox">
            <div className="studio-stage">
              {playing ? (
                <video
                  key={item.id}
                  src={`/api/v1/photos/${item.id}/original`}
                  autoPlay
                  controls
                  onEnded={() => setPlaying(false)}
                />
              ) : (
                <Thumb key={item.id} id={item.id} level={1024} />
              )}
              {item.media === "video" && (
                <button
                  className="studio-play"
                  onClick={() => setPlaying(!playing)}
                >
                  {playing ? "Show frame" : "Play video"}
                </button>
              )}
              <button
                aria-label="Previous item"
                disabled={!!busy || !hasPrev}
                onClick={() => focusRow(index - 1)}
              >
                ‹
              </button>
              <button
                aria-label="Next item"
                disabled={!!busy || !hasNext}
                onClick={() => focusRow(index + 1)}
              >
                ›
              </button>
            </div>
            <div className="studio-strip-heading">
              <span>
                {display(offset + index + 1)} of {display(count)}
              </span>
              <span>
                {selected.length > 0 && selected.length + " selected"}
              </span>
              <button
                disabled={!!busy}
                onClick={() =>
                  select(selected.length ? [] : rows.map((r) => r.id))
                }
              >
                {selected.length
                  ? "Clear selection"
                  : `Select ${rows.length} on page`}
              </button>
            </div>
            <div className="studio-strip" ref={stripRef}>
              {rows.map((r, i) => (
                <div key={r.id}>
                  <button
                    disabled={!!busy}
                    aria-current={index === i}
                    aria-label={"Show " + r.name}
                    onClick={() => focusRow(i)}
                  >
                    <Thumb id={r.id} level={256} />
                  </button>
                  <input
                    type="checkbox"
                    aria-label={"Select " + r.name}
                    checked={selected.includes(r.id)}
                    disabled={!!busy}
                    onChange={(e) =>
                      select(
                        e.target.checked
                          ? [...selected, r.id]
                          : selected.filter((id) => id !== r.id),
                      )
                    }
                  />
                </div>
              ))}
            </div>
            <div className="studio-pages">
              <button
                disabled={!!busy || !offset}
                onClick={() => openQueue(queue, offset - pageSize)}
              >
                Previous page
              </button>
              <span>
                Page {1 + offset / pageSize} of {Math.ceil(count / pageSize)}
              </span>
              <button
                disabled={!!busy || offset + pageSize >= count}
                onClick={() => openQueue(queue, offset + pageSize)}
              >
                Next page
              </button>
            </div>
          </div>
          <form
            className="studio-editor"
            onSubmit={(e) => {
              e.preventDefault();
              save(archived ? "reopen" : "keep");
            }}
          >
            <div className="studio-name">
              <strong>
                {batch ? targets.length + " items selected" : item.name}
              </strong>
              {!batch && item.folder && <small>From {item.folder}</small>}
              {!batch && !item.ai && (item.web || item.screenshot) && (
                <small>
                  {item.web ? "Saved web page asset" : "Screenshot filename"}
                </small>
              )}
              {!batch && (
                <a href={"/photos/" + item.id} target="_blank" rel="noreferrer">
                  View original details ↗
                </a>
              )}
            </div>
            <fieldset disabled={!!busy}>
              {archived ? (
                <>
                  <p>
                    Hidden from the timeline. Originals are still in their
                    folders. Restoring puts undated items back in review.
                  </p>
                  <button className="studio-save">
                    Restore {batch ? targets.length + " items" : "to library"}
                  </button>
                </>
              ) : (
                <>
                  {batch && (
                    <p>
                      Edits apply to all selected items. Names and tags are
                      added to existing labels.
                    </p>
                  )}
                  {!batch && item.ai && (
                    <div className="studio-insight">
                      <strong>
                        AI · {item.ai.category} · {item.ai.confidence}{" "}
                        confidence
                      </strong>
                      <p>{item.ai.reason}</p>People{" "}
                      {item.ai.people === "present"
                        ? "detected"
                        : item.ai.people === "none"
                          ? "not detected"
                          : "uncertain"}
                    </div>
                  )}
                  <label htmlFor="studio-date">
                    Capture date <kbd>D</kbd>
                  </label>
                  {!batch &&
                    item.hints.map(({ value, source }) => (
                      <button
                        type="button"
                        className="studio-hint"
                        key={source + value}
                        onClick={() => update("date", value)}
                      >
                        <span>{formatDate(value)}</span>
                        <small>{source}</small>
                      </button>
                    ))}
                  <input
                    id="studio-date"
                    ref={dateRef}
                    placeholder={
                      batch ? "YYYY-MM-DD" : item.date || "YYYY-MM-DD"
                    }
                    value={draft.date}
                    onChange={(e) => update("date", e.target.value)}
                  />
                  <small>
                    A year or month is enough. Add T14:30 for a known time.
                  </small>
                  {lastDate && (
                    <button
                      type="button"
                      className="studio-repeat"
                      onClick={() => update("date", lastDate)}
                    >
                      Reuse {formatDate(lastDate)}
                    </button>
                  )}
                  <label htmlFor="studio-people">
                    People <kbd>P</kbd>
                  </label>
                  {!batch && item.people.length > 0 && (
                    <small>Already tagged · {item.people.join(", ")}</small>
                  )}
                  <input
                    id="studio-people"
                    ref={peopleRef}
                    list="studio-names"
                    placeholder="Add names, separated by commas"
                    value={draft.people}
                    onChange={(e) => update("people", e.target.value)}
                  />
                  <datalist id="studio-names">
                    {names.map((n) => (
                      <option key={n} value={n} />
                    ))}
                  </datalist>
                  <Options
                    items={options}
                    value={draft.people}
                    onChange={(v) => update("people", v)}
                  />
                  <label htmlFor="studio-tags">Tags</label>
                  {!batch && item.tags.length > 0 && (
                    <small>Already tagged · {item.tags.join(", ")}</small>
                  )}
                  <input
                    id="studio-tags"
                    placeholder="Travel, family, school…"
                    value={draft.tags}
                    onChange={(e) => update("tags", e.target.value)}
                  />
                  {!batch && item.ai && (
                    <Options
                      items={item.ai.tags}
                      value={draft.tags}
                      onChange={(v) => update("tags", v)}
                    />
                  )}
                  <div className="studio-buttons">
                    <button className="studio-save">
                      {batch
                        ? "Save " + targets.length + " items"
                        : "Save & next"}{" "}
                      <kbd>K</kbd>
                    </button>
                    <button type="button" onClick={() => save("archive")}>
                      Archive <kbd>A</kbd>
                    </button>
                  </div>
                  <small>
                    Save marks items reviewed. Archive hides them from Photos
                    and can be undone.
                  </small>
                  <div className="studio-buttons">
                    {reviewed &&
                      targets.every((r) => !r.date || r.date.length < 10) && (
                        <button type="button" onClick={() => save("reopen")}>
                          Reopen
                        </button>
                      )}
                    <button
                      type="button"
                      disabled={!hasNext}
                      onClick={() => focusRow(index + 1)}
                    >
                      Skip →
                    </button>
                  </div>
                </>
              )}
            </fieldset>
          </form>
        </div>
      ) : (
        data && !busy && <p className="studio-empty">{empty[queue]}</p>
      )}
      {showDates && (
        <DateDialog
          rows={proposals}
          Thumb={Thumb}
          close={() => setShowDates(false)}
          save={(picked) => {
            setShowDates(false);
            save("dates", picked);
          }}
        />
      )}
      {showAI && (
        <AnalyzeDialog
          count={canAnalyze}
          enabled={data.ai_enabled}
          close={() => setShowAI(false)}
          run={analyze}
        />
      )}
    </>
  );
}
