// @spec SPEC-001#REQ-001 @adr ADR-001#DEC-001
export const DEFAULT_WORKER_ORIGIN = "https://photos.lbsa71.net";

// @spec SPEC-001#REQ-002 @adr ADR-001#DEC-002
export async function readWorkerOrigin(storage, fallback) {
  const saved = (await storage.get("workerOriginPreference"))
    .workerOriginPreference;
  // @spec SPEC-001#REQ-002 @adr ADR-001#DEC-001 @adr ADR-001#DEC-002
  return workerOrigin(saved ?? fallback);
}

// @spec SPEC-001#REQ-003 @adr ADR-001#DEC-001
export async function saveWorkerOrigin(storage, value) {
  const origin = workerOrigin(value);
  // @spec SPEC-001#REQ-003 @adr ADR-001#DEC-002
  await storage.set({ workerOriginPreference: origin });
  // @spec SPEC-001#REQ-003 @adr ADR-001#DEC-001 @adr ADR-001#DEC-002
  return origin;
}

// @spec SPEC-001#REQ-001 @spec SPEC-004#REQ-003 @adr ADR-001#DEC-001 @adr ADR-004#DEC-001
export function workerOrigin(value = DEFAULT_WORKER_ORIGIN) {
  // @spec SPEC-001#REQ-001 @adr ADR-001#DEC-001
  if (typeof value !== "string" || !value)
    throw new Error("Invalid PhotoFlow endpoint");
  // @spec SPEC-001#REQ-001 @adr ADR-001#DEC-001
  const url = new URL(value);
  // @spec SPEC-001#REQ-001 @adr ADR-001#DEC-001
  if (
    url.protocol !== "https:" ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    url.search ||
    url.hash
  )
    throw new Error(
      "PhotoFlow endpoint must be an HTTPS origin without a path, credentials, query or fragment",
    );
  // @spec SPEC-001#REQ-001 @adr ADR-001#DEC-001
  return url.origin;
}
