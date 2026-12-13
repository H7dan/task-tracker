from django import forms

from .models import Task


class TaskForm(forms.Form):
    title = forms.CharField(max_length=Task._meta.get_field("title").max_length, required=False)
    description = forms.CharField(widget=forms.Textarea, required=False)
    priority = forms.ChoiceField(choices=Task.Priority.choices)
    # type="date" shows the browser's date picker, which sends YYYY-MM-DD.
    due_date = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )
