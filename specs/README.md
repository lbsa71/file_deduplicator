# Specifications

<!-- specks:index -->
- [SPEC-001 Manual server preference](001-worker-origin/specks.md)
- [SPEC-002 Stable content checks](002-stable-content-checks/specks.md)
- [SPEC-003 Open saved views and prepare batch edits](003-saved-workspace/specks.md)
- [SPEC-004 Bind page pairing to PhotoFlow and the selected Google account](004-page-pairing/specks.md)
- [SPEC-005 Reuse validated source JSON](005-source-cache/specks.md)
- [SPEC-006 Recover media placement from a persisted intent](006-move-recovery/specks.md)
- [SPEC-007 Preserve local photo decisions by content](007-local-photo-decisions/specks.md)
- [SPEC-008 Measure application filesystem access](008-filesystem-metrics/specks.md)
- [SPEC-009 Look up settlements offline](SPEC-009.md)
- [SPEC-010 Extract embedded metadata through ExifTool](SPEC-010.md)
<!-- /specks:index -->

Describe one durable capability in SPEC-NNN.md or in a numbered folder with specks.md. List a paired Spec Kit folder through its specks.md. Link to an unpaired spec.md for authoring. Use a Status line with ready, active, blocked, implemented (existing behavior, no dispatch or approval) or done in Specks records. Link each requirement to a decision. Domain guides list their immediate children.

Run `npx @lbsa71/specks@0.11.0 check` to validate the catalogues or `npx @lbsa71/specks@0.11.0 index --fix` to repair entries and add missing guides.

Use [RFC 8174](https://www.rfc-editor.org/info/rfc8174/) for requirement levels. Only uppercase keywords carry their BCP 14 meanings. Use MUST for obligations, SHOULD for recommendations and MAY for options.
