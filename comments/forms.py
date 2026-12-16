from django import forms

from .models import Comment
from .uploads import ALLOWED_TYPES, MAX_FILES


class MultipleFileInput(forms.FileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    """A file input for several files; Django has none built in, so this follows its docs."""

    def __init__(self, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput())
        super().__init__(**kwargs)

    def clean(self, data, initial=None):
        files = data if isinstance(data, list | tuple) else [data] if data else []
        return [super(MultipleFileField, self).clean(file, initial) for file in files]


def files_field():
    """The file input of both forms; the limits and formats are checked by the services,
    the browser only filters the picker and stops more than 5 files. The input is hidden
    behind a paperclip (comments/_paperclip.html)."""
    return MultipleFileField(
        required=False,
        label="Files",
        help_text=f"Up to {MAX_FILES} files, 10 MB each: "
        + ", ".join(extension.upper() for extension in ALLOWED_TYPES),
        widget=MultipleFileInput(
            attrs={
                "accept": ",".join(f".{extension}" for extension in ALLOWED_TYPES),
                "data-max-files": MAX_FILES,
                "class": "visually-hidden",
            }
        ),
    )


class CommentForm(forms.Form):
    max_files = MAX_FILES  # For the browser-side note in _comment_form.html

    # Optional here: add_comment decides when an empty body is allowed.
    body = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Write a comment…"}),
        max_length=Comment._meta.get_field("body").max_length,
        required=False,
        label="Comment",
    )
    files = files_field()


class TaskAttachmentForm(forms.Form):
    """Files of a draft, sent with the task edit form."""

    max_files = MAX_FILES  # For the browser-side note in tasks/task_edit.html

    files = files_field()
