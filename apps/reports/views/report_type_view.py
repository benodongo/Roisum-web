from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, IsAdminUser

from apps.reports.models import ReportType
from apps.reports.serializers import CatalogIdSerializer, ReportTypesSerializer


class ReportTypesView(APIView):
    def get_permissions(self):
        return [IsAuthenticated()] if self.request.method in ('GET', 'HEAD', 'OPTIONS') else [IsAdminUser()]

    def get(self, request, *args, **kwargs):
        return Response(ReportTypesSerializer(ReportType.objects.order_by('name'), many=True).data)

    def post(self, request, *args, **kwargs):
        serializer = ReportTypesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def delete(self, request, *args, **kwargs):
        serializer = CatalogIdSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report_type = get_object_or_404(ReportType, pk=serializer.validated_data['id'])
        report_type.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
