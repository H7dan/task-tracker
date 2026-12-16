import re

import pytest
from django.core.exceptions import ValidationError

from comments.tests.files import CONTENT, MIME, OLE_HEADER, ooxml, upload
from comments.uploads import ALLOWED_TYPES, MAX_FILE_SIZE, storage_key, validate_upload

MB = 1024 * 1024


def test_allowed_types_match_the_data_model():
    """The formats listed in docs/data-model.md, plus JPEG spelled out."""
    assert set(ALLOWED_TYPES) == set(CONTENT) | {"jpeg"}


@pytest.mark.parametrize("extension", sorted(CONTENT))
def test_every_allowed_format_passes(extension):
    assert validate_upload(upload(f"file.{extension}")) == MIME[extension]


def test_extension_is_case_insensitive():
    assert validate_upload(upload("SCAN.JPEG", CONTENT["jpg"], "image/jpeg")) == "image/jpeg"


@pytest.mark.parametrize("extension", sorted(CONTENT))
def test_unknown_declared_type_is_accepted_when_content_matches(extension):
    """Browsers declare application/octet-stream for types the operating system does not know."""
    file = upload(f"file.{extension}", content_type="application/octet-stream")

    assert validate_upload(file) == MIME[extension]


@pytest.mark.parametrize("content_type", ["", "application/octet-stream"])
def test_missing_or_unknown_declared_type_is_accepted(content_type):
    assert validate_upload(upload("report.docx", content_type=content_type))


@pytest.mark.parametrize(
    ("name", "content_type"),
    [("photo.jpg", "image/pjpeg"), ("report.docx", "application/x-zip-compressed")],
)
def test_known_declared_aliases_are_accepted(name, content_type):
    assert validate_upload(upload(name, content_type=content_type))


@pytest.mark.parametrize("extension", ["doc", "xls", "ppt"])
def test_legacy_office_needs_only_the_container_signature(extension):
    """DOC, XLS, and PPT share one container; its first bytes do not tell them apart."""
    typical = OLE_HEADER.ljust(512, b"\0") + b"\xfd\xff\xff\xff\xfe\xff\xff\xff".ljust(2048, b"\0")

    assert validate_upload(upload(f"file.{extension}", typical)) == MIME[extension]


def test_office_document_folder_may_come_after_other_parts():
    file = upload("report.docx", ooxml("word", parts_before=6))

    assert validate_upload(file) == MIME["docx"]


def test_validation_leaves_the_file_ready_for_upload():
    file = upload("report.docx")

    validate_upload(file)

    assert file.tell() == 0


def test_file_of_exactly_10_mb_passes():
    file = upload("big.pdf", CONTENT["pdf"].ljust(MAX_FILE_SIZE, b"\0"))

    assert MAX_FILE_SIZE == 10 * MB
    assert validate_upload(file) == "application/pdf"


@pytest.mark.parametrize("size", [0, 10 * MB + 1])
def test_size_out_of_limits_is_rejected(size):
    file = upload("big.pdf", CONTENT["pdf"].ljust(size, b"\0")[:size])

    with pytest.raises(ValidationError, match="big.pdf"):
        validate_upload(file)


@pytest.mark.parametrize(
    "name", ["notes", "setup.exe", "script.js", "archive.zip", "macros.docm", "page.html", ".png"]
)
def test_other_extensions_are_rejected(name):
    with pytest.raises(ValidationError, match=re.escape(name)):
        validate_upload(upload(name, CONTENT["png"], "image/png"))


def test_wrong_declared_type_is_rejected():
    with pytest.raises(ValidationError):
        validate_upload(upload("photo.png", content_type="text/html"))


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("photo.png", CONTENT["jpg"]),  # Another image format
        ("spec.pdf", b"MZ\x90\0" + b"\0" * 100),  # A Windows executable
        ("report.docx", ooxml("xl")),  # A spreadsheet renamed to a document
        ("sheet.xls", CONTENT["pdf"]),
        ("report.docx", CONTENT["png"]),
        ("photo.jpg", b"not an image at all"),
    ],
)
def test_content_must_match_the_extension(name, content):
    with pytest.raises(ValidationError, match=re.escape(name)):
        validate_upload(upload(name, content))


@pytest.mark.parametrize("content", [b"text\0with null", "Cp1251 текст".encode("cp1251")])
def test_text_must_be_utf8_without_null_bytes(content):
    with pytest.raises(ValidationError):
        validate_upload(upload("notes.txt", content))


@pytest.mark.parametrize(
    ("extension", "folder"), [("docx", "word"), ("xlsx", "xl"), ("pptx", "ppt")]
)
def test_office_files_with_macros_are_rejected(extension, folder):
    with pytest.raises(ValidationError, match="macros"):
        validate_upload(upload(f"report.{extension}", ooxml(folder, macros=True)))


def test_macro_check_ignores_letter_case():
    """Part names in Office files are case-insensitive, so a renamed part still holds macros."""
    file = upload("report.docx", ooxml("word", macros=True).replace(b"vbaProject", b"VBAPROJECT"))

    with pytest.raises(ValidationError, match="macros"):
        validate_upload(file)


def test_damaged_office_archive_is_rejected():
    damaged = ooxml("word")[:200]

    with pytest.raises(ValidationError):
        validate_upload(upload("report.docx", damaged))


def test_storage_key_holds_ids_and_a_random_name(team, task_in):
    task = task_in("todo")

    key = storage_key(task)

    assert re.fullmatch(rf"projects/{task.project_id}/tasks/{task.pk}/[0-9a-f-]{{36}}", key)
    assert storage_key(task) != key
