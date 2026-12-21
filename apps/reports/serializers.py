import math

from apps.reports.models import Report, ReportType, ReportSubType
from rest_framework import serializers
from apps.validators import validate_latitude, validate_longitude


class CatalogIdSerializer(serializers.Serializer):
    id = serializers.IntegerField(min_value=1, max_value=9223372036854775807)


class ReportQuerySerializer(serializers.Serializer):
    latitude = serializers.FloatField(required=False, validators=[validate_latitude])
    longitude = serializers.FloatField(required=False, validators=[validate_longitude])
    distance = serializers.FloatField(required=False, min_value=0.01, max_value=100)
    include_resolved = serializers.BooleanField(required=False, default=False)
    q = serializers.CharField(required=False, allow_blank=True, max_length=100)

    def validate(self, attrs):
        nearby_fields = {'latitude', 'longitude', 'distance'}
        provided = nearby_fields.intersection(attrs)
        if provided and provided != nearby_fields:
            raise serializers.ValidationError('Latitude, longitude, and distance (km) must be provided together.')
        if 'distance' in attrs:
            if not math.isfinite(attrs['distance']):
                raise serializers.ValidationError({'distance': 'Enter a finite distance in kilometres.'})
        return attrs


class ReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Report
        fields = ['id', 'user', 'report_type', 'report_sub_type', 'report_description', 'reported_at', 'latitude',
                  'longitude', 'report_data',
                  'image', 'is_active']
        read_only_fields = ['user', 'id']

    def validate(self, attrs):
        report_type = attrs.get('report_type', getattr(self.instance, 'report_type', None))
        subtype = attrs.get('report_sub_type', getattr(self.instance, 'report_sub_type', None))
        if subtype and report_type and subtype.report_type_id != report_type.pk:
            raise serializers.ValidationError({
                'report_sub_type': 'Select a category belonging to the chosen report type.'
            })
        return attrs


class ReportTypesSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportType
        fields = ['id', 'name', 'image']


class ReportSubTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportSubType
        fields = ['id', 'name', 'report_type','image']

class ReportTypeWithSubTypesSerializer(serializers.ModelSerializer):
    report_sub_types = serializers.SerializerMethodField()

    class Meta:
        model = ReportType
        fields = ['id', 'name', 'image', 'report_sub_types']

    def get_report_sub_types(self, obj):
        subtypes = obj.reportsubtype_set.all()
        return ReportSubTypeSerializer(subtypes, many=True).data