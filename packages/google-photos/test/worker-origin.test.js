import test from "node:test";
import assert from "node:assert/strict";
import {
  workerOrigin,
  DEFAULT_WORKER_ORIGIN,
  readWorkerOrigin,
  saveWorkerOrigin,
} from "../src/worker-origin.js";
import { pairFromPage } from "../src/page-pairing.js";

// @spec SPEC-001#REQ-001 @spec SPEC-001#REQ-002 @spec SPEC-001#REQ-003 @adr ADR-001#DEC-001 @adr ADR-001#DEC-002
test("the endpoint preference survives failed pairing and does not change paired credentials", async () => {
  const data = {
    googleWorker: { origin: DEFAULT_WORKER_ORIGIN, token: "private" },
  };
  const storage = {
    get: async (key) => ({ [key]: data[key] }),
    set: async (value) => Object.assign(data, value),
  };
  assert.equal(
    await readWorkerOrigin(storage, DEFAULT_WORKER_ORIGIN),
    DEFAULT_WORKER_ORIGIN,
  );
  assert.equal(
    await saveWorkerOrigin(storage, "https://localhost:8099/"),
    "https://localhost:8099",
  );
  const attempt = new Error("Pairing failed");
  let pairCalls = 0;
  await assert.rejects(
    pairFromPage(
      { code: "x".repeat(43), account: "test-account" },
      { url: "https://localhost:8099/", frameId: 0, tab: { id: 1 } },
      {
        tabs: async () => [{ id: 2 }],
        identity: async () => ({ account: "test-account" }),
        pair: async () => {
          pairCalls++;
          throw attempt;
        },
      },
    ),
    (error) => error === attempt,
  );
  assert.equal(pairCalls, 1);
  assert.equal(
    await readWorkerOrigin(storage, data.googleWorker.origin),
    "https://localhost:8099",
  );
  assert.deepEqual(data.googleWorker, {
    origin: DEFAULT_WORKER_ORIGIN,
    token: "private",
  });
  await assert.rejects(saveWorkerOrigin(storage, "http://localhost:8099"));
  assert.equal(await readWorkerOrigin(storage), "https://localhost:8099");
});

// @spec SPEC-001#REQ-001 @adr ADR-001#DEC-001
test("worker endpoints accept HTTPS origins, including loopback, without URL secrets or paths", () => {
  assert.equal(DEFAULT_WORKER_ORIGIN, "https://photos.lbsa71.net");
  assert.equal(workerOrigin(), DEFAULT_WORKER_ORIGIN);
  assert.equal(workerOrigin(undefined), DEFAULT_WORKER_ORIGIN);
  assert.equal(
    workerOrigin("https://localhost:8099/"),
    "https://localhost:8099",
  );
  assert.equal(
    workerOrigin("https://photos.example.org"),
    "https://photos.example.org",
  );
  for (const value of [
    "HTTPS://Photos.Example.org:443/",
    "https://photos.example.org/album/../",
    "https://photos.example.org/?#",
  ]) {
    assert.equal(workerOrigin(value), "https://photos.example.org");
  }
  for (const value of [
    "",
    "http://localhost:8099",
    "https://user:secret@example.org",
    "https://user@example.org",
    "https://:secret@example.org",
    "https://example.org/api",
    "https://example.org/?token=secret",
    "https://example.org/#x",
    "garbage",
    "https://[::GG]/",
    "/relative",
    17,
    false,
    new URL("https://photos.example.org/"),
    null,
  ]) {
    assert.throws(() => workerOrigin(value));
  }
});

// @spec SPEC-001#REQ-001 @spec SPEC-001#REQ-002 @adr ADR-001#DEC-001 @adr ADR-001#DEC-002
test("read only the preference and validate the first available origin", async () => {
  const fallback = "https://Backup.Example:443/";
  for (const [entry, supplied, expected] of [
    [{}, undefined, DEFAULT_WORKER_ORIGIN],
    [{}, fallback, "https://backup.example"],
    [{ workerOriginPreference: null }, fallback, "https://backup.example"],
    [
      { workerOriginPreference: "https://LOCALHOST:8099/" },
      "bad",
      "https://localhost:8099",
    ],
  ]) {
    const calls = [];
    const storage = {
      get: async (key) => {
        calls.push(key);
        return entry;
      },
    };
    assert.equal(await readWorkerOrigin(storage, supplied), expected);
    assert.deepEqual(calls, ["workerOriginPreference"]);
  }
});

// @spec SPEC-001#REQ-001 @spec SPEC-001#REQ-002 @adr ADR-001#DEC-001 @adr ADR-001#DEC-002
test("storage and validation errors cannot silently switch the server", async () => {
  const failure = new Error("read failed");
  for (const [entry, fallback] of [
    [{ workerOriginPreference: "" }, DEFAULT_WORKER_ORIGIN],
    [{ workerOriginPreference: "http://localhost" }, DEFAULT_WORKER_ORIGIN],
    [{}, "invalid"],
    [{}, null],
    [failure, DEFAULT_WORKER_ORIGIN],
  ]) {
    const calls = [];
    const storage = {
      get: async (key) => {
        calls.push(key);
        if (entry === failure) throw failure;
        return entry;
      },
      set: async () => calls.push("unexpected write"),
    };
    await assert.rejects(readWorkerOrigin(storage, fallback), (error) =>
      entry === failure ? error === failure : error instanceof Error,
    );
    assert.deepEqual(calls, ["workerOriginPreference"]);
  }
});

// @spec SPEC-001#REQ-001 @spec SPEC-001#REQ-003 @adr ADR-001#DEC-001 @adr ADR-001#DEC-002
test("save validates before writing and reports a storage failure once", async () => {
  const failure = new Error("save failed");
  const calls = [];
  const storage = {
    set: async (update) => {
      calls.push(update);
      throw failure;
    },
  };
  await assert.rejects(saveWorkerOrigin(storage, "https://example.org/path"));
  assert.deepEqual(calls, []);
  await assert.rejects(
    saveWorkerOrigin(storage, "https://LOCALHOST:8099/"),
    (error) => error === failure,
  );
  assert.deepEqual(calls, [
    { workerOriginPreference: "https://localhost:8099" },
  ]);
});

// @spec SPEC-001#REQ-001 @spec SPEC-001#REQ-003 @adr ADR-001#DEC-001 @adr ADR-001#DEC-002
test("save resolves only after the single preference update completes", async () => {
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const log = [];
  const storage = {
    set: async (update) => {
      log.push(update);
      await gate;
      log.push("written");
    },
  };
  const saving = saveWorkerOrigin(storage, undefined).then((value) => {
    log.push("returned");
    return value;
  });
  await Promise.resolve();
  assert.deepEqual(log, [{ workerOriginPreference: DEFAULT_WORKER_ORIGIN }]);
  release();
  assert.equal(await saving, DEFAULT_WORKER_ORIGIN);
  assert.deepEqual(log, [
    { workerOriginPreference: DEFAULT_WORKER_ORIGIN },
    "written",
    "returned",
  ]);
});
