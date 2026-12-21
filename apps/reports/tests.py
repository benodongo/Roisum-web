from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.reports.models import Report, ReportSubType, ReportType
from apps.reports.route_geometry import decode_route, distance_to_segment


def encode_route(points):
    encoded = []
    previous = [0, 0]
    for point in points:
        for index, value in enumerate(point):
            number = round(value * 1000000)
            delta = number - previous[index]
            previous[index] = number
            delta = ~(delta << 1) if delta < 0 else delta << 1
            while delta >= 32:
                encoded.append(chr((32 | (delta & 31)) + 63))
                delta >>= 5
            encoded.append(chr(delta + 63))
    return ''.join(encoded)


class RouteGeometryTests(SimpleTestCase):
    def test_osrm_precision_six_and_latitude_longitude_order(self):
        points = [(-1.272632, 36.805515), (-1.273, 36.806)]
        self.assertEqual(decode_route(encode_route(points)), points)
        self.assertEqual(decode_route('???_pR'), [(0, 0), (0, 0.01)])

    def test_invalid_and_incomplete_routes_are_rejected(self):
        for encoded in ('', '?', '??', '~~~~~~~', '\x00???', encode_route([(91, 0), (91, 1)])):
            with self.subTest(encoded=encoded), self.assertRaises(ValueError):
                decode_route(encoded)

    def test_fifty_meter_threshold_and_finite_segment_endpoints(self):
        start, end = (0, 0), (0, 0.01)
        self.assertLess(distance_to_segment((0.00044, 0.005), start, end), 0.05)
        self.assertGreater(distance_to_segment((0.00046, 0.005), start, end), 0.05)
        self.assertGreater(distance_to_segment((0, -0.001), start, end), 0.05)
        self.assertGreater(distance_to_segment((0, 0.011), start, end), 0.05)

    def test_duplicate_points_dateline_and_antipodal_endpoints(self):
        self.assertEqual(distance_to_segment((0, 0), (0, 0), (0, 0)), 0)
        self.assertLess(distance_to_segment((0.0001, 180), (0, 179.99), (0, -179.99)), 0.05)
        with self.assertRaises(ValueError):
            distance_to_segment((1, 1), (0, 0), (0, 180))


