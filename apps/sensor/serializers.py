from rest_framework import serializers
from django.urls import reverse

from apps.sensor.models import Trip


class TripSerializer(serializers.ModelSerializer):
    class Meta:
        model = Trip
        fields = '__all__'
        read_only_fields = ['user']
        validators = []
        extra_kwargs = {'client_id': {'allow_blank': False}}

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get('request')
        if instance.trip_data and request:
            data['trip_data'] = request.build_absolute_uri(reverse('trip-data', args=[instance.pk]))
        return data

    def validate(self, attrs):
        if self.instance and 'client_id' in attrs and attrs['client_id'] != self.instance.client_id:
            raise serializers.ValidationError({'client_id': 'The client ID cannot be changed after creation.'})
        start = attrs.get('start_time', getattr(self.instance, 'start_time', None))
        end = attrs.get('end_time', getattr(self.instance, 'end_time', None))
        if start and end and end < start:
            raise serializers.ValidationError({'end_time': 'End time cannot be before start time.'})
        return attrs