# Plans

<!-- specks:index -->
<!-- /specks:index -->

Design every plan and task to maximize safe subagent parallelism. Keep small plans simple. For large efforts, the supervisor groups independent lanes under an Epic. Use one scoped plan per milestone. Set Lane and Milestone together. State the outcome, file ownership, test inputs and acceptance evidence. Agree on interfaces first. List only real prerequisites in Requires as comma-separated SPEC-NNN#REQ-NNN IDs. Each must pass review before dispatch. Plans sharing a spec take turns. Explain any task ordering.

Catalogue every live plan, including blocked plans. Domain guides list their immediate children. Use independent PLAN-NNN.md files with Status: ready, an optional Epic label and a line such as Implements: SPEC-010#REQ-001, SPEC-020. Reserve each requirement once. Retire each plan after scoped review.
Run `npx @lbsa71/specks@0.11.0 check` to validate the catalogues or `npx @lbsa71/specks@0.11.0 index --fix` to repair entries and add missing guides.
