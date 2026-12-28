import { workerOrigin } from "./worker-origin.js";

// @spec SPEC-004#REQ-001 @spec SPEC-004#REQ-002 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
const fail = (code) =>
  Object.assign(new Error("Page pairing stopped"), { diagnostic: { code } });

export async function pairFromPage(message, sender, { tabs, identity, pair }) {
  // @spec SPEC-004#REQ-001 @adr ADR-004#DEC-001
  const url = new URL(sender.url);
  if (
    sender.frameId !== 0 ||
    !Number.isInteger(sender.tab?.id) ||
    url.protocol !== "https:" ||
    url.username ||
    url.password ||
    !(
      url.hostname === "localhost" || url.origin === "https://photos.lbsa71.net"
    )
  )
    throw fail("PAIR_ENDPOINT");
  // @spec SPEC-004#REQ-002 @adr ADR-004#DEC-002
  if (!message || typeof message !== "object") throw fail("PAIR_CODE");
  const prototype = Object.getPrototypeOf(message);
  if (prototype !== Object.prototype && prototype !== null)
    throw fail("PAIR_CODE");
  // @spec SPEC-004#REQ-002 @spec SPEC-004#REQ-003 @adr ADR-004#DEC-002
  const { code, account } = message;
  // @spec SPEC-004#REQ-002 @adr ADR-004#DEC-002
  if (
    typeof code !== "string" ||
    !/^[A-Za-z0-9_-]{43}$/.test(code) ||
    typeof account !== "string" ||
    !account ||
    account.length > 4096
  )
    throw fail("PAIR_CODE");
  // @spec SPEC-004#REQ-003 @adr ADR-004#DEC-002
  for (const { id: tabId } of await tabs()) {
    const current = await identity(tabId);
    // @spec SPEC-004#REQ-003 @adr ADR-004#DEC-002
    if (current?.account === account)
      return pair({
        // @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001
        origin: workerOrigin(url.origin),
        code,
        tabId,
      });
  }
  // @spec SPEC-004#REQ-003 @adr ADR-004#DEC-002
  throw fail("PAIR_SESSION");
}
