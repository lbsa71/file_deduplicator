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
  if (
    !message ||
    typeof message !== "object" ||
    Array.isArray(message) ||
    typeof message.code !== "string" ||
    !/^[A-Za-z0-9_-]{43}$/.test(message.code) ||
    typeof message.account !== "string" ||
    !message.account ||
    message.account.length > 4096
  )
    throw fail("PAIR_CODE");
  // @spec SPEC-004#REQ-003 @adr ADR-004#DEC-001 @adr ADR-004#DEC-002
  for (const tab of await tabs()) {
    const current = await identity(tab.id);
    if (current?.account === message.account)
      return pair({
        origin: workerOrigin(url.origin),
        code: message.code,
        tabId: tab.id,
      });
  }
  // @spec SPEC-004#REQ-003 @adr ADR-004#DEC-002
  throw fail("PAIR_SESSION");
}
