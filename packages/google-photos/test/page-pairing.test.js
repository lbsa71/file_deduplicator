import test from "node:test";
import assert from "node:assert/strict";
import { pairFromPage } from "../src/page-pairing.js";

// @spec SPEC-004#REQ-003 @adr ADR-004#DEC-002
function harness() {
  const calls = [];
  const inspected = [];
  return {
    calls,
    inspected,
    ports: {
      tabs: async () => [{ id: 4 }, { id: 5 }, { id: 6 }],
      identity: async (id) => {
        inspected.push(id);
        return { account: id >= 5 ? "expected" : "other" };
      },
      pair: async (message) => {
        calls.push(message);
        return { state: "connecting" };
      },
    },
  };
}
// @spec SPEC-004#REQ-001 @spec SPEC-004#REQ-002 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
test("page pairing binds the endpoint to the sender and selects the matching Google account", async () => {
  const h = harness();
  const candidates = [{ id: 4 }, { id: 6 }, { id: 5 }];
  const receipt = { state: "connecting" };
  let tabReads = 0;
  h.ports.tabs = async () => {
    tabReads++;
    return candidates;
  };
  h.ports.identity = async (id) => {
    if (id === 5) assert.fail("Later tab was inspected after the match");
    h.inspected.push(id);
    return { account: id === 4 ? "other" : "expected" };
  };
  h.ports.pair = async (target) => {
    h.calls.push(target);
    return receipt;
  };
  const result = await pairFromPage(
    {
      code: "x".repeat(43),
      account: "expected",
      origin: "https://evil.example",
    },
    { url: "https://localhost:8099/photos", frameId: 0, tab: { id: 9 } },
    h.ports,
  );
  assert.equal(tabReads, 1);
  assert.deepEqual(h.inspected, [4, 6]);
  assert.equal(result, receipt);
  assert.deepEqual(h.calls, [
    { origin: "https://localhost:8099", tabId: 6, code: "x".repeat(43) },
  ]);
});
// @spec SPEC-004#REQ-001 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
test("untrusted pages, frames and invalid targets never inspect Google or pair", async () => {
  for (const sender of [
    { url: "https://localhost/", tab: { id: 9 } },
    { url: "https://:pass@photos.lbsa71.net/", frameId: 0, tab: { id: 9 } },
    { url: "https://evil.example/", frameId: 0, tab: { id: 9 } },
    { url: "https://localhost:8099/", frameId: 1, tab: { id: 9 } },
    { url: "http://localhost:8099/", frameId: 0, tab: { id: 9 } },
    { url: "https://localhost.example/", frameId: 0, tab: { id: 9 } },
    { url: "https://user@localhost/", frameId: 0, tab: { id: 9 } },
    { url: "https://user:pass@localhost/", frameId: 0, tab: { id: 9 } },
    { url: "https://:pass@localhost/", frameId: 0, tab: { id: 9 } },
    { url: "https://localhost/", frameId: 0, tab: { id: "9" } },
    { url: "https://localhost/", frameId: 0, tab: { id: null } },
    { url: "https://localhost/", frameId: 0, tab: { id: NaN } },
    { url: "https://localhost/", frameId: 0, tab: { id: 8.5 } },
    { url: "https://localhost/", frameId: 0, tab: {} },
    { url: "https://localhost/", frameId: 0 },
  ]) {
    const h = harness();
    const tabReads = [];
    h.ports.tabs = async () => {
      tabReads.push(sender.url);
      return [];
    };
    await assert.rejects(
      pairFromPage(
        { code: "x".repeat(43), account: "expected" },
        sender,
        h.ports,
      ),
      {
        message: "Page pairing stopped",
        diagnostic: { code: "PAIR_ENDPOINT" },
      },
    );
    assert.deepEqual(tabReads, []);
    assert.deepEqual(h.inspected, []);
    assert.deepEqual(h.calls, []);
  }
});
// @spec SPEC-004#REQ-003 @adr ADR-004#DEC-002
test("an account mismatch preserves the existing pairing and sends no pair request", async () => {
  const h = harness();
  await assert.rejects(
    pairFromPage(
      { code: "x".repeat(43), account: "missing" },
      { url: "https://localhost:8099/", frameId: 0, tab: { id: 9 } },
      h.ports,
    ),
    { message: "Page pairing stopped", diagnostic: { code: "PAIR_SESSION" } },
  );
  assert.equal(h.calls.length, 0);
  assert.deepEqual(h.inspected, [4, 5, 6]);
});

// @spec SPEC-004#REQ-001 @adr ADR-004#DEC-001
test("a sender URL parser failure propagates before tab lookup", async (t) => {
  const { ports } = harness();
  const calls = [];
  const parserError = new TypeError("parse failed");
  const originalURL = globalThis.URL;
  t.mock.method(globalThis, "URL", function (value, ...args) {
    if (value === "invalid") throw parserError;
    return new originalURL(value, ...args);
  });
  for (const name of ["tabs", "identity", "pair"]) {
    ports[name] = async () => {
      calls.push(name);
      return [];
    };
  }
  await assert.rejects(
    pairFromPage(
      { code: "x".repeat(43), account: "expected" },
      { url: "invalid", frameId: 0, tab: { id: 9 } },
      ports,
    ),
    (error) => error === parserError,
  );
  assert.deepEqual(calls, []);
});

