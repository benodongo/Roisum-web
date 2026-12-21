import math

from django.core.exceptions import ValidationError


def validate_latitude(value):
    if not math.isfinite(value) or not -90 <= value <= 90:
        raise ValidationError("Latitude must be a finite number between -90 and 90.")


def validate_longitude(value):
    if not math.isfinite(value) or not -180 <= value <= 180:
        raise ValidationError("Longitude must be a finite number between -180 and 180.")
