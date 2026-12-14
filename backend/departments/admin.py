from django.contrib import admin

from departments.models import Department


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "head_name", "is_active")
    list_filter = ("is_active", "code")
    search_fields = ("name", "code")
