from django.urls import path

from . import views

# Included under projects/<int:project_id>/tasks/<int:task_id>/comments/.
urlpatterns = [
    path("", views.comment_create, name="comment_create"),
]

# Included under projects/<int:project_id>/tasks/<int:task_id>/attachments/.
task_attachment_urlpatterns = [
    path("", views.task_attachments_add, name="task_attachments"),
]

# Included under projects/<int:project_id>/files/.
file_urlpatterns = [
    path("<str:kind>/<int:attachment_id>/", views.attachment_open, name="attachment_open"),
    path(
        "<str:kind>/<int:attachment_id>/remove/", views.attachment_remove, name="attachment_remove"
    ),
]
