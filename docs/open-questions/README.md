# Open Questions

This directory tracks decisions that can be postponed without blocking the initial domain model.

## Invitations and notifications

- Should project invitations appear only on a pending invitations page, or also trigger email notifications?
- Is a full in-app notification center needed, with read and unread states?
- Should users receive a reminder before the 3-day invitation expires?
- Should project administrators see invitation delivery and viewing status?

## Contacts

The Contacts feature is deferred. Project invitations use the account code before this feature exists.

- How is a contact request accepted, rejected, blocked, or removed?
- Can project invitations be restricted to accepted contacts later?
- Should users be able to regenerate their account code, and what happens to pending requests?
- What profile information is visible before and after becoming contacts?
- Are contact groups, aliases, or favorites needed?

## Task assignment and reassignment

- When may a creator or project administrator replace the current executor or tester?
- Should reassignment require a reason and notify the previous assignee?
- May the same user execute and test the same task when they hold both roles?
- Should assigned users explicitly acknowledge or reject an assignment?

## Closed tasks

- Can a Closed task be reopened?
- Which roles may reopen it?
- Which status should a reopened task receive?
- Should Closed tasks be hidden by default or shown in a separate filter?

## Status comments

- What default comment text should be used for each transition?
- May the transition comment be edited after the transition, or only before confirmation?
- Should selected transitions require additional details beyond the default text?

## Screenshots and storage

- Is a total storage quota per project needed later?
- How long should screenshots from Closed tasks be retained?
- Should image previews and automatic compression be included in the MVP?
- Is antivirus scanning required for uploaded documents?

## Account and project administration

- Should email be added later for verification, notifications, and password recovery?
- How is a password recovered before email support exists?
- Who may create a new project and become its first project administrator?
- Is account deactivation performed only by a Django system administrator?
- Is a separate organization or company level needed above projects in a later version?
