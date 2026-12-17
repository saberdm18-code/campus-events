"""URL configuration for the Campus Events project."""

from django.contrib import admin
from django.urls import include, path

from events import views as event_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("", include("events.urls")),
    path("", event_views.home, name="home"),
]
