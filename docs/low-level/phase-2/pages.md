# Phase 2: Pages

Phase 2 adds sections to the task page and file URLs. The access legend, POST and CSRF rules, confirmation dialogs, and the member name links from [Phase 1 pages](../phase-1/pages.md) apply; pages use the shared stylesheet.

## Task page

`/projects/<id>/tasks/<task_id>/` is compact, so comments get most of the room (step 2.5). Order of the page: the title and action buttons; the fields table on the left with Description and Files on the right, stacked on narrow screens; Status history; Comments.

**Status history** is a collapsible panel titled "Status history (N)", closed on every page load.

**Files** (step 2.4; under the description since step 2.5):

- Content: the task's own files in upload order, attached on the edit page of a draft ([Task fields](../../roles-and-workflow.md#task-fields)). Each row shows the filename as a link to the file URL, the size, the uploader, and the upload time. A file removed after finalization is a row "File removed by <member>, <time>" without the name or link; a file removed from a draft leaves no row.
- Empty state: the heading and list are not shown.
- Remove button on each file while `can_remove_attachments(task, permissions)` or `can_change_task_files(user, task, permissions)` is true. It opens the shared question dialog "Remove «<filename>»? The file will be deleted for good." without a pause.

File links, here and in comments, open in a new tab, so the task page with a typed comment stays open; images and PDF are shown there, other files download.

**Comments** (step 2.2 for text, step 2.3 for files, step 2.5 for the compact form):

- Content: comments oldest first. Each one shows the author, the time, the body with line breaks, and its files the same way as the Files rows, including removed files and the Remove button for administrators. A long word without spaces wraps instead of widening the page.
- Empty state: "No comments yet."
- Primary action: a form at the end, shown while `can_comment(task)` is true; otherwise a short note: "The task is closed." or "The project is closed." The text area grows with its text up to 60% of the window height. Inside its frame, at the bottom right, are a paperclip that opens the file picker and the Add comment button. Chosen files appear above the text with a × each; a new choice adds to them. The limits and allowed formats are under the frame.
- An empty comment, or one of only spaces, without files, and a choice of more than 5 files are stopped in the browser with a note above the field, so the user stays on the task page; the form page below remains for errors found by the server.

## Task edit page

`/projects/<id>/tasks/<task_id>/edit/` ([Phase 1 pages](../phase-1/pages.md)) gets an Attach files button with the same chosen-file list and limits, shown while `can_change_task_files(user, task, permissions)` is true, that is, for the editors of a draft. Fields and files are saved together or not at all, so after an error, such as an invalid file, the form page shows it with the typed values; files must be chosen again.

## URLs

| URL | Access | Content and actions |
|---|---|---|
| `/projects/<id>/tasks/<task_id>/comments/` | Member | POST adds a comment and redirects to the comment on the task page. GET, and POST with a validation error, show the form as a page with the error and the typed text; files must be chosen again, because browsers cannot refill a file input. Step 2.2 |
| `/projects/<id>/files/<kind>/<attachment_id>/` | Member | `kind` is `comment` or `task`. Responds with a redirect to a presigned URL. A removed attachment or one from another project returns 404. Step 2.3 |
| `/projects/<id>/files/<kind>/<attachment_id>/remove/` | `attachment.remove`, or a draft's editor for its task files | POST only, from the task page question; removes the attachment and redirects back to the task page at the file's comment or the Files list. An error, such as a file already removed, is shown there in the error dialog. Step 2.4 |

File links on pages point to the file URL, never to a presigned URL, so a page left open does not hold an expired link.

## Audit log

`EVENT_LABELS` and `describe()` in [audit/descriptions.py](../../../audit/descriptions.py) get the Phase 2 events, each in the step that adds the event:

| Event | Label | Sentence |
|---|---|---|
| `comment.created` | Comment | "commented on Task #3", plus "with 2 files" when it has attachments |
| `attachment.added` | File added | "attached «spec.pdf» to Task #3" |
| `attachment.removed` | File removed | "removed a file uploaded by <member> from Task #3"; like the task page, it does not show the file name, which stays only in `changes` |
