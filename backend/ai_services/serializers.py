from rest_framework import serializers


class TextInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(max_length=5000)

    def validate_description(self, value):
        cleaned = value.strip()
        if len(cleaned) < 10:
            raise serializers.ValidationError("Provide at least 10 characters of complaint text.")
        return cleaned


class ClassifyRequestSerializer(TextInputSerializer):
    pass


class RouteRequestSerializer(TextInputSerializer):
    category = serializers.CharField(max_length=40, required=False, allow_blank=True)


class PriorityRequestSerializer(TextInputSerializer):
    category = serializers.CharField(max_length=40, required=False, allow_blank=True)


class DuplicateRequestSerializer(serializers.Serializer):
    complaint = serializers.IntegerField(required=False)
    title = serializers.CharField(max_length=200, required=False, allow_blank=True)
    description = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    category = serializers.CharField(max_length=40, required=False, allow_blank=True)
    latitude = serializers.FloatField(required=False, allow_null=True)
    longitude = serializers.FloatField(required=False, allow_null=True)
    limit = serializers.IntegerField(required=False, default=5, min_value=1, max_value=20)

    def validate(self, attrs):
        if not attrs.get("complaint") and not attrs.get("description"):
            raise serializers.ValidationError(
                {"description": "Provide an existing complaint id or a complaint description."}
            )
        return attrs