// @spec SPEC-004#REQ-001 @spec SPEC-004#REQ-002 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
test("production sender on default HTTPS port :443 pairs with a maximum-length account identifier", async () => {
  const account = "a".repeat(4096);
  const code = "_x-".repeat(14) + "0";
  const { ports, calls } = harness();
  ports.identity = async () => ({ account });
  await pairFromPage(
    { account, code },
    { url: "https://photos.lbsa71.net:443/studio", frameId: 0, tab: { id: 9 } },
    ports,
  );
  assert.deepEqual(calls, [
    { origin: "https://photos.lbsa71.net", tabId: 4, code },
  ]);
});

// @spec SPEC-004#REQ-001 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
test("pairing preserves a non-default localhost port from the sender URL", async () => {
  const { ports, calls } = harness();
  const code = "x".repeat(43);
  await pairFromPage(
    { code, account: "expected" },
    { url: "https://localhost:10443/photos", frameId: 0, tab: { id: 9 } },
    ports,
  );
  assert.deepEqual(calls, [
    { origin: "https://localhost:10443", code, tabId: 5 },
  ]);
});

// @spec SPEC-004#REQ-001 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
test("production HTTPS on a non-default port is rejected before tab enumeration", async () => {
  const { ports, inspected, calls } = harness();
  let tabsRead = 0;
  ports.tabs = async () => {
    tabsRead++;
    return [{ id: 5 }];
  };
  await assert.rejects(
    pairFromPage(
      { code: "x".repeat(43), account: "expected" },
      { url: "https://photos.lbsa71.net:444/", frameId: 0, tab: { id: 9 } },
      ports,
    ),
    { diagnostic: { code: "PAIR_ENDPOINT" }, message: "Page pairing stopped" },
  );
  assert.equal(tabsRead, 0);
  assert.deepEqual(inspected, []);
  assert.deepEqual(calls, []);
});

// @spec SPEC-004#REQ-001 @spec SPEC-004#REQ-002 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
test("an invalid one-time code or account fails before reading tabs", async () => {
  const { ports, inspected, calls } = harness();
  const sender = { url: "https://localhost/", frameId: 0, tab: { id: 9 } };
  const tabReads = [];
  const originalTabs = ports.tabs;
  ports.tabs = async () => {
    tabReads.push("tabs");
    return originalTabs();
  };
  assert.deepEqual(
    await pairFromPage(
      Object.assign(Object.create(null), {
        code: "x".repeat(43),
        account: "expected",
      }),
      sender,
      ports,
    ),
    { state: "connecting" },
  );
  assert.equal(tabReads.length, 1);
  assert.deepEqual(inspected, [4, 5]);
  assert.equal(calls.length, 1);
  tabReads.length = inspected.length = calls.length = 0;
  const arrayEnvelope = Object.defineProperty([], "code", {
    get() {
      assert.fail("Read code on an invalid envelope");
    },
  });
  for (const message of [
    null,
    undefined,
    [],
    Object.assign([], { code: "x".repeat(43), account: "expected" }),
    Object.assign(new Date(0), { code: "x".repeat(43), account: "expected" }),
    arrayEnvelope,
    "invalid",
  ]) {
    await assert.rejects(pairFromPage(message, sender, ports), {
      message: "Page pairing stopped",
      diagnostic: { code: "PAIR_CODE" },
    });
  }
  assert.deepEqual(tabReads, []);
  assert.deepEqual(inspected, []);
  assert.deepEqual(calls, []);
});

// @spec SPEC-004#REQ-002 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-002
test("each invalid field fails with valid sender metadata and other field", async (t) => {
  const valid = { code: "a".repeat(43), account: "expected" };
  const invalidFields = [
    ["code", "too short", "a".repeat(42)],
    ["code", "too long", "a".repeat(44)],
    ["code", "invalid alphabet", "a".repeat(42) + "+"],
    ["code", "not a string", 42],
    ["account", "empty", ""],
    ["account", "not a string", 42],
    ["account", "too many ASCII units", "a".repeat(4097)],
    ["account", "too many UTF-16 units", "😀".repeat(2048) + "a"],
  ];
  for (const [field, shape, value] of invalidFields) {
    await t.test(`${field} ${shape}`, async () => {
      for (const prototype of [Object.prototype, null]) {
        const { ports, calls, inspected } = harness();
        let tabsRead = 0;
        ports.tabs = async () => {
          tabsRead++;
          return [{ id: 5 }];
        };
        const message = Object.assign(Object.create(prototype), valid, {
          [field]: value,
        });
        await assert.rejects(
          pairFromPage(
            message,
            {
              url: "https://localhost:8099/photos",
              frameId: 0,
              tab: { id: 9 },
            },
            ports,
          ),
          {
            diagnostic: { code: "PAIR_CODE" },
            message: "Page pairing stopped",
          },
        );
        assert.equal(tabsRead, 0);
        assert.deepEqual(inspected, []);
        assert.deepEqual(calls, []);
      }
    });
  }
});

