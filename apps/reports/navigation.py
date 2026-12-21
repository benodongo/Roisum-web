import json
import logging
import math
import socket
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.reports.models import Report
from apps.reports.route_geometry import EARTH_RADIUS_KM, angular_distance, prepare_route, project_route

logger = logging.getLogger(__name__)
CORRIDOR_M = 50


class RoutingUnavailable(APIException):
    status_code = 503
    default_detail = 'Routing is unavailable. Try again later; existing road reports remain available.'


class PointSerializer(serializers.Serializer):
    latitude = serializers.FloatField(min_value=-85.05, max_value=85.05)
    longitude = serializers.FloatField(min_value=-180, max_value=180)

    def validate(self, attrs):
        if not all(math.isfinite(value) for value in attrs.values()):
            raise ValidationError('Coordinates must be finite.')
        return attrs


class RouteRequestSerializer(serializers.Serializer):
    start = PointSerializer()
    destination = PointSerializer()

    def validate(self, attrs):
        start, end = attrs['start'], attrs['destination']
        distance = angular_distance((start['latitude'], start['longitude']),
                                    (end['latitude'], end['longitude'])) * EARTH_RADIUS_KM
        if not .01 <= distance <= 750:
            raise ValidationError('Choose distinct points between 10 metres and 750 km apart.')
        return attrs


class AlertRequestSerializer(serializers.Serializer):
    plan_id = serializers.UUIDField()
    route_id = serializers.IntegerField(min_value=0, max_value=2)
    position = PointSerializer()
    accuracy_m = serializers.FloatField(min_value=0, max_value=100000)
    speed_mps = serializers.FloatField(min_value=0, max_value=100, default=0)
    progress_m = serializers.FloatField(min_value=0, required=False)

    def validate(self, attrs):
        for field in ('accuracy_m', 'speed_mps', 'progress_m'):
            if field in attrs and not math.isfinite(attrs[field]):
                raise ValidationError({field: 'Enter a finite number.'})
        return attrs


class RouteThrottle(UserRateThrottle):
    rate = '12/min'
    scope = 'navigation_routes'


class AlertThrottle(UserRateThrottle):
    rate = '60/min'
    scope = 'navigation_alerts'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_routes(start, destination):
    base = settings.OSRM_BASE_URL.rstrip('/')
    parsed = urlsplit(base)
    if (not parsed.hostname or parsed.scheme != 'https' or parsed.username or parsed.password
            or parsed.query or parsed.fragment):
        raise RoutingUnavailable('Configure ROISUM_OSRM_URL with an approved HTTPS OSRM endpoint.')
    if parsed.hostname == 'router.project-osrm.org' and not settings.LOCAL_DEVELOPMENT:
        raise RoutingUnavailable('The public OSRM demo is restricted to local development.')
    coordinates = f"{start['longitude']},{start['latitude']};{destination['longitude']},{destination['latitude']}"
    query = urlencode({'alternatives': '3', 'overview': 'full', 'steps': 'true', 'geometries': 'geojson'})
    request = Request(f'{base}/route/v1/driving/{coordinates}?{query}',
                      headers={'Accept': 'application/json', 'User-Agent': 'RoISUM/1.0'})
    try:
        with build_opener(NoRedirect()).open(request, timeout=15) as response:
            body = response.read(4_000_001)
        if len(body) > 4_000_000:
            raise RoutingUnavailable('The routing response was too large. Choose a shorter journey.')
        data = json.loads(body)
    except (HTTPError, URLError, TimeoutError, socket.timeout, json.JSONDecodeError, UnicodeDecodeError) as error:
        logger.warning('OSRM request failed (%s)', type(error).__name__)
        raise RoutingUnavailable() from error
    if not isinstance(data, dict):
        raise RoutingUnavailable('The routing provider returned an invalid response.')
    if data.get('code') == 'NoRoute':
        raise ValidationError('No drivable route was found between these points.')
    if data.get('code') != 'Ok' or not isinstance(data.get('routes'), list) or not data['routes']:
        raise RoutingUnavailable('The routing provider did not return usable routes.')
    return data['routes'][:3]


def finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError('Expected a finite number.')
    return float(value)


def normalize_route(raw, route_id):
    try:
        distance, duration = finite_number(raw['distance']), finite_number(raw['duration'])
        coordinates = raw['geometry']['coordinates']
        if (raw['geometry']['type'] != 'LineString' or not isinstance(coordinates, list)
                or not 2 <= len(coordinates) <= 10000 or distance <= 0 or duration <= 0):
            raise ValueError('Invalid route geometry or duration.')
        points = []
        for coordinate in coordinates:
            if not isinstance(coordinate, list) or len(coordinate) != 2:
                raise ValueError('Invalid route coordinate.')
            longitude, latitude = map(finite_number, coordinate)
            if abs(latitude) > 85.05 or abs(longitude) > 180:
                raise ValueError('Route coordinates are outside street-map coverage.')
            points.append((latitude, longitude))
        segments, length = prepare_route(points)
        steps = []
        traveled = 0
        for leg in raw['legs']:
            for step in leg['steps']:
                maneuver = step['maneuver']
                kind = str(maneuver['type'])[:50]
                modifier = str(maneuver.get('modifier', ''))[:50]
                name = str(step.get('name', ''))[:100]
                if kind in ('roundabout', 'rotary'):
                    instruction = f"At the roundabout, take exit {int(maneuver.get('exit', 1))}"
                elif kind == 'arrive':
                    instruction = 'Arrive at your destination'
                elif kind == 'depart':
                    instruction = 'Head along the selected route'
                else:
                    instruction = f"{kind.replace('_', ' ').capitalize()} {modifier}".strip()
                if name:
                    instruction += f' on {name}'
                steps.append({'instruction': instruction, 'at_m': traveled * length / distance, 'type': kind})
                step_distance = finite_number(step['distance'])
                if step_distance < 0:
                    raise ValueError('Invalid step distance.')
                traveled += step_distance
        if not steps:
            raise ValueError('The provider omitted driving instructions.')
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        logger.warning('Invalid OSRM route (%s)', type(error).__name__)
        raise RoutingUnavailable('The routing provider returned incomplete route data.') from error
    return {
        'id': route_id, 'distance_m': distance, 'duration_s': duration,
        'geometry': {'type': 'LineString', 'coordinates': [[lon, lat] for lat, lon in points]},
        'steps': steps, '_segments': segments, '_length_m': length,
    }


