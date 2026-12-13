# Open Questions

This is the only place for undecided questions about MVP features. Questions are grouped by topic and marked with the phase they affect. When a question is decided, record the decision in the document that owns the rule (see [Documentation guide](../documentation-guide.md)) and delete the question here. Questions about features outside the MVP live with those features in [Innovations](../innovations/README.md).

None of these questions blocks Phase 1.

## Workflow (Phase 1, can wait)

- Should claiming and starting a pooled task become one action later?
- Should reassignment require a reason and notify the previous assignee?
- Should assigned users explicitly acknowledge or reject an assignment?
- Should tasks get per-project numbers such as `PRJ-12` instead of the global `Task #<id>`?
- Can the same user be both `developer` and `tester` of one task, testing their own work?

## Accounts (Phase 1, can wait)

- How does a user without a verified email recover a lost password? A Django system administrator can reset it with `manage.py changepassword` until a better process is chosen.
- Can users regenerate their account code?
- Should a user be able to decline an invitation explicitly instead of letting it expire?

## Files and storage (Phase 2)

- Is a total storage quota per project needed later?
- How long are files from Closed tasks retained?
- Should image previews and automatic compression be included?

## Release (Phase 4, can wait)

- Does keeping interface preferences in browser storage ([Browser storage](../architecture.md#browser-storage)) need a consent notice under the ePrivacy rules?

## Companies (Phase 3)

- Can a personal project be converted into a company project?
