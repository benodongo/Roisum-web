from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, IsAdminUser

from apps.reports.models import ReportType, ReportSubType
from apps.reports.serializers import CatalogIdSerializer, ReportSubTypeSerializer, ReportTypeWithSubTypesSerializer


class CategoriesByReportTypeView(APIView):
    def get_permissions(self):
        return [IsAuthenticated()] if self.request.method in ('GET', 'HEAD', 'OPTIONS') else [IsAdminUser()]

    def get(self, request, *args, **kwargs):
        report_types = ReportType.objects.prefetch_related('reportsubtype_set').order_by('name')
        serializer = ReportTypeWithSubTypesSerializer(report_types, many=True)
        return Response(serializer.data)

    def post(self, request, *args, **kwargs):
        serializer = ReportSubTypeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def delete(self, request, *args, **kwargs):
        serializer = CatalogIdSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = get_object_or_404(ReportSubType, pk=serializer.validated_data['id'])
        category.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
