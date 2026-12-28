import test from "node:test";
import assert from "node:assert/strict";
import { batchOperation, routeFromScope } from "./batch.js";
import { queryScope, normalizeFilters } from "./query.js";
import { followLink, parseRoute, routeURL } from "./routes.js";

// @spec SPEC-003#REQ-001 @adr ADR-003#DEC-001
test("label operations preserve names containing commas and separate reset from clear", () => {
  assert.deepEqual(
    batchOperation({
      action: "labels",
      field: "people",
      mode: "add",
      value: " Ellen  \n\nDoe, Jane\nEllen",
    }),
    { action: "metadata", add: { people: ["Ellen", "Doe, Jane"] } },
  );
  assert.deepEqual(
    batchOperation({
      action: "labels",
      field: "tags",
      mode: "reset",
      value: "",
    }),
    { action: "metadata", reset: ["tags"] },
  );
  assert.deepEqual(
    batchOperation({
      action: "labels",
      field: "tags",
      mode: "replace",
      value: "",
    }),
    { action: "metadata", set: { tags: [] } },
  );
  assert.throws(() =>
    batchOperation({ action: "labels", field: "tags", mode: "add", value: "" }),
  );
});
// @spec SPEC-003#REQ-002 @adr ADR-003#DEC-001
test("favourite no is an explicit false override", () => {
  assert.deepEqual(batchOperation({ action: "favorite", value: "no" }), {
    action: "metadata",
    set: { favorite: false },
  });
  assert.deepEqual(batchOperation({ action: "favorite", value: "reset" }), {
    action: "metadata",
    reset: ["favorite"],
  });
});
// @spec SPEC-003#REQ-003 @adr ADR-003#DEC-002
test("opening a saved scope restores its predicates and resets pagination", () => {
  const route = routeFromScope({
    folder: "folders/Family",
    q: "Christmas",
    duplicates: true,
    filters: { people: ["Ellen"] },
  });
  assert.equal(route.tab, "Folders");
  assert.equal(route.folder, "folders/Family");
  assert.equal(route.query, "Christmas");
  assert.equal(route.offset, 0);
  assert.equal(route.photoId, null);
  assert.equal(route.login, false);
  assert.equal(route.next, null);
  assert.deepEqual(route.scope, { duplicates: true });
  const destination = parseRoute(routeURL(route));
  assert.equal(destination.login, false);
  assert.equal(destination.next, null);
  assert.equal(destination.photoId, null);
  assert.equal(destination.offset, 0);
  assert.equal(destination.query, "Christmas");
  assert.deepEqual(destination.filters, { people: ["Ellen"] });
});

// @spec SPEC-003#REQ-003 @adr ADR-003#DEC-002
test("every saved scope combination survives navigation and photo links", () => {
  const canonical = (scope) => ({
    q: "",
    folder: null,
    duplicates: false,
    favorite: false,
    trash: false,
    ...scope,
    filters: normalizeFilters(scope.filters),
  });
  for (const folder of [null, ".", "folders/Family & friends"])
    for (const duplicates of [false, true])
      for (const favorite of [false, true])
        for (const trash of [false, true]) {
          const scope = {
            q: "Ellen",
            folder,
            duplicates,
            favorite,
            trash,
            filters: { people: ["Ellen"], favorite: "no" },
          };
          const route = routeFromScope(scope);
          const view = parseRoute(routeURL(route));
          const photo = parseRoute(routeURL({ ...route, photoId: "photo-1" }));
          assert.equal(view.query, scope.q);
          assert.equal(photo.query, scope.q);
          assert.deepEqual(view.filters, scope.filters);
          assert.deepEqual(photo.filters, scope.filters);
          assert.deepEqual(
            canonical(queryScope(view)),
            canonical(scope),
            JSON.stringify(scope),
          );
          assert.deepEqual(
            canonical(queryScope(photo)),
            canonical(scope),
            JSON.stringify(scope),
          );
        }
});

