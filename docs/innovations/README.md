# Innovations

Deferred features and postponed improvements, grouped by importance. Nothing here belongs to the current [phase plan](../phases.md).

When work on an item starts, decide its questions, write its rules into the owning document (see [Documentation guide](../documentation-guide.md)), add it to a phase, and delete it here.

## High

Needed soon after the core works.

- **Service error lists.** Complete the error list of every Phase 1 service in [Phase 1 services](../low-level/phase-1/services.md) once the base implementation exists.
- **Account deactivation.** Is deactivation performed only by a Django system administrator? What happens to the user's memberships, owned projects, and assigned tasks?
- **Invitation emails and in-app notifications.**
  - Should invitations also be sent by email?
  - Is an in-app notification center with read and unread states needed?
  - Should users receive a reminder before an invitation expires?
  - Should project administrators see invitation delivery and viewing status?

## Medium

- **Contacts and friend requests.** Project invitations use account codes until this exists.
  - How is a contact request accepted, rejected, blocked, or removed?
  - Can invitations be restricted to accepted contacts?
  - What profile information is visible before and after becoming contacts?
  - Are contact groups, aliases, or favorites needed?
- **Advanced task list filtering and sorting.** A rough idea, to be refined before work starts: pick the values to show in a column, such as only `Rework` and `Testing in progress` or only `high` priority, and sort within that selection. Is it combined with the filter tabs or a separate control? Is the selection kept in the URL and in [browser storage](../architecture.md#browser-storage)?
- **Direct messages between users**, started from the profile card of a project member (step 1.9). Who may write to whom, and are messages limited to shared projects? Are they delivered by email, in the application, or both? Related to contacts and real-time chat.
- **Grace period for leaving** a project or company, such as 3 days, before access ends. Requires scheduled background jobs.
- **Client notifications.** Do clients need email notifications about task progress?
- **Subtasks and dependencies.**
- **Task boards and analytics.**
- **Custom roles and statuses.**
- **Antivirus scanning of uploads.**

## Low

- **API integrations.**
- **Time tracking.**
- **Real-time chat.**
