import test from "node:test";
import assert from "node:assert/strict";
import { reviewPayload, runAnalysis } from "./studio.js";

test("Studio adds unique labels and only sends a date entered by the reviewer", () => {
  const draft = { date: "", people: "Ann, Ben, Ann", tags: "Beach,  " };
  assert.deepEqual(reviewPayload("keep", draft), {
    decision: "keep",
    people: ["Ann", "Ben"],
    tags: ["Beach"],
  });
  assert.deepEqual(reviewPayload("archive", draft), { decision: "archive" });
  assert.deepEqual(
    reviewPayload("keep", { ...draft, date: "2018-03" }).date,
    "2018-03",
  );
});
test("analysis only archives eligible exact revisions in an opted-in batch", async () => {
  const rows = [
    { id: "1", revision: "a" },
    { id: "2", revision: "b", ai: {} },
    { id: "3", revision: "c" },
  ];
  const calls = [];
  const request = async (path, method, body, rev) => {
    calls.push([path, method, body, rev]);
    return { auto_archive: rev === "a" };
  };
  await runAnalysis(
    request,
    rows,
    true,
    () => {},
    () => false,
  );
  assert.deepEqual(calls, [
    ["/studio/1/analyze", "POST", {}, "a"],
    ["/studio/1/review", "POST", { decision: "auto_archive" }, "a"],
    ["/studio/3/analyze", "POST", {}, "c"],
  ]);
  calls.length = 0;
  await runAnalysis(
    request,
    rows,
    false,
    () => {},
    () => false,
  );
  assert.equal(calls.length, 2);
  assert.ok(calls.every(([url]) => url.endsWith("/analyze")));
});
test("stop or errors never advance the analysis batch", async () => {
  let n = 0;
  const rows = [
    { id: "1", revision: "a" },
    { id: "2", revision: "b" },
  ];
  await runAnalysis(
    async () => {
      n++;
      return { auto_archive: true };
    },
    rows,
    true,
    () => {},
    () => n > 0,
  );
  assert.equal(n, 1);
  n = 0;
  await assert.rejects(
    runAnalysis(
      async () => {
        n++;
        throw Error("unavailable");
      },
      rows,
      true,
      () => {},
      () => false,
    ),
  );
  assert.equal(n, 1);
});
test("batch date proposals use each item's own single local clue only", async () => {
  const { dateProposals } = await import("./studio.js");
  const hint = { value: "2017-09-11T12:15:32", source: "XMP creation date" };
  const rows = [
    { id: "1", hints: [hint] },
    { id: "2", hints: [{ ...hint, value: "2017-04-04" }] },
    { id: "3", hints: [] },
    { id: "4", hints: [hint, hint] },
    { id: "5", hints: [{ ...hint, value: "2017" }] },
    { id: "6", hints: [{ ...hint, ai: true }] },
    { id: "7", hints: [hint], date: "2014" },
  ];
  assert.deepEqual(
    dateProposals(rows).map((r) => [r.id, r.hints[0].value]),
    [
      ["1", "2017-09-11T12:15:32"],
      ["2", "2017-04-04"],
    ],
  );
});
