"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
from django.views.generic import RedirectView
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.contrib.auth.decorators import login_required
from django.urls import include, path
from django.views.decorators.http import require_GET
from django.views.generic import RedirectView

from accounts.urls import invitation_urlpatterns
from comments.urls import file_urlpatterns, follow_urlpatterns

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("invitations/", include(invitation_urlpatterns)),
    path("projects/", include("projects.urls")),
    path("projects/<int:project_id>/tasks/", include("tasks.urls")),
    path("projects/<int:project_id>/tasks/<int:task_id>/comments/", include("comments.urls")),
    path("projects/<int:project_id>/tasks/<int:task_id>/", include(follow_urlpatterns)),
    path("projects/<int:project_id>/files/", include(file_urlpatterns)),
    path("projects/<int:project_id>/audit/", include("audit.urls")),
    path(
        "",
        login_required(require_GET(RedirectView.as_view(pattern_name="project_list"))),
        name="home",
    ),
]
