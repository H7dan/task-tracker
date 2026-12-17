from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import render
from django.views.decorators.http import require_GET

from projects.access import member_permissions
from projects.selectors import get_member_project, member_directory

from .descriptions import EVENT_LABELS, describe
from .selectors import project_events_visible_to

PAGE_SIZE = 50


@login_required
@require_GET
def audit_log(request, project_id):
    project = get_member_project(request.user, project_id)
    events = project_events_visible_to(request.user, project).select_related(
        "actor", "affected_user", "task"
    )
    members = member_directory(project)
    page = Paginator(events, PAGE_SIZE).get_page(request.GET.get("page"))
    for event in page:
        event.label = EVENT_LABELS[event.event_type]
        event.sentence = describe(event, members)
    context = {
        "project": project,
        "permissions": member_permissions(request.user, project),
        "members": members,
        "page": page,
        "query": {},  # the log has no filters: page links carry only the page
    }
    return render(request, "audit/audit_log.html", context)
