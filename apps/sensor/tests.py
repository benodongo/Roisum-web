from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.authtoken.models import Token
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
import tempfile
from pathlib import Path

from apps.reports.models import Report, ReportSubType, ReportType
from apps.sensor.models import Trip


class WorkspaceTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(email='driver@example.test', password='Example-97')
        self.other = get_user_model().objects.create_user(email='other@example.test', password='Example-97')
        self.report_type = ReportType.objects.create(name='Road surface')
        self.subtype = ReportSubType.objects.create(report_type=self.report_type, name='Pothole')
        self.report = Report.objects.create(
            user=self.user, report_type=self.report_type, report_sub_type=self.subtype,
            report_description='Broken surface', reported_at=timezone.now(), latitude=-1.27, longitude=36.8,
        )
        self.trip = Trip.objects.create(
            user=self.user, start_time=timezone.now(), start_point_lat=-1.27, start_point_long=36.8,
            destination_lat=-1.3, destination_long=36.9,
        )
        self.client.force_login(self.user)

    def test_workspace_pages_render_and_summary_uses_real_data(self):
        for name in ('index', 'map', 'reports', 'trips', 'profile', 'report-create', 'trip-create'):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        response = self.client.get(reverse('index'))
        self.assertEqual(response.context['report_count'], 1)
        self.assertEqual(response.context['active_count'], 1)
        self.assertEqual(response.context['trip_count'], 1)
        self.assertContains(response, 'Broken surface')
        self.assertNotContains(response, 'https://unpkg.com')
        self.assertNotContains(response, 'fonts.googleapis.com')

    def test_guest_landing_and_private_page_redirects(self):
        self.client.logout()
        self.assertContains(self.client.get(reverse('index')), 'Create an account')
        for name in ('map', 'reports', 'trips', 'profile', 'report-create', 'trip-create'):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse('login')))

    def test_report_form_saves_updates_and_resolves(self):
        data = {
            'report_type': self.report_type.pk, 'report_sub_type': self.subtype.pk,
            'report_description': 'Uneven road', 'reported_at': '2026-12-21T11:30',
            'latitude': -1.28, 'longitude': 36.82, 'is_active': 'on',
        }
        response = self.client.post(reverse('report-create'), data)
        self.assertRedirects(response, reverse('reports'))
        report = Report.objects.get(report_description='Uneven road')
        self.assertEqual(report.user, self.user)
        data.pop('is_active')
        response = self.client.post(reverse('report-edit', args=[report.pk]), data)
        self.assertRedirects(response, reverse('reports'))
        report.refresh_from_db()
        self.assertFalse(report.is_active)
        response = self.client.get(reverse('reports'), {'q': 'Uneven', 'status': 'resolved'})
        self.assertEqual(list(response.context['page_obj']), [report])

    def test_report_form_rejects_mismatched_category_and_invalid_coordinate(self):
        different_type = ReportType.objects.create(name='Traffic')
        response = self.client.post(reverse('report-create'), {
            'report_type': different_type.pk, 'report_sub_type': self.subtype.pk,
            'reported_at': '2026-12-21T11:30', 'latitude': 91, 'longitude': 36.8,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('latitude', response.context['form'].errors)
        self.assertIn('report_sub_type', response.context['form'].errors)
        self.assertEqual(Report.objects.count(), 1)

    def test_edit_pages_do_not_expose_other_users_records(self):
        self.client.force_login(self.other)
        for name, record in (('report-edit', self.report), ('trip-edit', self.trip)):
            with self.subTest(page=name):
                url = reverse(name, args=[record.pk])
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, {}).status_code, 404)
        self.assertNotContains(self.client.get(reverse('reports')), 'Broken surface')
        self.assertEqual(self.client.get(reverse('trips')).context['page_obj'].paginator.count, 0)

    def test_explorer_filters_real_community_reports_and_escapes_payload(self):
        self.report.report_description = '</script><img src=x onerror=alert(1)>'
        self.report.save()
        self.client.force_login(self.other)
        response = self.client.get(reverse('map'), {'q': 'script', 'type': self.report_type.pk})
        self.assertEqual(len(response.context['points']), 1)
        self.assertEqual(response.context['points'][0]['url'], '')
        self.assertNotContains(response, '</script><img')
        self.report.is_active = False
        self.report.save()
        self.assertEqual(self.client.get(reverse('map')).context['points'], [])

    def test_explorer_empty_and_invalid_filter(self):
        response = self.client.get(reverse('map'), {'type': 'not-an-id'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['points'], [])
        self.assertContains(response, 'Choose a valid report type.')
        self.assertContains(response, 'No matching reports')

    def test_street_map_uses_local_assets_and_keeps_report_coordinates(self):
        response = self.client.get(reverse('map'))
        self.assertContains(response, 'vendor/leaflet/leaflet.js')
        self.assertContains(response, 'aria-label="OpenStreetMap road reports street map"')
        self.assertEqual(response.headers['Referrer-Policy'], 'strict-origin-when-cross-origin')
        self.assertContains(response, 'OpenStreetMap contributors')
        self.assertContains(response, 'All report coordinates')
        self.report.latitude = 90
        self.report.save()
        response = self.client.get(reverse('map'))
        self.assertEqual(response.context['points'][0]['latitude'], 90)

    def test_report_pagination_preserves_filters(self):
        Report.objects.bulk_create([
            Report(
                user=self.user, report_type=self.report_type, report_sub_type=self.subtype,
                report_description='Surface issue', reported_at=timezone.now(), latitude=0, longitude=0,
            ) for _ in range(13)
        ])
        response = self.client.get(reverse('reports'), {'q': 'Surface', 'status': 'active', 'page': 2})
        self.assertEqual(response.context['page_obj'].number, 2)
        self.assertContains(response, 'q=Surface&amp;status=active&amp;page=1')

    def test_trip_form_saves_and_rejects_reversed_times(self):
        data = {
            'start_time': '2026-12-21T12:00', 'end_time': '2026-12-21T11:00',
            'start_point_lat': -1.27, 'start_point_long': 36.8,
            'destination_lat': -1.3, 'destination_long': 36.9,
        }
        response = self.client.post(reverse('trip-create'), data)
        self.assertIn('end_time', response.context['form'].errors)
        data['end_time'] = '2026-12-21T13:00'
        response = self.client.post(reverse('trip-create'), data)
        self.assertRedirects(response, reverse('trips'))
        self.assertEqual(Trip.objects.filter(user=self.user).count(), 2)

    def test_trip_api_validates_partial_update_and_ownership(self):
        client = APIClient()
        client.force_authenticate(self.user)
        response = client.patch(reverse('trip-detail', args=[self.trip.pk]), {
            'end_time': (self.trip.start_time - timedelta(hours=1)).isoformat(),
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('end_time', response.json())
        response = client.patch(reverse('trip-detail', args=[self.trip.pk]), {
            'destination_long': 181,
        }, format='json')
        self.assertEqual(response.status_code, 400)
        client.force_authenticate(self.other)
        self.assertEqual(client.get(reverse('trip-detail', args=[self.trip.pk])).status_code, 404)

    def test_mobile_dashboard_is_authenticated_and_user_scoped(self):
        client = APIClient()
        self.assertEqual(client.get(reverse('mobile-dashboard')).status_code, 401)
        client.credentials(HTTP_AUTHORIZATION=f'Token {Token.objects.create(user=self.user).key}')
        data = client.get(reverse('mobile-dashboard')).json()
        self.assertEqual(data['report_count'], 1)
        self.assertEqual(data['active_report_count'], 1)
        self.assertEqual(data['trip_count'], 1)
        self.assertEqual(data['recent_reports'][0]['reported_at'], self.report.reported_at.isoformat().replace('+00:00', 'Z'))
        client.credentials(HTTP_AUTHORIZATION=f'Token {Token.objects.create(user=self.other).key}')
        data = client.get(reverse('mobile-dashboard')).json()
        self.assertEqual(data['report_count'], 0)
        self.assertEqual(data['recent_trips'], [])

    def test_trip_multipart_retry_is_idempotent_and_file_is_owner_protected(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Token {Token.objects.create(user=self.user).key}')
        data = {
            'client_id': 'local-1234567', 'start_time': '2026-12-21T11:00:00Z',
            'end_time': '2026-12-21T12:00:00Z', 'start_point_lat': -1,
            'start_point_long': 36, 'destination_lat': -2, 'destination_long': 37,
        }
        with tempfile.TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            response = client.post(reverse('trip-list'), {
                **data, 'trip_data': SimpleUploadedFile('sensors.csv', b'Timestamp,ax\n2026-12-21,0.5\n'),
            }, format='multipart')
            self.assertEqual(response.status_code, 201)
            trip_id = response.json()['id']
            self.assertTrue(response.json()['trip_data'].endswith(reverse('trip-data', args=[trip_id])))
            response = client.post(reverse('trip-list'), {
                **data, 'trip_data': SimpleUploadedFile('sensors.csv', b'Timestamp,ax\n2026-12-21,0.5\n'),
            }, format='multipart')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['id'], trip_id)
            self.assertEqual(Trip.objects.filter(client_id=data['client_id']).count(), 1)
            self.assertEqual(len(list(Path(directory).rglob('*.csv'))), 1)
            response = client.get(reverse('trip-data', args=[trip_id]))
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'Timestamp,ax', b''.join(response.streaming_content))
            response.close()
            client.credentials(HTTP_AUTHORIZATION=f'Token {Token.objects.create(user=self.other).key}')
            self.assertEqual(client.get(reverse('trip-data', args=[trip_id])).status_code, 404)

    def test_trip_client_id_is_scoped_to_user_and_immutable(self):
        client = APIClient()
        payload = {
            'client_id': 'manual-123', 'start_time': '2026-12-21T11:00:00Z',
            'start_point_lat': 0, 'start_point_long': 0, 'destination_lat': 1, 'destination_long': 1,
        }
        ids = []
        for user in (self.user, self.other):
            client.force_authenticate(user)
            response = client.post(reverse('trip-list'), payload, format='json')
            self.assertEqual(response.status_code, 201)
            self.assertIsNone(response.json()['trip_data'])
            ids.append(response.json()['id'])
        self.assertNotEqual(ids[0], ids[1])
        response = client.patch(reverse('trip-detail', args=[ids[1]]), {'client_id': 'changed'}, format='json')
        self.assertEqual(response.status_code, 400)
