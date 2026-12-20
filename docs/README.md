# Operator documentation

- [Specks adoption and checks](specks.md)
- [Ingestion and storage](../apps/photoflow/README.md)
- [Web service and Studio](../apps/web/README.md)
- [Web requirements and decisions](../apps/web/spec/README.md)
- [Google Photos package](../packages/google-photos/README.md)

Use one Markdown record per ID. Keep capabilities in flat SPEC-NNN.md files or numbered folders with specks.md. Keep independent PLAN-NNN.md records under plans/. Link requirement and decision sections in both directions.
Use @spec and @adr with section identifiers in source and tests, or adjacent PATH.specks.json mappings with spec and adr arrays. Only numeric SPEC-NNN#REQ-NNN and ADR-NNN#DEC-NNN identifiers resolve. Map older names to numbered sections and preserve the original source. Review roles in specks-policy.json. Only supervisors may grant permanent file or directory exemptions with reason and provenance.
Run `npx @lbsa71/specks@0.11.0 check` to validate the catalogues or `npx @lbsa71/specks@0.11.0 index --fix` to repair entries and add missing guides.
