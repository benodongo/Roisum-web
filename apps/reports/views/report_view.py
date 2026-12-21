from django.shortcuts import get_object_or_404
from django.db.models import Q
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from apps.reports.models import Report
from apps.reports.serializers import ReportQuerySerializer, ReportSerializer
from apps.reports.route_geometry import EARTH_RADIUS_KM, angular_distance


class ReportListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        query = ReportQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        filters = query.validated_data
        reports = Report.objects.select_related('report_type', 'report_sub_type').order_by('-reported_at', '-pk')
        if 'latitude' not in filters:
            reports = reports.filter(user=request.user)
            if not filters['include_resolved']:
                reports = reports.filter(is_active=True)
        else:
            reports = reports.filter(is_active=True)
        if filters.get('q'):
            reports = reports.filter(
                Q(report_description__icontains=filters['q']) | Q(report_type__name__icontains=filters['q'])
            )
        if 'latitude' in filters:
            location = (filters['latitude'], filters['longitude'])
            reports = [
                report for report in reports
                if angular_distance(location, (report.latitude, report.longitude)) * EARTH_RADIUS_KM
                <= filters['distance']
            ]
        serializer = ReportSerializer(reports, many=True, context={'request': request})
        return Response(serializer.data)

    def post(self, request):
        serializer = ReportSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save(user=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ReportDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, pk):
        return get_object_or_404(Report, pk=pk, user=request.user)

    def get(self, request, pk):
        report = self.get_object(request, pk)
        return Response(ReportSerializer(report, context={'request': request}).data)

    def patch(self, request, pk):
        report = self.get_object(request, pk)
        serializer = ReportSerializer(
            report, data=request.data, partial=True, context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
