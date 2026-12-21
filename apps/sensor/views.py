import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from django.http import FileResponse

from apps.reports.models import Report, ReportType
from apps.sensor.forms import ReportForm, TripForm
from apps.sensor.models import Trip
from apps.sensor.serializers import TripSerializer
from apps.reports.serializers import ReportSerializer
from apps.accounts.serializers import UserSerializer


def index(request):
    context = {}
    if request.user.is_authenticated:
        reports = Report.objects.filter(user=request.user)
        trips = Trip.objects.filter(user=request.user)
        context = {
            'report_count': reports.count(),
            'active_count': reports.filter(is_active=True).count(),
            'trip_count': trips.count(),
            'recent_reports': reports.select_related('report_type').order_by('-reported_at', '-pk')[:5],
            'recent_trips': trips.order_by('-start_time', '-pk')[:4],
        }
    return render(request, 'index.html', context)


@login_required
def map(request):
    reports = Report.objects.filter(is_active=True).select_related('report_type', 'report_sub_type')
    query = request.GET.get('q', '').strip()
    selected_type = request.GET.get('type', '')
    if query:
        reports = reports.filter(
            Q(report_description__icontains=query) | Q(report_type__name__icontains=query)
        )
    if selected_type:
        if selected_type.isdecimal() and len(selected_type) < 10:
            reports = reports.filter(report_type_id=int(selected_type))
        else:
            reports = reports.none()
            messages.error(request, "Choose a valid report type.")
    count = reports.count()
    reports = list(reports.order_by('-reported_at', '-pk')[:500])
    points = [{
        'id': report.pk, 'latitude': report.latitude, 'longitude': report.longitude,
        'description': report.report_description or report.report_sub_type.name,
        'type': report.report_type.name, 'date': report.reported_at.isoformat(),
        'url': reverse('report-edit', args=[report.pk]) if report.user_id == request.user.pk else '',
    } for report in reports]
    response = render(request, 'map.html', {
        'points': points, 'reports': reports, 'result_count': count,
        'report_types': ReportType.objects.order_by('name'),
        'query': query, 'selected_type': selected_type,
    })
    response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    return response


@login_required
def reports(request):
    queryset = Report.objects.filter(user=request.user).select_related('report_type', 'report_sub_type')
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '')
    if query:
        queryset = queryset.filter(
            Q(report_description__icontains=query) | Q(report_type__name__icontains=query)
        )
    if status in ('active', 'resolved'):
        queryset = queryset.filter(is_active=status == 'active')
    page = Paginator(queryset.order_by('-reported_at', '-pk'), 12).get_page(request.GET.get('page'))
    return render(request, 'reports.html', {'page_obj': page, 'query': query, 'status': status})


@login_required
def report_edit(request, pk=None):
    report = get_object_or_404(Report, pk=pk, user=request.user) if pk else None
    form = ReportForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=report,
    )
    if request.method == 'POST' and form.is_valid():
        report = form.save(commit=False)
        report.user = request.user
        report.save()
        messages.success(request, "Report updated." if pk else "Thank you. Your road report has been saved.")
        return redirect('reports')
    return render(request, 'record_form.html', {
        'form': form, 'title': 'Edit road report' if pk else 'Report a road issue',
        'subtitle': 'Help others travel with better information.',
        'cancel_url': reverse('reports'), 'is_report': True,
    })


@login_required
def trips(request):
    queryset = Trip.objects.filter(user=request.user).order_by('-start_time', '-pk')
    page = Paginator(queryset, 12).get_page(request.GET.get('page'))
    return render(request, 'trips.html', {'page_obj': page})


@login_required
def trip_edit(request, pk=None):
    trip = get_object_or_404(Trip, pk=pk, user=request.user) if pk else None
    form = TripForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=trip,
    )
    if request.method == 'POST' and form.is_valid():
        trip = form.save(commit=False)
        trip.user = request.user
        trip.save()
        messages.success(request, "Trip saved.")
        return redirect('trips')
    return render(request, 'record_form.html', {
        'form': form, 'title': 'Edit trip' if pk else 'Record a trip',
        'subtitle': 'Keep your journey details and optional sensor data in one place.',
        'cancel_url': reverse('trips'),
    })


def display_data(request):
    file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'path/to/data.txt')
    try:
        with open(file_path, 'r') as file:
            data = file.read()
    except FileNotFoundError:
        data = 'File not found.'
    return render(request, 'display_data.html', {'data': data})


class TripViewSet(viewsets.ModelViewSet):
    serializer_class = TripSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Trip.objects.filter(user=self.request.user).order_by('-start_time', '-pk')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['get'], url_path='data')
    def data(self, request, pk=None):
        trip = self.get_object()
        if not trip.trip_data:
            raise NotFound("This trip has no sensor data file.")
        try:
            file = trip.trip_data.open('rb')
        except FileNotFoundError as error:
            raise NotFound("The stored sensor data file is unavailable.") from error
        return FileResponse(file, as_attachment=True, filename=os.path.basename(trip.trip_data.name))

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        client_id = serializer.validated_data.get('client_id')
        if client_id is None:
            return super().create(request, *args, **kwargs)
        defaults = {key: value for key, value in serializer.validated_data.items() if key != 'client_id'}
        trip, created = Trip.objects.get_or_create(
            user=request.user, client_id=client_id, defaults=defaults,
        )
        return Response(
            self.get_serializer(trip).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class MobileDashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        reports = Report.objects.filter(user=request.user)
        trips = Trip.objects.filter(user=request.user)
        return Response({
            'user': UserSerializer(request.user, context={'request': request}).data,
            'report_count': reports.count(),
            'active_report_count': reports.filter(is_active=True).count(),
            'trip_count': trips.count(),
            'recent_reports': ReportSerializer(
                reports.order_by('-reported_at', '-pk')[:5], many=True, context={'request': request},
            ).data,
            'recent_trips': TripSerializer(
                trips.order_by('-start_time', '-pk')[:4], many=True, context={'request': request},
            ).data,
        })
