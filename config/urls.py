"""URL configuration for the Campus Events project."""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("", include("events.urls")),
    path("", TemplateView.as_view(template_name="home.html"), name="home"),
]
