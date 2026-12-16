from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="registration/login.html",
                                                redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("places/", views.places, name="places"),
    path("places/own/", views.own_place, name="own_place"),
    path("places/<uuid:ext_id>/", views.place_detail, name="place_detail"),
    path("applications/", views.applications, name="applications"),
    path("applications/<uuid:pk>/withdraw/", views.application_withdraw, name="application_withdraw"),
    path("assignment/", views.assignment, name="assignment"),
    path("assignment/print/", views.assignment_print, name="assignment_print"),
    path("diary/", views.diary, name="diary"),
    path("report/", views.report, name="report"),
    path("report/file/<uuid:pk>/", views.report_file, name="report_file"),
    path("company/", views.company_home, name="company_home"),
    path("company/contracts/", views.company_contracts, name="company_contracts"),
    path("company/assignment/<uuid:ext_id>/diary/", views.company_diary, name="company_diary"),
    path("company/assignment/<uuid:ext_id>/review/", views.company_review, name="company_review"),
]
