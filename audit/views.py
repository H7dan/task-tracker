from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from projects.access import member_permissions
from projects.selectors import member_projects

from .selectors import project_events_visible_to

PAGE_SIZE = 50


@login_required
def audit_log(request, project_id):
    # 404, not 403, for non-members: the project's existence is not revealed.
    project = get_object_or_404(member_projects(request.user), pk=project_id)
    events = project_events_visible_to(request.user, project).select_related(
        "actor", "affected_user", "task"
    )
    context = {
        "project": project,
        "permissions": member_permissions(request.user, project),
        "page": Paginator(events, PAGE_SIZE).get_page(request.GET.get("page")),
    }
    return render(request, "audit/audit_log.html", context)
