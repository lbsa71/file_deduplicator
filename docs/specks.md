# Adopting Specks in PhotoFlow

## Work log

- At `be083a1`, `npx @lbsa71/specks@0.11.0 --version` printed `0.11.0`.
  Assessment of the clean checkout found 241 tracked entries, 44,926 text
  lines and 15 unknown file roles.
- Policy commit `422a1a7` classified all paths. The original baseline in
  `6470aa4` recorded 177 files missing citations and 22 missing guides.
  No permanent exemptions were granted. Keep that baseline and its history.
- The first capability is the desktop worker's manual server preference.
  Existing user guides and tests describe the intended behavior. Review
  the preference helper separately from pairing, permissions and transport.

## Checks from the repository root

Use full Git history, Python 3.11+ and Node 22.14+ with the pinned CLI.
Review [the project rules](../CONTRIBUTING.md) and [the Specks workflow](../CONTRIBUTORS.md)
before changing behavior.

```sh
npx @lbsa71/specks@0.11.0 doctor
npx @lbsa71/specks@0.11.0 check
python3 -c 'import json, subprocess; subprocess.run(json.load(open("speck.json"))["test"], check=True)'
npx @lbsa71/specks@0.11.0 retrofit --baseline
```

The unit command uses the Python and Node standard libraries. It needs no
package installation, user account, media, or credentials. The explicit test
list in [speck.json](../speck.json) excludes files that use real resources.
When adding or splitting a suite, check [file roles](../specks-policy.json),
update the list and verify the number of cases collected. A mixed file gets
no unit credit until its isolated cases are separated. Test helpers and
fixtures are imported by their suites.

After `make setup-web`, run `npx @lbsa71/specks@0.11.0 test-non-unit` to run the
full legacy core, web, UI and Google package checks. This includes some of the
same cases as the unit command. Count them only once. The browser, PAM and
live checks in the application guides remain separate operational procedures.

## Continue the retrofit

Use `npx @lbsa71/specks@0.11.0 retrofit --baseline --next` to inspect the next
unreviewed excerpt. Keep original documents and cite the evidence for intent.
Use `Status: implemented` for existing behavior. Record unresolved intent for
operator review. Update the spec and decision before a fix, then plan the
change and start with a failing test. An existing implementation needs
characterization evidence without a behavior change.

When a tracked gap closes, run `npx @lbsa71/specks@0.11.0 baseline --refresh`.
Check and commit the narrowed baseline with the changes. Select review IDs
from the committed revision, commit the claims, and run
`npx @lbsa71/specks@0.11.0 rate ID` from a clean checkout. Inspect and commit
the verdict before the next review. A scoped strict check covers only its
selection. Use unfiltered `retrofit --strict` to measure the whole project.
