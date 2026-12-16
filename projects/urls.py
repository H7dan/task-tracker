from django.urls import path

from . import views

urlpatterns = [
    path("", views.project_list, name="project_list"),
    path("new/", views.project_create, name="project_create"),
    path("<int:project_id>/", views.project_detail, name="project_detail"),
    path("<int:project_id>/settings/", views.project_settings, name="project_settings"),
    path("<int:project_id>/close/", views.project_close, name="project_close"),
    path("<int:project_id>/reopen/", views.project_reopen, name="project_reopen"),
    path("<int:project_id>/transfer/", views.project_transfer, name="project_transfer"),
    path("<int:project_id>/leave/", views.project_leave, name="project_leave"),
    path("<int:project_id>/members/", views.project_members, name="project_members"),
    path("<int:project_id>/members/<int:number>/", views.member_card, name="member_card"),
    path(
        "<int:project_id>/members/<int:membership_id>/remove/",
        views.project_member_remove,
        name="project_member_remove",
    ),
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
