from django.contrib import admin

from apps.sensor.models import Trip

# Register your models here.
admin.register(Trip)


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    pass