// @spec SPEC-003#REQ-003 @adr ADR-003#DEC-002
test("ordinary saved view URLs stay concise", () => {
  assert.equal(
    routeURL(routeFromScope({ filters: { people: ["Ellen"] } })),
    "/photos?person=Ellen",
  );
  assert.equal(
    routeURL(routeFromScope({ favorite: true, filters: {} })),
    "/favorites",
  );
  assert.equal(
    routeURL(routeFromScope({ folder: ".", filters: {} })),
    "/folders",
  );
});

// @spec SPEC-003#REQ-001 @adr ADR-003#DEC-001
test("remove retains its mode and requires at least one label", () => {
  const draft = { action: "labels", field: "albums", mode: "remove" };
  const value = " Trip\r\nBeach\nTrip ";
  assert.deepEqual(batchOperation({ ...draft, value }), {
    action: "metadata",
    remove: { albums: ["Trip", "Beach"] },
  });
  assert.throws(() => batchOperation(draft), /Enter at least one label/);
  assert.deepEqual(batchOperation({ ...draft, mode: "replace", value }), {
    action: "metadata",
    set: { albums: ["Trip", "Beach"] },
  });
});

// @spec SPEC-003#REQ-002 @adr ADR-003#DEC-001
test("date overrides, exact destination and parameterless actions keep their intent", () => {
  assert.deepEqual(batchOperation({ action: "favorite", value: "yes" }), {
    action: "metadata",
    set: { favorite: true },
  });
  assert.deepEqual(batchOperation({ action: "date", value: "2018-12-24" }), {
    action: "metadata",
    set: { capture_time: "2018-12-24" },
  });
  assert.deepEqual(batchOperation({ action: "date" }), {
    action: "metadata",
    set: { capture_time: null },
  });
  assert.deepEqual(batchOperation({ action: "date", mode: "reset" }), {
    action: "metadata",
    reset: ["capture_time"],
  });
  assert.throws(
    () => batchOperation({ action: "move" }),
    /Choose a destination/,
  );
  assert.deepEqual(batchOperation({ action: "move", value: "folder-a" }), {
    action: "move",
    folder_id: "folder-a",
  });
  for (const action of ["trash", "restore"]) {
    assert.deepEqual(batchOperation({ action, value: "unused" }), { action });
  }
});

// @spec SPEC-003#REQ-003 @adr ADR-003#DEC-002
test("saved scopes use the first matching collection and reset other route fields", () => {
  const scope = {
    trash: true,
    favorite: true,
    duplicates: true,
    folder: "folders/Family",
  };
  const trashRoute = routeFromScope(scope);
  assert.equal(trashRoute.tab, "Trash");
  assert.deepEqual(trashRoute.scope, {
    folder: "folders/Family",
    favorite: true,
    duplicates: true,
  });
  assert.deepEqual(
    Object.fromEntries(
      new URL(routeURL(trashRoute), "https://app.invalid").searchParams,
    ),
    {
      scope_folder: "folders/Family",
      scope_favorite: "true",
      scope_duplicates: "true",
    },
  );
  assert.equal(routeFromScope({ ...scope, trash: false }).tab, "Folders");
  assert.equal(
    routeFromScope({ favorite: true, duplicates: true }).tab,
    "Favorites",
  );
  assert.equal(routeFromScope({ duplicates: true }).tab, "Duplicates");
  assert.deepEqual(routeFromScope({}), {
    tab: "Photos",
    query: "",
    folder: ".",
    filters: {},
    offset: 0,
    photoId: null,
    login: false,
    next: null,
    scope: {},
  });
});

