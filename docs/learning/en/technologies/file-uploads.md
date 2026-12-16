# File uploads

How a file travels from the browser to Django, and how the project decides whether to trust it. The rules are in [File storage](../../../architecture.md#file-storage-phase-2).

## multipart/form-data

A normal form sends `name=value&name=value`, which cannot carry bytes. A form with a file needs `enctype="multipart/form-data"`: the browser then splits the request body into parts, one per field, each with its own headers.

```
------boundary
Content-Disposition: form-data; name="files"; filename="report.docx"
Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document

<bytes of the file>
------boundary--
```

Without `enctype`, the browser sends only the file name, and Django receives no file. The `multiple` attribute on `<input type="file">` lets the user pick several files; each becomes its own part with the same field name.

## request.FILES and UploadedFile

Django parses the parts: text fields go to `request.POST`, files to `request.FILES`. A form gets both: `CommentForm(request.POST, request.FILES)`. Each file is an `UploadedFile` with:

- `name` — the file name without its path, cut to 255 characters;
- `size` — bytes;
- `content_type` — the type **the browser declared**;
- `read()`, `seek()`, `chunks()` — like a normal file.

Files up to 2.5 MB stay in memory (`InMemoryUploadedFile`); larger ones are written to a temporary file (`TemporaryUploadedFile`). Code does not need to care which one it got.

Django has no built-in field for several files. [comments/forms.py](../../../../comments/forms.py) follows the pattern from the Django docs: a widget with `allow_multiple_selected = True` and a `FileField` whose `clean()` cleans each file in the list.

Tests build uploads with `SimpleUploadedFile(name, content, content_type)` and pass them to `client.post(url, {"files": [file1, file2]})`.

## Why nothing the browser sends is trusted

Both the name and the declared type come from the client, and anyone can send any of them with a script. A file `invoice.pdf` declared as `application/pdf` can be a Windows program. So [comments/uploads.py](../../../../comments/uploads.py) checks the content itself:

- **Magic bytes.** Most formats start with a fixed signature: PNG with `\x89PNG`, PDF with `%PDF`, JPEG with `FF D8 FF`. The `filetype` library reads the first bytes and names the format.
- **Containers.** Some formats are containers, and the signature only names the container. DOCX, XLSX, and PPTX are ZIP archives (`PK\x03\x04`); the project opens the archive with `zipfile` and looks for the format's folder, `word/`, `xl/`, or `ppt/`. DOC, XLS, and PPT share the OLE container; telling them apart needs a full parser, so the OLE signature is enough.
- **Text** has no signature, so a TXT file is accepted when it decodes as UTF-8 and has no null bytes, which binary files almost always contain.

The first version used `filetype` for Office files too. A test with a typical OLE file showed that `filetype` named it PowerPoint by bytes that every OLE file has, so a real `.doc` would be rejected. A library's promise is checked with a test, not taken from its list of formats.

## Macros

Office files can carry VBA macros, programs that run when the document opens. In DOCX they live in a part named `vbaProject.bin`; a file with it is rejected. Part names in Office files ignore letter case, so the check lowers them first: `VBAPROJECT.BIN` is the same part.

## Size limits

`MAX_FILE_SIZE` is checked with `file.size` after Django has received the file. Django itself does not limit the size of file parts, so a huge upload is fully read before it is rejected. Production adds a request size limit at the reverse proxy, which rejects the request before Django sees it (step 4.3).

## Choosing files in the browser

The comment form and the task edit page hide the real `<input type="file">` and show a paperclip instead (step 2.5). A `<label for="id_files">` opens the picker of the input with that id, so the paperclip needs no script.

[file-picker.js](../../../../static/js/file-picker.js) lists the chosen files with a × each. Two browser details make it work:

- `input.files` is a `FileList`, which cannot be changed. A `DataTransfer` object builds a new list: add the files to `transfer.items`, then assign `input.files = transfer.files`. That is how × removes one file and a second choice adds to the first.
- A choice in the picker fires `input` first, then `change`. The script merges the old and the new files on `input`, so [file-limit.js](../../../../static/js/file-limit.js), which counts the files on `change`, already sees the merged list.

File names are put on the page with `textContent`, not `innerHTML`: a file named `<img onerror=...>.png` is then shown as text and never runs as markup.
