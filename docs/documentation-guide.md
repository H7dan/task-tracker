# Documentation Guide

This guide explains how the project documentation is organized and maintained.

## Two levels

**High-level documentation** describes what the system does and the rules it follows. It is stable and does not depend on code structure. It answers "what" and "why".

**Low-level documentation** describes how one implementation phase is built: pages, model field types, permission codes, and service signatures. It answers "how" and is written immediately before coding the phase.

| Level | Location | Written | Changes when |
|---|---|---|---|
| High-level | `docs/*.md` | Before any phase | A business rule changes |
| Low-level | `docs/low-level/phase-N/` | Before phase N is coded | The implementation plan for phase N changes |

## Single source of truth

Each rule is written in exactly one document. Other documents link to it instead of copying it, so a change is made in one place and cannot drift out of sync.

| Document | Owns |
|---|---|
| [Requirements](requirements.md) | Product purpose, user-facing behavior, scope |
| [Roles and task workflow](roles-and-workflow.md) | Roles, permissions, task field editing, statuses, transitions, default comments, assignment, member removal, task release, visibility, list sorting, closed projects |
| [Data model](data-model.md) | Entities, fields, constraints, limits and expiration periods, indexes, audit event catalog, audit-log access |
| [Architecture](architecture.md) | Applications, layers, development environment and versions, infrastructure, browser storage, permission enforcement, transactions, services overview, error handling and logging, request handling, security layers, testing priorities |
| [Implementation phases](phases.md) | Delivery order, phase scope, phase completion criteria |
| [Open questions](open-questions/README.md) | Every undecided question about MVP features |
| [Innovations](innovations/README.md) | Deferred features and postponed improvements, grouped by importance, with their questions |
| `low-level/phase-N/` | Field types, permission codes, service signatures, and pages for phase N |
| [Learning notes](learning/en/README.md) | Explanations of implemented code and the technologies it uses; never the source of a rule |

## Rules

- High-level documents win. When low-level documentation contradicts them, either fix the low-level document or change the high-level rule first.
- Low-level documents refine high-level rules and never introduce new business rules silently.
- Business rules, what users can do and see, such as allowed formats and limits, change only by the user's decision. Technical means, such as a library or the way a rule is checked, are a plan until their step is coded: when one fails in practice, the step replaces it and records the replacement in the owning document in the same step.
- Nothing changes silently: every change to a rule or a technical means is reported to the user when it is made and named in the step report.
- A written rule or technical means is a starting point, not a constraint: when a better or simpler option appears, it is proposed to the user with its trade-offs.
- A short repetition is allowed only when it is needed to read a document on its own, for example a checklist; it must link to the owning section.
- Undecided questions about MVP features go only to [Open questions](open-questions/README.md). A decided question is moved into the owning document and deleted from the list.
- Deferred features and improvements that can be skipped for now go to [Innovations](innovations/README.md) under High, Medium, or Low importance. When work on one starts, its rules move into the owning document and the item is deleted.
- Mark features that belong to a later phase with `(Phase N)`.
- Once code exists, its details live in the code, not in low-level documents (see [Lifecycle of low-level documents](#lifecycle-of-low-level-documents)).
- Write documentation in English. The only exception is the Russian translation of the learning notes in `learning/ru/`.

## Learning notes

Learning notes explain what was built and how the technologies behind it work, so the code can be studied step by step. They describe and link; business rules stay in their owning documents.

- `learning/en/` is the original. `learning/ru/` is its Russian translation with the same file structure. Both are changed in the same commit.
- `technologies/` has one file per technology. A technology is explained once; step notes link to it.
- `steps/` has one file per implementation step, named after the step, for example `1.1-project-skeleton.md`. Each step note covers two things, briefly: what was done and how it works. Notes written before Phase 2 use a longer structure and are kept as they are.
- A coding or acceptance step is not done until its learning note is written; documentation steps need none (see [Implementation phases](phases.md#steps)).
- Python, SQL, Docker, and git basics are explained briefly; everything else in detail.

## Low-level phase contents

Each `low-level/phase-N/` directory contains:

- `models.md` — models with Django field types, choices, constraints, and indexes;
- `permissions.md` — permission codes and the role mapping;
- `services.md` — service functions with inputs, checks, effects, audit events, and errors;
- `pages.md` — URLs, access rules, and available actions for each page, and what the user sees: the content shown, the empty state, and the primary action.

A phase that adds no models or pages, such as the code audit of Phase 3, has one `audit.md` instead: an inventory of the existing code and numbered findings, each with the step that fixes it. A step deletes the findings it fixed; after the phase the inventory stays as a map. Phase 5, which packages the application in Docker, likewise has one `containers.md`: the image, its services, and the settings they need; once implemented it is trimmed like `models.md` and `services.md`.

## Lifecycle of low-level documents

A low-level document is a plan written in words before coding. After the code exists, the code becomes the source of truth for its details, so the document keeps only a map.

1. **Before coding**: full detail — field types, constraints, checks, effects, and errors.
2. **When a step is implemented**: the parts it implemented are trimmed in the same commit. Details move to docstrings and code comments first, so nothing is lost; the document keeps a short list of what exists and links to the code.
3. **Not yet implemented parts** keep full detail until their step.

This applies to `models.md` and `services.md`. `pages.md`, `permissions.md`, and the inventory of `audit.md` stay complete: they are maps of pages and role permissions that remain useful after implementation.

## Definition of done

Documentation for a phase is ready for coding when:

- no open question is marked as blocking that phase;
- every transition, permission, and page of the phase is described in one place;
- every model field of the phase has a type and every service has its checks and effects listed (complete error lists may wait for the code and then live in the service docstrings);
- high-level and low-level documents do not contradict each other.