// @spec SPEC-003#REQ-001 @spec SPEC-003#REQ-002 @adr ADR-003#DEC-001
test("generic identifiers remain subject to the label presence check before forwarding", () => {
  const draft = { action: "labels", field: "tags", mode: "custom" };
  assert.throws(() => batchOperation(draft), /Enter at least one label/);
  assert.deepEqual(batchOperation({ ...draft, value: "Trip" }), {
    action: "metadata",
    custom: { tags: ["Trip"] },
  });
  assert.deepEqual(
    batchOperation({ ...draft, mode: "action", value: "Trip" }),
    {
      action: { tags: ["Trip"] },
    },
  );
  assert.deepEqual(batchOperation({ action: "custom" }), { action: "custom" });
  assert.deepEqual(batchOperation({ action: "favorite", value: "custom" }), {
    action: "metadata",
    set: { favorite: false },
  });
});

// @spec SPEC-003#REQ-003 @adr ADR-003#DEC-002
test("saved favourite view preserves an explicit contrary favourite predicate", () => {
  const route = routeFromScope({ favorite: true, filters: { favorite: "no" } });
  assert.equal(route.tab, "Favorites");
  assert.deepEqual(route.scope, {});
  const restored = parseRoute(routeURL(route));
  assert.deepEqual(restored.filters, { favorite: "no" });
  assert.deepEqual(queryScope(restored), {
    favorite: true,
    filters: { favorite: "no" },
  });
});

// @spec SPEC-003#REQ-001 @adr ADR-003#DEC-001
test("place hierarchy uses the same label replace and reset payloads", () => {
  const draft = { action: "labels", field: "place" };
  assert.deepEqual(
    batchOperation({ ...draft, mode: "replace", value: "Town\nCountry\nTown" }),
    { action: "metadata", set: { place: ["Town", "Country"] } },
  );
  assert.deepEqual(batchOperation({ ...draft, mode: "reset" }), {
    action: "metadata",
    reset: ["place"],
  });
});

// @spec SPEC-003#REQ-003 @adr ADR-003#DEC-002
test("opening an unfiltered saved view replaces filters from the current route", () => {
  let active = parseRoute("/photos?person=Ellen&favorite=yes&offset=100");
  assert.deepEqual(active.filters, { people: ["Ellen"], favorite: "yes" });
  const href = routeURL(routeFromScope({ filters: {} }));
  const event = {
    button: 0,
    currentTarget: { getAttribute: () => href },
    preventDefault() {
      this.defaultPrevented = true;
    },
  };
  followLink(event, (destination) => {
    active = parseRoute(destination);
  });
  assert.equal(event.defaultPrevented, true);
  assert.deepEqual(active.filters, {});
  assert.equal(active.offset, 0);
});

// @spec SPEC-003#REQ-003 @adr ADR-003#DEC-002
test("following a saved view clears the previous sign-in or photo route", () => {
  const saved = routeFromScope({ q: "Winter", filters: { people: ["Ellen"] } });
  const signIn = parseRoute("/login?next=%2Ffolders%2FFamily");
  assert.equal(signIn.login, true);
  assert.equal(signIn.next, "/folders/Family");
  const photo = parseRoute("/photos/previous?offset=100");
  assert.equal(photo.photoId, "previous");
  assert.equal(photo.offset, 100);
  for (const previous of [signIn, photo]) {
    let active = previous;
    followLink(
      {
        button: 0,
        currentTarget: { getAttribute: () => routeURL(saved) },
        preventDefault() {},
      },
      (destination) => {
        active = parseRoute(destination);
      },
    );
    assert.equal(active.login, false);
    assert.equal(active.next, null);
    assert.equal(active.photoId, null);
    assert.equal(active.offset, 0);
    assert.equal(active.query, "Winter");
    assert.deepEqual(active.filters, { people: ["Ellen"] });
  }
});

// @spec SPEC-003#REQ-001 @spec SPEC-003#REQ-002 @adr ADR-003#DEC-001
test("blank add, remove, and move inputs from the form are rejected", () => {
  for (const field of ["tags", "people", "albums"]) {
    for (const mode of ["add", "remove"]) {
      assert.throws(
        () => batchOperation({ action: "labels", field, mode, value: "" }),
        /Enter at least one label/,
      );
    }
  }
  assert.throws(
    () => batchOperation({ action: "move", value: "" }),
    /Choose a destination/,
  );
});