def route_hazards(route):
    coordinates = route['geometry']['coordinates']
    latitudes = [point[1] for point in coordinates]
    longitudes = [point[0] for point in coordinates]
    reports = Report.objects.filter(
        is_active=True, latitude__gte=min(latitudes) - .03, latitude__lte=max(latitudes) + .03,
    ).select_related('report_type', 'report_sub_type')
    if max(longitudes) - min(longitudes) < 180:
        margin = .03 / max(.08, math.cos(math.radians(max(map(abs, latitudes)))))
        low, high = min(longitudes) - margin, max(longitudes) + margin
        if low < -180:
            reports = reports.filter(Q(longitude__gte=low + 360) | Q(longitude__lte=high))
        elif high > 180:
            reports = reports.filter(Q(longitude__gte=low) | Q(longitude__lte=high - 360))
        else:
            reports = reports.filter(longitude__gte=low, longitude__lte=high)
    candidates = list(reports.order_by('pk')[:501])
    if len(candidates) > 500:
        raise RoutingUnavailable('Too many reports to assess this route reliably. Choose a shorter route.')
    hazards = []
    for report in candidates:
        if not all(math.isfinite(value) for value in (report.latitude, report.longitude)) or abs(report.longitude) > 180:
            raise RoutingUnavailable('An active report has invalid coordinates and needs correction.')
        projection = project_route((report.latitude, report.longitude), route['_segments'])
        if projection[1] <= CORRIDOR_M:
            hazards.append({
                'id': report.pk, 'description': report.report_description or report.report_sub_type.name,
                'type': report.report_type.name, 'latitude': report.latitude, 'longitude': report.longitude,
                'reported_at': report.reported_at.isoformat(),
                'route_position_m': round(projection[0], 1), 'offset_m': round(projection[1], 1),
            })
    return sorted(hazards, key=lambda hazard: (hazard['route_position_m'], hazard['id']))


def public_route(route):
    return {key: value for key, value in route.items() if not key.startswith('_')}


class RoutePlanView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [RouteThrottle]

    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        routes = [normalize_route(raw, index) for index, raw in enumerate(fetch_routes(**values))]
        for route in routes:
            route['hazards'] = route_hazards(route)
            route['report_count'] = len(route['hazards'])
        plan_id = str(uuid.uuid4())
        cache.set(f'navigation:{request.user.pk}:{plan_id}', routes, settings.NAVIGATION_PLAN_SECONDS)
        return Response({
            'plan_id': plan_id, 'expires_in_s': settings.NAVIGATION_PLAN_SECONDS,
            'routes': [public_route(route) for route in routes],
            'notice': 'Community reports are unverified. Fewer reports does not guarantee a safer route.',
        }, status=201)


class RouteAlertsView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [AlertThrottle]

    def post(self, request):
        serializer = AlertRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        routes = cache.get(f"navigation:{request.user.pk}:{values['plan_id']}")
        if routes is None:
            raise NotFound('This route plan expired or is unavailable. Plan the journey again.')
        route = next((route for route in routes if route['id'] == values['route_id']), None)
        if route is None:
            raise NotFound('This route alternative is unavailable.')
        previous = values.get('progress_m', 0)
        if previous > route['_length_m'] + 50:
            raise ValidationError({'progress_m': 'Progress exceeds this route.'})
        base = {'hazards': [], 'next_maneuver': None, 'arrived': False, 'progress_m': previous}
        if values['accuracy_m'] > 50:
            return Response({**base, 'tracking_status': 'low_accuracy',
                             'message': 'GPS accuracy is too low to assess road dangers. Await a better fix.'})
        position = values['position']
        point = (position['latitude'], position['longitude'])
        projection = project_route(point, route['_segments'], max(0, previous - 25))
        if projection is None or projection[1] > 50:
            return Response({**base, 'tracking_status': 'off_route',
                             'message': 'You are off the selected route. Replan before relying on alerts.'})
        progress = max(previous, projection[0])
        distance_to_end = angular_distance(point, route['_segments'][-1][1]) * EARTH_RADIUS_KM * 1000
        arrived = route['_length_m'] - progress <= 30 and distance_to_end <= 30
        warning_distance = max(300, min(1000, values['speed_mps'] * 20))
        hazards = []
        for hazard in route_hazards(route):
            ahead = hazard['route_position_m'] - progress
            if 0 <= ahead <= warning_distance:
                hazards.append({**hazard, 'distance_ahead_m': round(ahead)})
        next_step = next((step for step in route['steps'] if step['at_m'] >= progress + 3), None)
        return Response({
            'tracking_status': 'arrived' if arrived else 'on_route',
            'message': 'Arrival detected. Stop when it is safe to do so.' if arrived else 'Following the selected route.',
            'progress_m': round(progress, 1), 'arrived': arrived,
            'distance_remaining_m': round(max(0, route['_length_m'] - progress)),
            'warning_distance_m': round(warning_distance),
            'hazards': hazards,
            'next_maneuver': ({**next_step, 'distance_m': round(next_step['at_m'] - progress)} if next_step else None),
        })
