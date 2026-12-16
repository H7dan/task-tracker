---
description: Run one implementation step from docs/phases.md
argument-hint: "[step number, e.g. 1.3; default: the next step from CLAUDE.md]"
---

Run implementation step **$ARGUMENTS** of this project. If no step number is given, take the next step from "Current state" in CLAUDE.md.

The rules below link to their owning documents; when a document and this command disagree, the document wins.

## 1. Load context

- CLAUDE.md and docs/documentation-guide.md.
- docs/phases.md: the scope of this step, its kind (coding, documentation `N.0`, or acceptance), and the **Done when** of its phase.
- The high-level documents the step touches and docs/low-level/phase-N/ of its phase.
- Code of earlier steps: reuse its patterns (services, permission helpers, tests, templates) instead of inventing new ones.
- docs/learning/en/README.md: technologies that are already explained.

## 2. Check readiness

For a coding step, stop and report instead of coding if the low-level documentation for the step is missing, contradicts high-level documents, or an open question blocks it.

## 3. Plan and wait for confirmation

Reply in Russian with: the goal, files to create or change, models, services, pages, and tests to add, and assumptions and questions numbered 1, 2, 3. Do not write code until I confirm.

When a part of a page or service from the documentation is deferred to another step, record it in that step's row in docs/phases.md, so no part is left without a step.

## 4. Do the step

### Coding step

- Write tests first for permissions, transitions, and services (see "Testing priorities" in docs/architecture.md), then the code that makes them pass.
- Work in small portions and run pytest after each one.
- Business rules come only from the documents. If the code needs a rule they do not have, stop and ask; undecided questions go to docs/open-questions/README.md, deferred ideas to docs/innovations/README.md.
- Implement nothing outside the step's scope. Changes that come up during the step are handled by size, as described in "Steps" in docs/phases.md.
- Style new pages with the existing stylesheet and components in the same step.
- Before the report, run /code-review on the step's changes and fix confirmed findings, each with a test.

### Documentation step (N.0)

- List the phase's open questions with options and a recommendation, numbered for me; write each decision into its owning document and delete the question.
- Write docs/low-level/phase-N/ as described in docs/documentation-guide.md until it meets the definition of done there.
- Refine the phase's step table in docs/phases.md: drop "(preliminary)", split steps that do not fit one session, keep the acceptance step last.

### Acceptance step

- Check every **Done when** criterion of the phase. Run the end-to-end scenario in the running application and give me the same scenario as manual steps.
- Apply all migrations to an empty database.
- Review the phase's code for bugs and mismatches with the documents; fix findings with a test each.
- For every open question of the phase that could wait: decide it with me or move it to docs/innovations/README.md. Handle innovations items tied to this phase.

## 5. Finish

The step is done when (see "Steps" in docs/phases.md):

1. The checks from "Local development" in README.md pass: ruff check, ruff format check, pytest, and makemigrations check.
2. Implemented parts of models.md and services.md are trimmed (see "Lifecycle of low-level documents" in docs/documentation-guide.md).
3. The learning note and its Russian translation are written in the short form from "Learning notes" in docs/documentation-guide.md, with new technology notes and both README indexes updated (documentation steps skip this).
4. Other documents are checked for contradictions and stale links.
5. "Current state" in CLAUDE.md names the next step.
6. An entry for this step is appended to .worklog/worklog.md (local, git-ignored) in the format described at the top of that file.

Then report in Russian: what changed, how to check it yourself (commands, URLs, user actions), what is left open, and a proposed commit message. Do not commit until I ask.
