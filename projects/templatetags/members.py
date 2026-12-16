from django import template
from django.urls import reverse
from django.utils.html import format_html

register = template.Library()


def member_link(members, user):
    """A user's name on a project page, linked to their profile card.

    members comes from projects.selectors.member_directory(). Takes a user or a user id,
    because audit event changes store ids.
    """
    if user is None or user == "":
        return "—"
    membership = members.get(getattr(user, "pk", user))
    if membership is None:
        # Not a member of this project, such as an invitee: no number and no card.
        return (user.get_full_name() or "Invited user") if hasattr(user, "pk") else "—"
    url = reverse("member_card", args=[membership.project_id, membership.number])
    return format_html('<a href="{}" data-member-card>{}</a>', url, membership.label)


@register.simple_tag(takes_context=True)
def member(context, user):
    """{% member user %}: needs "members" in the context, so a page makes one query for names."""
    return member_link(context["members"], user)
