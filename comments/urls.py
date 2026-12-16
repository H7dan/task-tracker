from django.urls import path

from . import views

# Included under projects/<int:project_id>/tasks/<int:task_id>/comments/.
urlpatterns = [
    path("", views.comment_create, name="comment_create"),
]
