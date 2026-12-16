from django.urls import path

from . import views

# Included under projects/<int:project_id>/audit/.
urlpatterns = [
    path("", views.audit_log, name="audit_log"),
]
