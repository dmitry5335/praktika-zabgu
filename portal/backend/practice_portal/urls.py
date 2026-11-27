from django.contrib import admin
from django.urls import include, path

from api.main import api

admin.site.site_header = "Портал практики - администрирование"
admin.site.site_title = "Портал практики"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", api.urls),
    path("", include("portal.urls")),
]
