from rest_framework import serializers

from departments.models import Department


class DepartmentSerializer(serializers.ModelSerializer):
    officer_count = serializers.SerializerMethodField()
    open_complaints = serializers.SerializerMethodField()
    categories = serializers.SerializerMethodField()

    class Meta:
        model = Department
        fields = (
            "id",
            "code",
            "name",
            "description",
            "contact_email",
            "contact_phone",
            "head_name",
            "is_active",
            "officer_count",
            "open_complaints",
            "categories",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at", "officer_count", "open_complaints", "categories")

    def get_officer_count(self, obj) -> int:
        return obj.officers.filter(is_active=True).count()

    def get_open_complaints(self, obj) -> int:
        return obj.open_complaints

    def get_categories(self, obj) -> list[str]:
        return obj.default_category_codes()


class DepartmentWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = (
            "code",
            "name",
            "description",
            "contact_email",
            "contact_phone",
            "head_name",
            "is_active",
        )
