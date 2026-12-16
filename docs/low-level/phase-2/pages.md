# Phase 2: Pages

Phase 2 adds sections to the task page and file URLs. The access legend, POST and CSRF rules, confirmation dialogs, and the member name links from [Phase 1 pages](../phase-1/pages.md) apply; pages use the shared stylesheet.

## Task page

`/projects/<id>/tasks/<task_id>/` gets two sections. Order of the page: fields, Description, Attachments, Status history, Comments.

**Attachments** (step 2.4):

- Content: the task's files in upload order. Each row shows the filename as a link to the file URL, the size, the uploader, and the upload time. A removed file is a row "File removed by <admin>, <time>" without the name or link.
- Empty state: "No attachments."
- Primary action: an upload form with a file input for up to 5 files and an Upload button, shown while `can_comment(task)` is true. A choice of more than 5 files is stopped in the browser with a note above the field, as in the comment form.
- Remove button on each file while `can_remove_attachments(task, permissions)` is true. It opens the shared question dialog "Remove «<filename>»? The file will be deleted for good." without a pause.

**Comments** (step 2.2 for text, step 2.3 for files):

- Content: comments oldest first. Each one shows the author, the time, the body with line breaks, and its files the same way as the Attachments rows, including removed files and the Remove button.
- Empty state: "No comments yet."
- Primary action: a form at the end with a text area, a file input for up to 5 files with the limits and allowed formats under it (step 2.3), and an Add comment button, shown while `can_comment(task)` is true. Otherwise the form is replaced by a short note: "The task is closed." or "The project is closed."
- An empty comment, or one of only spaces, without files, and a choice of more than 5 files are stopped in the browser with a note above the field, so the user stays on the task page; the form page below remains for errors found by the server.

## URLs

| URL | Access | Content and actions |
|---|---|---|
| `/projects/<id>/tasks/<task_id>/comments/` | Member | POST adds a comment and redirects to the comment on the task page. GET, and POST with a validation error, show the form as a page with the error and the typed text; files must be chosen again, because browsers cannot refill a file input. Step 2.2 |
| `/projects/<id>/tasks/<task_id>/attachments/` | Member | POST only; uploads task attachments and redirects to the Attachments section. A validation error is shown there as a message, because the form has no typed text to keep. Step 2.4 |
| `/projects/<id>/files/<kind>/<attachment_id>/` | Member | `kind` is `comment` or `task`. Responds with a redirect to a presigned URL. A removed attachment or one from another project returns 404. Step 2.3 |
| `/projects/<id>/files/<kind>/<attachment_id>/remove/` | `attachment.remove` | POST only, from the task page question; removes the attachment and redirects back to the task page at the file's comment or the Attachments section. An error, such as a file already removed, is shown there as a message. Step 2.4 |

File links on pages point to the file URL, never to a presigned URL, so a page left open does not hold an expired link.

## Audit log

`EVENT_LABELS` and `describe()` in [audit/descriptions.py](../../../audit/descriptions.py) get the Phase 2 events, each in the step that adds the event:

| Event | Label | Sentence |
|---|---|---|
| `comment.created` | Comment | "commented on Task #3", plus "with 2 files" when it has attachments |
| `attachment.added` | File added | "attached «spec.pdf» to Task #3" |
| `attachment.removed` | File removed | "removed a file uploaded by <member> from Task #3"; like the task page, it does not show the file name, which stays only in `changes` |
