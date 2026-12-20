export function labels(text) {
  return [
    ...new Set(
      text
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    ),
  ];
}

export function reviewPayload(decision, draft) {
  const result = { decision };
  if (decision === "keep") {
    if (draft.date.trim()) result.date = draft.date.trim();
    for (const field of ["people", "tags"]) {
      const values = labels(draft[field]);
      if (values.length) result[field] = values;
    }
  }
  return result;
}

// Never retry an external request. Only an explicit "preview pending" response
// means no bytes have yet been sent. A stopped batch leaves the rest untouched.
export async function runAnalysis(api, rows, auto, progress, stopped) {
  const pending = rows.filter((item) => !item.ai);
  let archived = 0,
    analyzed = 0;
  for (const item of pending) {
    if (stopped()) break;
    progress(analyzed + 1, pending.length);
    let response;
    for (let attempt = 0; attempt < 30; attempt++) {
      if (stopped()) break;
      response = await api(
        `/studio/${item.id}/analyze`,
        "POST",
        {},
        item.revision,
      );
      if (!response.pending) break;
      await new Promise((resolve) => setTimeout(resolve, 1500));
    }
    if (stopped()) break;
    if (response.pending)
      throw Error("Preview still rendering. Try again shortly.");
    analyzed++;
    if (auto && response.auto_archive === true) {
      await api(
        `/studio/${item.id}/review`,
        "POST",
        { decision: "auto_archive" },
        item.revision,
      );
      archived++;
    }
  }
  return { analyzed, archived };
}

export function dateProposals(rows) {
  return rows.filter(
    (r) =>
      !r.date &&
      r.hints.length === 1 &&
      r.hints[0].value.length >= 10 &&
      !r.hints[0].ai,
  );
}
