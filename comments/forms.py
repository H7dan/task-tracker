from django import forms

from .models import Comment


class CommentForm(forms.Form):
    # Optional here: add_comment decides when an empty body is allowed.
    body = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4}),
        max_length=Comment._meta.get_field("body").max_length,
        required=False,
        label="Comment",
    )
