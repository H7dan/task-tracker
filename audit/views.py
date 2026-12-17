from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from projects.access import member_permissions
from projects.selectors import member_directory, member_projects

from .descriptions import EVENT_LABELS, describe
from .selectors import project_events_visible_to

PAGE_SIZE = 50


@login_required
def audit_log(request, project_id):
    # 404, not 403, for non-members: the project's existence is not revealed.
    project = get_object_or_404(member_projects(request.user), pk=project_id)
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
