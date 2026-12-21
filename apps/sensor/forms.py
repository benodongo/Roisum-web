from django import forms
from django.utils import timezone

from apps.reports.models import Report, ReportSubType
from apps.sensor.models import Trip


class SubtypeSelect(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        if value:
            option['attrs']['data-report-type'] = value.instance.report_type_id
        return option


class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = (
            'report_type', 'report_sub_type', 'report_description', 'reported_at',
            'latitude', 'longitude', 'image', 'is_active',
        )
        labels = {
            'report_sub_type': 'Category', 'report_description': 'Description',
            'is_active': 'This issue is still active',
        }
        widgets = {
            'reported_at': forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'}),
            'report_sub_type': SubtypeSelect(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['report_sub_type'].queryset = ReportSubType.objects.select_related('report_type')
        if not self.instance.pk:
            self.initial.setdefault('reported_at', timezone.now())
        self.fields['image'].required = False
        self.fields['latitude'].widget.attrs.update({'min': -90, 'max': 90})
        self.fields['longitude'].widget.attrs.update({'min': -180, 'max': 180})

    def clean(self):
        cleaned = super().clean()
        report_type = cleaned.get('report_type')
        subtype = cleaned.get('report_sub_type')
        if report_type and subtype and subtype.report_type_id != report_type.pk:
            self.add_error('report_sub_type', 'Select a category belonging to the chosen report type.')
        return cleaned


class TripForm(forms.ModelForm):
    class Meta:
        model = Trip
        fields = (
            'start_time', 'end_time', 'start_point_lat', 'start_point_long',
            'destination_lat', 'destination_long', 'trip_data',
        )
        labels = {
            'start_point_lat': 'Start latitude', 'start_point_long': 'Start longitude',
            'destination_lat': 'Destination latitude', 'destination_long': 'Destination longitude',
            'trip_data': 'Sensor data file (optional)',
        }
        widgets = {
            name: forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'})
            for name in ('start_time', 'end_time')
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['trip_data'].required = False
        if not self.instance.pk:
            self.initial.setdefault('start_time', timezone.now())

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get('start_time'), cleaned.get('end_time')
        if start and end and end < start:
            self.add_error('end_time', 'End time cannot be before start time.')
        return cleaned
