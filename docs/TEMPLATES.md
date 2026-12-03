# Templates (Section 8)

## T1. TASK ASSIGNMENT
```text
ID: T-___   Tool: ___   Branch: feat/___   Gate: ___
Goal (one sentence):
Files you may edit:
Files you must NOT edit:
Read first:
Acceptance criteria (testable):
Tests to run:
Depends on: T-___
Budget guard: at 70% write a checkpoint; at 80% stop and hand off, even if unfinished.
```

## T2. TASK COMPLETION REPORT
```text
ID: T-___   Tool: ___   Branch / commit: ___
Status (IMPLEMENTED / LOCALLY TESTED / INTEGRATION TESTED / DEPLOYED / VERIFIED LIVE): ___
Files created:                 Files modified:
Tests run (command -> result):
Decisions made (ids):
Known gaps:
Next action:
```

## T3. ERROR REPORT
```text
Date / tool: ___   Task: T-___   ERROR_LOG id: E-___
Exact command or action:
Full error output (no secrets):
Category: config | dependency | implementation | API integration | environment
Root cause (evidence, not a guess):
Attempt 1: change -> result
Attempt 2: change -> result      (STOP here; request independent review if still failing)
Final fix / verification command / result:
```

## T4. USAGE CHECKPOINT
```text
Tool / account: ___   Meter reading (percent) or observed signal: ___   (never invent a number)
Threshold reached: 60 (evaluate) | 70 (checkpoint) | 75 (no new tasks) | 80 (full handoff)
Current task: T-___   Remaining effort estimate: ___   Can finish safely? yes / no
Checkpoint written to: docs/handoffs/HANDOFF-<tool>.md   Commit: ___
```

## T5. AGENT HANDOFF
```text
Overall status:                     Branch + latest commit:
Tasks completed:                    Files created / modified:
Decisions (ids):                    Architecture notes:
Working features (with status word):
Incomplete features:
Bugs / errors, fixes attempted, fixes verified:
Tests run and results:
Env var names / dependencies needed (names only):
Unresolved questions:
Risks / known limits:
EXACT NEXT ACTION (one sentence):
Commands to continue:
First step for the next tool: read this, inspect the repo, verify every claim.
```

## T6. GATE VERIFICATION
```text
Gate: G___   Date / commit: ___   Environment URLs: ___
Checks (pass / fail + evidence link):
 [ ] Alice can sign in      [ ] Bob can sign in
 [ ] An action on surface X shows on surface Y within 10 s
 [ ] Cross-user conflict detected, holder named, at least 2 alternatives
 [ ] Back-to-back accepted
Failures -> ERROR_LOG ids:
Gate result: PASS / FAIL
```

## State files
- `PROJECT_MASTER_PLAN.md`: requirements checklist mapped to PDF sections, roadmap, gates (rarely changes).
- `PROJECT_STATUS.md`: one row per requirement with a status word and an evidence link.
- `ARCHITECTURE.md`: architecture as built, including the contract.
- `TASK_BOARD.md`: tasks, owner, files, dependencies, status, branch (owner edits).
- `DECISIONS.md`: dated decisions, dependency additions, scaffolding log.
- `ERROR_LOG.md`: every error with root cause and verified fix.
- `HANDOFF.md`: owner's index of current handoffs.
- `docs/handoffs/HANDOFF-<tool>.md`: each tool's own handoff, overwritten each time (history lives in Git).
- `TEST_REPORT.md`: dated results with commit and environment. These feed the final report.
