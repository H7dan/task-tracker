"""Smallest files that pass content detection, built in memory for upload tests."""

import io
import zipfile

from django.core.files.uploadedfile import SimpleUploadedFile

OLE_HEADER = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # Legacy Office (DOC, XLS, PPT) container


def ooxml(folder, macros=False, parts_before=0):
    """A DOCX, XLSX, or PPTX: a ZIP with the document folder after parts_before other parts."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        for number in range(parts_before):
            archive.writestr(f"customXml/item{number}.xml", "<item/>")
        archive.writestr(f"{folder}/document.xml", "<document/>")
        if macros:
            archive.writestr(f"{folder}/vbaProject.bin", b"macro")
    return buffer.getvalue()


CONTENT = {
    "jpg": b"\xff\xd8\xff\xe0" + b"\0" * 100,
    "png": b"\x89PNG\r\n\x1a\n" + b"\0" * 100,
    "webp": b"RIFF\0\0\0\0WEBPVP8 " + b"\0" * 100,
    "gif": b"GIF89a" + b"\0" * 100,
    "pdf": b"%PDF-1.7\n" + b"\0" * 100,
    "txt": "Plain text, ünïcode".encode(),
    "doc": OLE_HEADER + b"\0" * 100,
    "xls": OLE_HEADER + b"\0" * 100,
    "ppt": OLE_HEADER + b"\0" * 100,
    "docx": ooxml("word"),
    "xlsx": ooxml("xl"),
    "pptx": ooxml("ppt"),
}

MIME = {
    "jpg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
    "pdf": "application/pdf",
    "txt": "text/plain",
    "doc": "application/msword",
    "xls": "application/vnd.ms-excel",
    "ppt": "application/vnd.ms-powerpoint",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def upload(name="photo.png", content=None, content_type=None):
    """An uploaded file as a view receives it; content and type follow the extension."""
    extension = name.rpartition(".")[2]
    return SimpleUploadedFile(
        name,
        CONTENT[extension] if content is None else content,
        content_type or MIME.get(extension, "application/octet-stream"),
    )