class ReportAPITests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(email='driver@example.test', password='Example-97')
        self.other = get_user_model().objects.create_user(email='other@example.test', password='Example-97')
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.report_type = ReportType.objects.create(name='Road surface')
        self.subtype = ReportSubType.objects.create(report_type=self.report_type, name='Pothole')
        self.report = Report.objects.create(
            user=self.user, report_type=self.report_type, report_sub_type=self.subtype,
            reported_at=timezone.now(), latitude=0.00044, longitude=0.005,
        )

    def test_report_detail_and_patch_are_owner_scoped(self):
        self.client.force_authenticate(self.other)
        url = reverse('report-detail', args=[self.report.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {'is_active': False}, format='json').status_code, 404)
        self.report.refresh_from_db()
        self.assertTrue(self.report.is_active)
        self.assertEqual(self.client.get(reverse('report-detail', args=[999])).status_code, 404)

    def test_report_create_assigns_request_user_and_rejects_mismatch(self):
        other_type = ReportType.objects.create(name='Traffic')
        data = {
            'user': self.other.pk, 'report_type': self.report_type.pk,
            'report_sub_type': self.subtype.pk, 'reported_at': timezone.now().isoformat(),
            'latitude': -1.27, 'longitude': 36.8,
        }
        response = self.client.post(reverse('report-list-create'), data, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['user'], self.user.pk)
        response = self.client.patch(reverse('report-detail', args=[self.report.pk]), {
            'report_type': other_type.pk,
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('report_sub_type', response.json())

    def test_invalid_coordinates_are_rejected(self):
        url = reverse('report-detail', args=[self.report.pk])
        for field, value in (('latitude', 91), ('longitude', -181), ('latitude', 'nan'), ('longitude', 'inf')):
            with self.subTest(field=field, value=value):
                response = self.client.patch(url, {field: value}, format='json')
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json())

    def test_route_api_returns_only_active_reports_within_fifty_meters(self):
        outside = Report.objects.create(
            user=self.other, report_type=self.report_type, report_sub_type=self.subtype,
            reported_at=timezone.now(), latitude=0.00046, longitude=0.005,
        )
        resolved = Report.objects.create(
            user=self.user, report_type=self.report_type, report_sub_type=self.subtype,
            reported_at=timezone.now(), latitude=0, longitude=0.005, is_active=False,
        )
        response = self.client.get(reverse('reports-on-road'), {
            'polyline': encode_route([(0, 0), (0, 0.01)]),
        })
        self.assertEqual(response.status_code, 200)
        ids = [record['id'] for record in response.json()]
        self.assertEqual(ids, [self.report.pk])
        self.assertNotIn(outside.pk, ids)
        self.assertNotIn(resolved.pk, ids)

    def test_route_api_rejects_bad_input_without_server_error(self):
        for value in (None, '', '?', '??', '~~~~~~~', encode_route([(0, 0), (0, 180)])):
            with self.subTest(value=value):
                response = self.client.get(reverse('reports-on-road'), {'polyline': value} if value is not None else {})
                self.assertEqual(response.status_code, 400)

    def test_empty_catalog_and_staff_only_modification(self):
        self.subtype.delete()
        self.report_type.delete()
        response = self.client.get(reverse('categories-for-report-types'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])
        self.assertEqual(self.client.post(reverse('report-types'), {'name': 'Surface'}).status_code, 403)
        self.assertEqual(self.client.post(reverse('categories-for-report-types'), {}).status_code, 403)
        self.user.is_staff = True
        self.user.save()
        response = self.client.post(reverse('report-types'), {'name': 'Surface'}, format='json')
        self.assertEqual(response.status_code, 201)
        report_type_id = response.json()['id']
        self.assertEqual(self.client.delete(reverse('report-types'), {'id': 'bad'}, format='json').status_code, 400)
        self.assertEqual(self.client.delete(reverse('report-types'), {
            'id': '999999999999999999999999999999',
        }, format='json').status_code, 400)
        self.assertEqual(self.client.delete(reverse('report-types'), {'id': 999}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(reverse('report-types'), {'id': report_type_id}, format='json').status_code, 204)

    def test_nearby_reports_include_community_but_not_resolved_or_distant(self):
        community = Report.objects.create(
            user=self.other, report_type=self.report_type, report_sub_type=self.subtype,
            reported_at=timezone.now(), latitude=0.005, longitude=0.005,
        )
        distant = Report.objects.create(
            user=self.other, report_type=self.report_type, report_sub_type=self.subtype,
            reported_at=timezone.now(), latitude=5, longitude=5,
        )
        response = self.client.get(reverse('report-list-create'), {
            'latitude': 0, 'longitude': 0, 'distance': 1,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual({item['id'] for item in response.json()}, {community.pk, self.report.pk})
        self.assertNotIn(distant.pk, [item['id'] for item in response.json()])
        community.is_active = False
        community.save()
        self.assertNotIn(community.pk, [item['id'] for item in self.client.get(
            reverse('report-list-create'), {'latitude': 0, 'longitude': 0, 'distance': 1, 'include_resolved': True},
        ).json()])

    def test_my_report_history_and_nearby_validation(self):
        self.report.is_active = False
        self.report.save()
        self.assertEqual(self.client.get(reverse('report-list-create')).json(), [])
        response = self.client.get(reverse('report-list-create'), {'include_resolved': True})
        self.assertEqual([item['id'] for item in response.json()], [self.report.pk])
        for parameters in (
            {'latitude': 0}, {'latitude': 91, 'longitude': 0, 'distance': 1},
            {'latitude': 0, 'longitude': 0, 'distance': 'nan'},
            {'latitude': 0, 'longitude': 0, 'distance': 101},
        ):
            with self.subTest(parameters=parameters):
                self.assertEqual(self.client.get(reverse('report-list-create'), parameters).status_code, 400)
