from django.contrib.auth import get_user_model
from django.db import models
from apps.validators import validate_latitude, validate_longitude

User = get_user_model()


class Trip(models.Model):
    client_id = models.CharField(max_length=100, null=True, blank=True)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField(default=None, null=True, blank=True)
    start_point_lat = models.FloatField(validators=[validate_latitude])
    start_point_long = models.FloatField(validators=[validate_longitude])
    destination_lat = models.FloatField(validators=[validate_latitude])
    destination_long = models.FloatField(validators=[validate_longitude])
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    trip_data = models.FileField(upload_to='trips', null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'client_id'], name='unique_user_trip_client_id'),
        ]
