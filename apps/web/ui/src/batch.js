import { queryScope } from "./query.js";

// @spec SPEC-003#REQ-001 @spec SPEC-003#REQ-002 @adr ADR-003#DEC-001
export function batchOperation(draft) {
  const { action, field, mode, value = "" } = draft;
  // @spec SPEC-003#REQ-001 @adr ADR-003#DEC-001
  if (action === "labels") {
    const values = [
      ...new Set(
        value
          .split("\n")
          .map((v) => v.trim())
          .filter(Boolean),
      ),
    ];
    // @spec SPEC-003#REQ-001 @adr ADR-003#DEC-001
    if (mode === "reset") return { action: "metadata", reset: [field] };
    // @spec SPEC-003#REQ-001 @adr ADR-003#DEC-001
    if (!values.length && mode !== "replace")
      throw Error("Enter at least one label.");
    // @spec SPEC-003#REQ-001 @adr ADR-003#DEC-001
    return {
      action: "metadata",
      [mode === "replace" ? "set" : mode]: { [field]: values },
    };
  }
  // @spec SPEC-003#REQ-002 @adr ADR-003#DEC-001
  if (action === "favorite")
    return value === "reset"
      ? { action: "metadata", reset: ["favorite"] }
      : { action: "metadata", set: { favorite: value === "yes" } };
  // @spec SPEC-003#REQ-002 @adr ADR-003#DEC-001
  if (action === "date")
    return mode === "reset"
      ? { action: "metadata", reset: ["capture_time"] }
      : { action: "metadata", set: { capture_time: value || null } };
  // @spec SPEC-003#REQ-002 @adr ADR-003#DEC-001
  if (action === "move") {
    if (!value) throw Error("Choose a destination folder.");
    return { action: "move", folder_id: value };
  }
  // @spec SPEC-003#REQ-002 @adr ADR-003#DEC-001
  return { action };
}
// @spec SPEC-003#REQ-003 @adr ADR-003#DEC-002
export function routeFromScope(scope) {
  const route = {
    tab: scope.trash
      ? "Trash"
      : scope.folder
        ? "Folders"
        : scope.favorite
          ? "Favorites"
          : scope.duplicates
            ? "Duplicates"
            : "Photos",
    query: scope.q || "",
    folder: scope.folder || ".",
    filters: scope.filters || {},
    offset: 0,
    photoId: null,
    login: false,
    next: null,
    scope: {},
  };
  // @spec SPEC-003#REQ-003 @adr ADR-003#DEC-002
  const implicit = queryScope(route);
  for (const [key, fallback] of Object.entries({
    folder: null,
    duplicates: false,
    favorite: false,
    trash: false,
  })) {
    const wanted = scope[key] ?? fallback;
    if (wanted !== (implicit[key] ?? fallback)) route.scope[key] = wanted;
  }
  return route;
}
