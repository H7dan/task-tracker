from django.urls import path

from . import views

urlpatterns = [
    path("", views.project_list, name="project_list"),
    path("new/", views.project_create, name="project_create"),
    path("<int:project_id>/", views.project_detail, name="project_detail"),
    path("<int:project_id>/settings/", views.project_settings, name="project_settings"),
    path("<int:project_id>/members/", views.project_members, name="project_members"),
    path(
        "<int:project_id>/members/<int:membership_id>/roles/",
        views.project_member_roles,
        name="project_member_roles",
    ),
    path("<int:project_id>/invitations/", views.project_invite, name="project_invite"),
    path(
        "<int:project_id>/invitations/<int:invitation_id>/revoke/",
        views.project_invitation_revoke,
        name="project_invitation_revoke",
    ),
]
