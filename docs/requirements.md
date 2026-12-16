# Product Requirements

This document describes what the product does and why, from the user's point of view. Detailed rules live in the documents that own them:

- roles, permissions, workflow, assignment, and visibility: [Roles and task workflow](roles-and-workflow.md);
- entities, constraints, and audit events: [Data model](data-model.md);
- technical structure and security layers: [Architecture](architecture.md);
- delivery order: [Implementation phases](phases.md).

## Purpose

A project-based task manager for managers, developers, testers, administrators, and clients. Access and permissions are granted separately for each project.

## Users and accounts

- A user registers with a unique login and a password and can sign in immediately.
- The profile asks the user to add and confirm an email, and every page reminds them until it is confirmed. One email may be used by several accounts.
- Passwords are stored only as hashes. A forgotten password is reset through a link sent to the confirmed email. An account without a confirmed email cannot recover its password by itself; a Django system administrator sets a new one with `manage.py changepassword`.
- Each account receives a public account code of 10 characters, such as `K7MPX3QHRT`. Other users use it to send invitations; it is never a credential. The code is shown only in the user's own profile, because it is needed only to receive invitations.
- Users edit their own first name, last name, and password. A new account has no name.
- The login is used only to sign in and is shown only in the user's own profile.
- Inside a project, every member has a [member number](data-model.md#projectmembership). A member is shown by first and last name, or as `Member N` when both are empty. When two members of the project have the same name, the number is added: `Bob (#4)`.
- A click on a member's name opens a profile card with the name, project roles, joining date, and open task count. A former member's card shows the name and that they are no longer a member.
- Outside a member list, a user without a project number is shown by name: pending invitations show the project name and the inviter's name when they have one, and the project's pending invitations show the invitee's name or `Invited user`.

## Projects and membership

- Any signed-in user can create a project and becomes its owner and first administrator.
- Users see only projects where they have an active membership.
- A project administrator invites registered users by account code. An invitation expires after [a fixed period](data-model.md#projectinvitation), only the invited account can accept it, and a user cannot receive a second open invitation to the same project.
- Users see their pending invitations on a dedicated page. Email notifications about invitations are deferred.
- After a user joins, the administrator assigns project roles. A user can hold several roles in one project.
- Administrators can remove members, and members can leave a project. Their open tasks return to shared pools so work is never stuck on someone who has left. The same happens when a member loses a role a task needs.
- The owner can transfer ownership and can close or reopen the project. A closed project is read-only.

## Tasks

- A task is created instantly as a draft assigned to its creator, with no required fields. A title is optional (see [Task fields](roles-and-workflow.md#task-fields)), and specifications can be attached as files.
- The creator finalizes the draft by assigning a developer or sending it to the shared development pool.
- Work moves through development, testing, rework, production, and closure. Every status change requires a short comment, and the developer's comment explains where to check the result.
- After rework, the task returns to the same developer and later to the same tester.
- Managers assign and reassign work; task creators, developers, and testers can also claim tasks from shared pools.
- Tasks are closed instead of deleted and can be reopened with a reason.

## Task list

- Every active member can open every task in the project.
- The list opens with `My tasks`. Users can switch to all tasks, any pool, or completed tasks.

## Comments and files (Phase 2)

- Every active member can comment on tasks and attach images or documents within the [upload limits](data-model.md#commentattachment-and-taskattachment-phase-2).
- Files can also be attached directly to a task while it is a draft, by whoever edits the draft; later files go into comments.
- Comments cannot be edited or deleted in the MVP. Project administrators can remove attachments, and the editors of a draft can remove its task attachments.
- File links are temporary and are issued only to project members.

## Companies (Phase 3)

- A user can create a company or join one by invitation; a user belongs to at most one company at a time.
- Company owners and administrators manage employees and create company projects, choosing which employees join each project.
- Company membership never grants project access by itself.
- Removing an employee, or an employee leaving, freezes their access to the company's projects until each project administrator decides what to do.
- The owner can transfer ownership and can close or reopen the company. A closed company and its projects are read-only.

## Audit logs

Important changes are recorded in company and project audit logs that cannot be edited. Administrators see the full log; other members see a limited part. The [event catalog](data-model.md#event-catalog) and [access rules](data-model.md#audit-log-access) are defined in Data model.

## Deferred features

Features outside the MVP are tracked in [Innovations](innovations/README.md).

## MVP completion criteria

The MVP is complete when every phase in [Implementation phases](phases.md) meets its completion criteria, including:

- every rule in [Roles and task workflow](roles-and-workflow.md) is covered by automated permission and workflow tests;
- users cannot read or change anything in projects where they have no active membership;
- every important change produces an audit event in the same transaction;
- PostgreSQL migrations initialize an empty database.