// @spec SPEC-004#REQ-003 @adr ADR-004#DEC-002
test("lookup and pairing errors propagate without another pairing attempt", async () => {
  const error = new Error("adapter error");
  for (const failingPort of ["tabs", "identity", "pair"]) {
    const { ports, calls, inspected } = harness();
    let attempts = 0;
    ports[failingPort] = async (...args) => {
      attempts++;
      if (failingPort === "pair") {
        assert.deepEqual(inspected, [4, 5]);
        assert.deepEqual(args, [
          { origin: "https://localhost", code: "x".repeat(43), tabId: 5 },
        ]);
      }
      throw error;
    };
    await assert.rejects(
      pairFromPage(
        { code: "x".repeat(43), account: "expected" },
        { url: "https://localhost/", frameId: 0, tab: { id: 9 } },
        ports,
      ),
      (failure) => failure === error,
    );
    assert.equal(attempts, 1);
    assert.deepEqual(calls, []);
    assert.deepEqual(inspected, failingPort === "pair" ? [4, 5] : []);
  }
});

// @spec SPEC-004#REQ-002 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
test("pairing uses the account and code that passed validation", async () => {
  const { ports, calls, inspected } = harness();
  const code = "x".repeat(43);
  const message = { account: "expected", code };
  ports.tabs = async () => {
    message.account = "other";
    message.code = "y".repeat(43);
    return [{ id: 4 }, { id: 5 }];
  };
  await pairFromPage(
    message,
    { url: "https://localhost:8099/photos", frameId: 0, tab: { id: 9 } },
    ports,
  );
  assert.deepEqual(inspected, [4, 5]);
  assert.deepEqual(calls, [
    { origin: "https://localhost:8099", code, tabId: 5 },
  ]);
});

// @spec SPEC-004#REQ-002 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
test("the outgoing tab ID is the same one used for identity lookup", async () => {
  const candidate = { id: 4 };
  const code = "x".repeat(43);
  const { ports, calls } = harness();
  ports.tabs = async () => [candidate];
  ports.identity = async (id) => {
    assert.equal(id, 4);
    candidate.id = 5;
    return { account: "expected" };
  };
  await pairFromPage(
    { account: "expected", code },
    { url: "https://localhost:8099/photos", frameId: 0, tab: { id: 9 } },
    ports,
  );
  assert.deepEqual(calls, [
    { origin: "https://localhost:8099", code, tabId: 4 },
  ]);
});

// @spec SPEC-004#REQ-002 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
test("account text passes through the shape gate and must match exactly", async () => {
  const account = " ";
  const code = "x".repeat(43);
  const { ports, calls, inspected } = harness();
  const originalTabs = ports.tabs;
  let listed = 0;
  ports.tabs = async () => {
    listed++;
    return originalTabs();
  };
  ports.identity = async (id) => {
    inspected.push(id);
    return { account: "" };
  };
  const sender = { url: "https://localhost/", frameId: 0, tab: { id: 9 } };
  await assert.rejects(
    pairFromPage({ account, code }, sender, ports),
    (error) => error.diagnostic?.code === "PAIR_SESSION",
  );
  assert.equal(listed, 1);
  assert.deepEqual(inspected, [4, 5, 6]);
  assert.deepEqual(calls, []);
  inspected.length = 0;
  ports.identity = async (id) => {
    inspected.push(id);
    return { account };
  };
  await pairFromPage({ account, code }, sender, ports);
  assert.equal(listed, 2);
  assert.deepEqual(inspected, [4]);
  assert.deepEqual(calls, [{ origin: "https://localhost", tabId: 4, code }]);
});

// @spec SPEC-004#REQ-002 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
test("one UTF-16 unit and exactly 4096 UTF-16 units both reach account matching", async () => {
  for (const account of ["a", "😀".repeat(2048)]) {
    const { ports, calls } = harness();
    ports.identity = async () => ({ account });
    await pairFromPage(
      { account, code: "x".repeat(43) },
      { url: "https://localhost/", frameId: 0, tab: { id: 9 } },
      ports,
    );
    assert.equal(calls.length, 1);
    assert.equal(calls[0].tabId, 4);
  }
});

// @spec SPEC-004#REQ-001 @adr ADR-004#DEC-001
test("platform URL parser rejects a malformed HTTPS host before adapter calls", async () => {
  const calls = [];
  const neverCalled = async () => {
    calls.push("unexpected adapter call");
  };
  await assert.rejects(
    pairFromPage(
      { code: "x".repeat(43), account: "expected" },
      { url: "https://[::GG]/", frameId: 0, tab: { id: 9 } },
      { tabs: neverCalled, identity: neverCalled, pair: neverCalled },
    ),
    TypeError,
  );
  assert.deepEqual(calls, []);
});
