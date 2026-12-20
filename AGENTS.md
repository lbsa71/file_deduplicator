# Working on this repository

Before every iteration, including retries and reviews, ask yourself “Am I really working on the task at hand?” Name the outcome and take the smallest step that delivers or verifies it. Pursue a prerequisite only if it blocks that outcome. Record unrelated findings separately. Stop when the agreed criteria and required checks pass.

For every fix, update the governing spec and ADR first. Record the expected behavior and the decision or why it still applies. Then write the plan and tasks. Only then implement, starting with a failing regression test for behavior changes. Workers verify both updates precede the plan. If either is missing, stop and return the gap to the controller before planning or editing.

Read [PhotoFlow’s contribution rules](CONTRIBUTING.md) and [the Specks workflow](CONTRIBUTORS.md).
Follow [the unit test policy](adrs/ADR-000.md) for Specks checks. Read docs/README.md before
starting. Cite governing sections in source and tests. Stop on
missing or conflicting requirements or decisions. Never guess a policy.
In a Specks worker session return a blocked result to the controller.
The controller alone owns commits, status transitions and artifact removal
in managed sessions. Never publish or push from a worker.

Design every plan and task to maximize safe subagent parallelism. Keep small plans simple. For large efforts, the supervisor groups independent lanes under an Epic. Use one scoped plan per milestone. Set Lane and Milestone together. State the outcome, file ownership, test inputs and acceptance evidence. Agree on interfaces first. List only real prerequisites in Requires as comma-separated SPEC-NNN#REQ-NNN IDs. Each must pass review before dispatch. Plans sharing a spec take turns. Explain any task ordering.

Use “Where does this change belong?” in CONTRIBUTORS.md to choose between spec, ADR and docs.

Use [RFC 8174](https://www.rfc-editor.org/info/rfc8174/) for requirement levels. Only uppercase keywords carry their BCP 14 meanings. Use MUST for obligations, SHOULD for recommendations and MAY for options.

Resolve mechanics. Escalate decisions. Fix regressions, failed tests and recoverable environment problems within your scope and phase permissions. Retry only when safe and likely to help, and stop at the retry limit or when progress stalls. Never weaken a check, discard work or expand scope. Workers report evidence to the controller, which handles stale checkouts, mechanical merge conflicts, transient provider errors and malformed replies. Pause only affected work for a missing or conflicting requirement or architecture decision, competing behaviors, an action needing authorization or exhausted safe recovery. The controller preserves both changes, verifies the result against current main and reruns all gates. For a genuine escalation the supervisor gives the job, goal, evidence, attempts, impact, options and recommendation, asks the specific question and keeps the hold visible until an explicit operator answer.

ULTRA-SDD. Cite each consequential choice at its method, function, test or distinct branch. Use the exact @spec requirement for behavior and @adr decision for design. Cite both when both govern. Keep both kinds per traced file. A file header alone cannot cover independent choices. For formats without comments use an adjacent mapping and name the affected key in the governing section. Record missing authority before implementing.

This repository uses Specks. Supervisors run `npx @lbsa71/specks seed` and follow the brief.
Before grandfathering, run `npx @lbsa71/specks@0.11.0 assess`. For assessment only, report and stop.

Use Specks 0.11.0 for this adoption. Keep the existing web specifications, decisions and qualification evidence. See [the adoption log](docs/specks.md) for the test split and review procedure.
