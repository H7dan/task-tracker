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
| [Roles and task workflow](roles-and-workflow.md) | Roles, permissions, task field editing, statuses, transitions, default comments, assignment, member removal, task release, visibility, list sorting, closed scopes |
| [Data model](data-model.md) | Entities, fields, constraints, limits and expiration periods, indexes, audit event catalog, audit-log access |
| [Architecture](architecture.md) | Applications, layers, development environment and versions, infrastructure, permission enforcement, transactions, services overview, security layers, testing priorities |
| [Implementation phases](phases.md) | Delivery order, phase scope, phase completion criteria |
| [Open questions](open-questions/README.md) | Every undecided question about MVP features |
| [Innovations](innovations/README.md) | Deferred features and postponed improvements, grouped by importance, with their questions |
| `low-level/phase-N/` | Field types, permission codes, service signatures, and pages for phase N |

## Rules

- High-level documents win. When low-level documentation contradicts them, either fix the low-level document or change the high-level rule first.
- Low-level documents refine high-level rules and never introduce new business rules silently.
- A short repetition is allowed only when it is needed to read a document on its own, for example a checklist; it must link to the owning section.
- Undecided questions about MVP features go only to [Open questions](open-questions/README.md). A decided question is moved into the owning document and deleted from the list.
- Deferred features and improvements that can be skipped for now go to [Innovations](innovations/README.md) under High, Medium, or Low importance. When work on one starts, its rules move into the owning document and the item is deleted.
- Mark features that belong to a later phase with `(Phase N)`.
- Function-level details such as parameter meaning and edge cases move to docstrings once the code exists. Low-level documents then describe only the structure and link to the code.
- Write documentation in English.

## Low-level phase contents

Each `low-level/phase-N/` directory contains:

- `models.md` — models with Django field types, choices, constraints, and indexes;
- `permissions.md` — permission codes and the role mapping;
- `services.md` — service functions with inputs, checks, effects, audit events, and errors;
- `pages.md` — URLs, access rules, and available actions for each page.

## Definition of done

Documentation for a phase is ready for coding when:

- no open question is marked as blocking that phase;
- every transition, permission, and page of the phase is described in one place;
- every model field of the phase has a type and every service has its checks and effects listed (complete error lists are tracked in [Innovations](innovations/README.md));
- high-level and low-level documents do not contradict each other.
