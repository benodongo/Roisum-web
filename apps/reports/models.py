from django.contrib.auth import get_user_model
from django.db import models
from apps.validators import validate_latitude, validate_longitude

User = get_user_model()


class ReportType(models.Model):
    name = models.CharField(max_length=50)
    image = models.ImageField(upload_to='report_types/', null=True)

    def __str__(self):
        return self.name


class ReportSubType(models.Model):
    report_type = models.ForeignKey(ReportType, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    image = models.ImageField(upload_to='report_sub_types/', null=True)

    def __str__(self):
        return f"{self.name} ({self.report_type.name})"


class Report(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    report_type = models.ForeignKey(ReportType, on_delete=models.CASCADE)
    report_sub_type = models.ForeignKey(
        ReportSubType, on_delete=models.CASCADE)
    report_description = models.CharField(max_length=50, null=True)
    reported_at = models.DateTimeField()
    latitude = models.FloatField(validators=[validate_latitude])
    longitude = models.FloatField(validators=[validate_longitude])
    image = models.ImageField(upload_to='reports/', null=True)
    report_data = models.CharField(max_length=20, null=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.report_description} - {self.reported_at}"
