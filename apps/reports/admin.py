from apps.reports.models import Report, ReportSubType, ReportType

from django.contrib import admin


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    pass


@admin.register(ReportSubType)
class ReportSubTypeAdmin(admin.ModelAdmin):
    pass


@admin.register(ReportType)
class ReportTypeAdmin(admin.ModelAdmin):
    pass