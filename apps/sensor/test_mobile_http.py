import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from django.core.cache import cache
from django.test import LiveServerTestCase

from apps.reports.models import ReportSubType, ReportType


class MobileHTTPIntegrationTests(LiveServerTestCase):
    def test_mobile_journey_over_real_http(self):
        cache.clear()
        report_type = ReportType.objects.create(name='Surface')
        category = ReportSubType.objects.create(report_type=report_type, name='Pothole')

        def request(path, method='GET', payload=None, token=None):
            headers = {'Accept': 'application/json', 'Content-Type': 'application/json'}
            if token:
                headers['Authorization'] = f'Token {token}'
            body = json.dumps(payload).encode() if payload is not None else None
            with urlopen(Request(self.live_server_url + path, data=body, headers=headers, method=method), timeout=10) as response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else None

        self.assertEqual(request('/api/health/')[1]['api_version'], '1')
        status, auth = request('/api/mobile/auth/register/', 'POST', {
            'first_name': 'Alex', 'last_name': 'Driver', 'email': 'http@example.test',
            'password1': 'Journey-Example-97', 'password2': 'Journey-Example-97',
        })
        self.assertEqual(status, 201)
        token = auth['access']
        self.assertEqual(request('/api/mobile/profile/', 'PATCH', {'bio': 'HTTP integration'}, token)[1]['bio'], 'HTTP integration')
        self.assertEqual(request('/api/resources/categories/', token=token)[1][0]['report_sub_types'][0]['id'], category.pk)
        status, report = request('/api/reports/', 'POST', {
            'report_type': report_type.pk, 'report_sub_type': category.pk,
            'report_description': 'Pothole at crossing', 'reported_at': '2026-12-21T12:00:00Z',
            'latitude': -1.27, 'longitude': 36.8,
        }, token)
        self.assertEqual(status, 201)
        nearby = request('/api/reports/?latitude=-1.27&longitude=36.8&distance=5', token=token)[1]
        self.assertEqual(nearby[0]['id'], report['id'])
        payload = {
            'client_id': 'http-trip-1', 'start_time': '2026-12-21T12:00:00Z',
            'start_point_lat': -1.27, 'start_point_long': 36.8,
            'destination_lat': -1.28, 'destination_long': 36.81,
        }
        status, trip = request('/api/trips/', 'POST', payload, token)
        self.assertEqual(status, 201)
        status, retried = request('/api/trips/', 'POST', payload, token)
        self.assertEqual(status, 200)
        self.assertEqual(trip['id'], retried['id'])
        completed = request(f"/api/trips/{trip['id']}/", 'PATCH', {'end_time': '2026-12-21T13:00:00Z'}, token)[1]
        self.assertIsNotNone(completed['end_time'])
        self.assertEqual(request('/api/mobile/dashboard/', token=token)[1]['trip_count'], 1)
        self.assertEqual(request('/api/mobile/auth/logout/', 'POST', {}, token)[0], 204)
        with self.assertRaises(HTTPError) as error:
            request('/api/mobile/profile/', token=token)
        self.assertEqual(error.exception.code, 401)
