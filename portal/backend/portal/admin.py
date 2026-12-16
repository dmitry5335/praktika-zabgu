from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group as PermissionGroup

from .models import (Application, Assignment, CompanySupervisor, Contract, DiaryEntry, Group, Organization,
                     OutboxEvent, Place, Practice, ReportVersion, Review, Student, UniversitySupervisor, User)


admin.site.unregister(PermissionGroup)


@admin.register(User)
class PortalUserAdmin(UserAdmin):
    list_display = ("username", "full_name", "role", "is_active", "is_staff", "last_login")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = UserAdmin.fieldsets + (("Портал практики", {"fields": ("role", "full_name")}),)


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "direction", "course", "ext_id", "synced_at")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("full_name", "group", "record_book", "user", "synced_at")
    list_filter = ("group",)
    search_fields = ("full_name", "record_book")


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "inn", "address", "synced_at")


@admin.register(CompanySupervisor)
class CompanySupervisorAdmin(admin.ModelAdmin):
    list_display = ("full_name", "organization", "position", "user")


@admin.register(UniversitySupervisor)
class UniversitySupervisorAdmin(admin.ModelAdmin):
    list_display = ("full_name", "position", "email")


@admin.register(Practice)
class PracticeAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "start_date", "end_date", "report_deadline", "enrollment_open")


@admin.register(Place)
class PlaceAdmin(admin.ModelAdmin):
    list_display = ("title", "organization", "practice", "slots", "free_slots", "published")
    list_filter = ("organization", "published")


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ("number", "organization", "date", "status", "scan_uploaded_at")
    list_filter = ("status",)


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("student", "status", "kind", "place", "company_name", "company_inn", "created_at")
    list_filter = ("status", "kind")


class DiaryInline(admin.TabularInline):
    model = DiaryEntry
    extra = 0


class ReportInline(admin.TabularInline):
    model = ReportVersion
    extra = 0
    fields = ("version", "file_name", "uploaded_at", "status", "comment", "reviewed_at")
    readonly_fields = ("uploaded_at",)


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("number", "student", "place", "status", "order_number", "grade")
    list_filter = ("status", "practice")
    inlines = [DiaryInline, ReportInline]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("assignment", "supervisor", "recommended_grade", "submitted_at")


@admin.register(ReportVersion)
class ReportVersionAdmin(admin.ModelAdmin):
    list_display = ("assignment", "version", "file_name", "status", "uploaded_at", "reviewed_at")
    list_filter = ("status",)


@admin.register(OutboxEvent)
class OutboxEventAdmin(admin.ModelAdmin):
    list_display = ("id", "type", "created_at", "delivered")
    list_filter = ("type", "delivered")
