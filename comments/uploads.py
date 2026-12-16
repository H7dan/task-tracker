"""Upload validation and storage keys; rules are in docs/architecture.md#file-storage-phase-2."""

import os
import uuid
import zipfile

import filetype
from django.core.exceptions import ValidationError

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_FILES = 5

# The formats from docs/data-model.md: extension -> the type the content must be detected as.
ALLOWED_TYPES = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
    "pdf": "application/pdf",
    "txt": "text/plain",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
# Declared by browsers for any type the operating system does not know, such as DOCX on a
# computer without Office; the content check still has to confirm the type.
UNKNOWN_TYPES = {"", "application/octet-stream"}
# Other names some browsers and Windows setups declare for an allowed type.
DECLARED_ALIASES = {
    "image/jpeg": {"image/pjpeg"},
    ALLOWED_TYPES["docx"]: {"application/x-zip-compressed"},
    ALLOWED_TYPES["xlsx"]: {"application/x-zip-compressed"},
    ALLOWED_TYPES["pptx"]: {"application/x-zip-compressed"},
}
# DOC, XLS, and PPT share this container; its first bytes do not tell them apart.
OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
LEGACY_OFFICE_EXTENSIONS = {"doc", "xls", "ppt"}
# Office Open XML files are ZIP archives with the document in one of these folders.
OOXML_FOLDERS = {"docx": "word/", "xlsx": "xl/", "pptx": "ppt/"}
# filetype needs only the first bytes to recognize an image or a PDF.
SIGNATURE_SIZE = 8192


def validate_upload(file):
    """Return the confirmed MIME type of an uploaded file, or raise ValidationError naming it.

    Checks size, extension, the type declared by the browser, the type detected from the
    content, and macros in Office Open XML files. Leaves the file at its start.
    """
    name = file.name
    if not 0 < file.size <= MAX_FILE_SIZE:
        raise ValidationError(f"«{name}» must be larger than 0 bytes and at most 10 MB.")
    extension = os.path.splitext(name)[1][1:].lower()
    mime_type = ALLOWED_TYPES.get(extension)
    if mime_type is None:
        raise ValidationError(f"«{name}» has a file type that cannot be attached.")
    declared = {mime_type} | UNKNOWN_TYPES | DECLARED_ALIASES.get(mime_type, set())
    file.seek(0)
    if file.content_type not in declared or not _content_matches(file, extension, mime_type):
        raise ValidationError(f"«{name}» is not a valid .{extension} file.")
    file.seek(0)
    return mime_type


def _content_matches(file, extension, mime_type):
    if extension == "txt":
        # Text has no signature: accept UTF-8 without null bytes, which binary files contain.
        data = file.read()
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return False
        return b"\0" not in data
    if extension in LEGACY_OFFICE_EXTENSIONS:
        return file.read(len(OLE_SIGNATURE)) == OLE_SIGNATURE
    if extension in OOXML_FOLDERS:
        return _is_office_document(file, OOXML_FOLDERS[extension])
    kind = filetype.guess(file.read(SIGNATURE_SIZE))
    return kind is not None and kind.mime == mime_type


def _is_office_document(file, folder):
    """Whether the ZIP holds the format's folder; raises for macros, which make it unsafe."""
    try:
        with zipfile.ZipFile(file) as archive:
            # Part names in Office files ignore letter case.
            parts = [part.lower() for part in archive.namelist()]
    except zipfile.BadZipFile:
        return False
    if any(part.endswith("vbaproject.bin") for part in parts):
        raise ValidationError(f"«{file.name}» contains macros and cannot be attached.")
    return any(part.startswith(folder) for part in parts)


def storage_key(task):
    """A new key for a task's file; the original name stays in the database only."""
    return f"projects/{task.project_id}/tasks/{task.pk}/{uuid.uuid4()}"
