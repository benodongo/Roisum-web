from copy import deepcopy
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.reports.models import Report, ReportSubType, ReportType
from apps.reports.navigation import RoutingUnavailable
from apps.reports.route_geometry import prepare_route, project_route


def provider_route(coordinates, distance=1112, duration=120):
    return {
        'distance': distance, 'duration': duration,
        'geometry': {'type': 'LineString', 'coordinates': coordinates},
        'legs': [{'steps': [
            {'distance': distance / 2, 'name': 'Example road', 'maneuver': {'type': 'depart'}},
            {'distance': distance / 2, 'name': 'Crossing', 'maneuver': {'type': 'turn', 'modifier': 'left'}},
            {'distance': 0, 'name': '', 'maneuver': {'type': 'arrive'}},
        ]}],
    }


class NavigationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user(email='navigation@example.test')
        self.other = get_user_model().objects.create_user(email='observer@example.test')
        kind = ReportType.objects.create(name='Surface')
        category = ReportSubType.objects.create(name='Pothole', report_type=kind)
        self.ahead = Report.objects.create(
            user=self.other, report_type=kind, report_sub_type=category,
            report_description='Ahead on route', reported_at=timezone.now(), latitude=0, longitude=.003,
        )
        self.behind = Report.objects.create(
            user=self.other, report_type=kind, report_sub_type=category,
            report_description='Behind driver', reported_at=timezone.now(), latitude=0, longitude=.0002,
        )
        Report.objects.create(
            user=self.other, report_type=kind, report_sub_type=category,
            report_description='Parallel road', reported_at=timezone.now(), latitude=.001, longitude=.006,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.primary = provider_route([[0, 0], [.005, 0], [.01, 0]])
        self.alternative = provider_route([[0, 0], [0, .01], [.01, .01], [.01, 0]], 3336, 300)

    def plan(self, routes=None):
        with patch('apps.reports.navigation.fetch_routes', return_value=routes or [self.primary, self.alternative]):
            response = self.client.post(reverse('navigation-routes'), {
                'start': {'latitude': 0, 'longitude': 0},
                'destination': {'latitude': 0, 'longitude': .01},
            }, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return response.json()

    def alerts(self, plan_id, **kwargs):
        return self.client.post(reverse('navigation-alerts'), {
            'plan_id': plan_id, 'route_id': 0,
            'position': {'latitude': 0, 'longitude': .001},
            'accuracy_m': 5, **kwargs,
        }, format='json')

    def test_alternatives_include_geometry_durations_and_community_report_counts(self):
        data = self.plan()
        self.assertEqual([route['report_count'] for route in data['routes']], [2, 1])
        self.assertLess(data['routes'][0]['duration_s'], data['routes'][1]['duration_s'])
        self.assertNotIn('_segments', data['routes'][0])
        self.assertEqual(data['routes'][0]['geometry']['coordinates'][-1], [.01, 0])
        self.assertIn('does not guarantee', data['notice'])

    def test_alerts_include_only_ahead_on_route_and_refresh_resolved_reports(self):
        plan = self.plan()
        data = self.alerts(plan['plan_id']).json()
        self.assertEqual(data['tracking_status'], 'on_route')
        self.assertEqual([hazard['id'] for hazard in data['hazards']], [self.ahead.pk])
        self.assertAlmostEqual(data['hazards'][0]['distance_ahead_m'], 222, delta=2)
        self.ahead.is_active = False
        self.ahead.save()
        self.assertEqual(self.alerts(plan['plan_id']).json()['hazards'], [])

    def test_accuracy_and_off_route_states_are_explicit_not_safe_route_claims(self):
        plan = self.plan()
        for overrides, expected in [
            ({'accuracy_m': 51}, 'low_accuracy'),
            ({'position': {'latitude': .002, 'longitude': .001}}, 'off_route'),
        ]:
            with self.subTest(state=expected):
                data = self.alerts(plan['plan_id'], **overrides).json()
                self.assertEqual(data['tracking_status'], expected)
                self.assertEqual(data['hazards'], [])
                self.assertTrue(data['message'])

    def test_plan_is_owner_scoped_and_expiration_requires_replanning(self):
        plan = self.plan()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.alerts(plan['plan_id']).status_code, 404)
        self.client.force_authenticate(self.user)
        cache.delete(f"navigation:{self.user.pk}:{plan['plan_id']}")
        self.assertEqual(self.alerts(plan['plan_id']).status_code, 404)

    def test_passed_hazards_do_not_reappear_and_arrival_requires_route_end(self):
        plan = self.plan()
        data = self.alerts(plan['plan_id'], position={'latitude': 0, 'longitude': .004}).json()
        self.assertEqual(data['hazards'], [])
        self.assertFalse(data['arrived'])
        arrival = self.alerts(plan['plan_id'], position={'latitude': 0, 'longitude': .01}).json()
        self.assertTrue(arrival['arrived'])
        self.assertEqual(arrival['tracking_status'], 'arrived')

    def test_invalid_input_and_provider_failure_do_not_create_successful_plans(self):
        self.assertEqual(self.client.post(reverse('navigation-routes'), {
            'start': {'latitude': 91, 'longitude': 0}, 'destination': {'latitude': 0, 'longitude': .01},
        }, format='json').status_code, 400)
        with patch('apps.reports.navigation.fetch_routes', side_effect=RoutingUnavailable()):
            response = self.client.post(reverse('navigation-routes'), {
                'start': {'latitude': 0, 'longitude': 0}, 'destination': {'latitude': 0, 'longitude': .01},
            }, format='json')
        self.assertEqual(response.status_code, 503)
        bad = deepcopy(self.primary)
        bad['geometry']['coordinates'] = [[0, 0]]
        with patch('apps.reports.navigation.fetch_routes', return_value=[bad]):
            response = self.client.post(reverse('navigation-routes'), {
                'start': {'latitude': 0, 'longitude': 0}, 'destination': {'latitude': 0, 'longitude': .01},
            }, format='json')
        self.assertEqual(response.status_code, 503)

    def test_anonymous_requests_are_rejected(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(reverse('navigation-routes'), {}, format='json').status_code, 401)

    def test_warning_window_expands_with_speed_but_never_beyond_one_kilometre(self):
        far = Report.objects.create(
            user=self.other, report_type=self.ahead.report_type, report_sub_type=self.ahead.report_sub_type,
            report_description='Fast approach', reported_at=timezone.now(), latitude=0, longitude=.007,
        )
        plan = self.plan()
        slow = self.alerts(plan['plan_id'], speed_mps=0).json()
        fast = self.alerts(plan['plan_id'], speed_mps=40).json()
        maximum = self.alerts(plan['plan_id'], speed_mps=100).json()
        self.assertNotIn(far.pk, [hazard['id'] for hazard in slow['hazards']])
        self.assertIn(far.pk, [hazard['id'] for hazard in fast['hazards']])
        self.assertEqual(slow['warning_distance_m'], 300)
        self.assertEqual(fast['warning_distance_m'], 800)
        self.assertEqual(maximum['warning_distance_m'], 1000)

    def test_progress_does_not_move_backwards_with_small_gps_drift(self):
        plan = self.plan()
        result = self.alerts(plan['plan_id'], progress_m=120).json()
        self.assertEqual(result['tracking_status'], 'on_route')
        self.assertGreaterEqual(result['progress_m'], 120)
        self.assertEqual(self.alerts(plan['plan_id'], progress_m=5000).status_code, 400)

    def test_duplicate_segments_and_dateline_projection_preserve_direction(self):
        segments, length = prepare_route([(0, 179.999), (0, 179.999), (0, -179.999)])
        position, offset = project_route((0, 180), segments)
        self.assertAlmostEqual(position, length / 2, delta=.1)
        self.assertAlmostEqual(offset, 0, delta=.1)
