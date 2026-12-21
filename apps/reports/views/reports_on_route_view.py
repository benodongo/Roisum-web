from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import ValidationError

from apps.reports.models import Report
from apps.reports.route_geometry import decode_route, distance_to_segment
from apps.reports.serializers import ReportSerializer
from apps.validators import validate_latitude, validate_longitude
from django.core.exceptions import ValidationError as DjangoValidationError


class ReportsOnRoadView(APIView):
    permission_classes = [IsAuthenticated]
    PROXIMITY_KM = 0.05

    def get(self, request):
        encoded_polyline = request.query_params.get("polyline")
        if not encoded_polyline:
            raise ValidationError({"polyline": "An OSRM precision-6 polyline is required."})
        try:
            coordinates = decode_route(encoded_polyline)
            segments = list(zip(coordinates, coordinates[1:]))
            for start, end in segments:
                distance_to_segment(start, start, end)
        except ValueError as error:
            raise ValidationError({"polyline": str(error)}) from error

        matches = []
        reports = Report.objects.filter(is_active=True).order_by('-reported_at', '-pk')
        for report in reports.iterator():
            try:
                validate_latitude(report.latitude)
                validate_longitude(report.longitude)
            except DjangoValidationError as error:
                raise ValidationError({
                    "detail": f"Report {report.pk} has invalid coordinates and must be corrected."
                }) from error
            point = (report.latitude, report.longitude)
            if any(distance_to_segment(point, start, end) <= self.PROXIMITY_KM for start, end in segments):
                matches.append(report)
        return Response(ReportSerializer(matches, many=True, context={'request': request}).data)
