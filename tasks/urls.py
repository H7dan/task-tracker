from django.urls import path

from . import views

# Included under projects/<int:project_id>/tasks/, so every task URL names its project.
urlpatterns = [
    path("", views.task_list, name="task_list"),
    path("new/", views.task_create, name="task_create"),
    path("<int:task_id>/", views.task_detail, name="task_detail"),
    path("<int:task_id>/edit/", views.task_edit, name="task_edit"),
    path("<int:task_id>/claim/", views.task_claim, name="task_claim"),
    path(
        "<int:task_id>/transition/<slug:to_status>/",
        views.task_transition,
        name="task_transition",
    ),
    path("<int:task_id>/assign/", views.task_assign, name="task_assign"),
    path("<int:task_id>/tester/", views.task_tester, name="task_tester"),
]
