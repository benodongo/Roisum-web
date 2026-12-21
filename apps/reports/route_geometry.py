from math import asin, atan2, cos, pi, radians, sin, sqrt


EARTH_RADIUS_KM = 6371.0088


def decode_route(encoded):
    """Decode an OSRM precision-6 polyline into (latitude, longitude) pairs."""
    if not encoded or len(encoded) > 100000:
        raise ValueError("Provide a non-empty polyline of at most 100,000 characters.")
    coordinates = []
    position = 0
    latitude = longitude = 0
    while position < len(encoded):
        deltas = []
        for _ in range(2):
            value = shift = 0
            while True:
                if position >= len(encoded) or shift > 30:
                    raise ValueError("The route contains an incomplete coordinate.")
                byte = ord(encoded[position]) - 63
                position += 1
                if not 0 <= byte <= 63:
                    raise ValueError("The route contains an invalid character.")
                value |= (byte & 31) << shift
                shift += 5
                if byte < 32:
                    break
            deltas.append(~(value >> 1) if value & 1 else value >> 1)
        latitude += deltas[0]
        longitude += deltas[1]
        if not -90000000 <= latitude <= 90000000 or not -180000000 <= longitude <= 180000000:
            raise ValueError("Route coordinates are outside valid latitude/longitude ranges.")
        coordinates.append((latitude / 1000000, longitude / 1000000))
        if len(coordinates) > 10000:
            raise ValueError("The route must contain no more than 10,000 points.")
    if len(coordinates) < 2:
        raise ValueError("The route must contain at least two points.")
    return coordinates


def angular_distance(start, end):
    lat1, lat2 = radians(start[0]), radians(end[0])
    delta_lat = lat2 - lat1
    delta_lon = radians(end[1] - start[1])
    haversine = sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    return 2 * asin(sqrt(max(0, min(1, haversine))))


def bearing(start, end):
    lat1, lat2 = radians(start[0]), radians(end[0])
    delta_lon = radians(end[1] - start[1])
    return atan2(
        sin(delta_lon) * cos(lat2),
        cos(lat1) * sin(lat2) - sin(lat1) * cos(lat2) * cos(delta_lon),
    )


def distance_to_segment(point, start, end):
    """Shortest spherical distance to the finite great-circle segment, in km."""
    length = angular_distance(start, end)
    if length >= pi - 1e-8:
        raise ValueError("Antipodal route endpoints do not define a unique road segment.")
    from_start = angular_distance(start, point)
    if length < 1e-12:
        return from_start * EARTH_RADIUS_KM
    angle = bearing(start, point) - bearing(start, end)
    along_track = atan2(sin(from_start) * cos(angle), cos(from_start))
    if along_track < 0:
        return from_start * EARTH_RADIUS_KM
    if along_track > length:
        return angular_distance(end, point) * EARTH_RADIUS_KM
    cross_track = asin(max(-1, min(1, sin(from_start) * sin(angle))))
    return abs(cross_track) * EARTH_RADIUS_KM


def prepare_route(coordinates):
    segments = []
    progress = 0.0
    for start, end in zip(coordinates, coordinates[1:]):
        length = angular_distance(start, end)
        if length >= pi - 1e-8:
            raise ValueError("Antipodal endpoints do not define a unique route.")
        if length < 1e-12:
            continue
        segments.append((start, end, length, bearing(start, end), progress))
        progress += length * EARTH_RADIUS_KM * 1000
    if not segments:
        raise ValueError("A route must have a non-zero length.")
    return segments, progress


def project_route(point, segments, minimum_m=0):
    """Return along-route progress and perpendicular offset, both in metres."""
    best = None
    radius = EARTH_RADIUS_KM * 1000
    for start, end, length, direction, progress in segments:
        from_start = angular_distance(start, point)
        angle = bearing(start, point) - direction
        along = atan2(sin(from_start) * cos(angle), cos(from_start))
        along = max(0, min(length, along))
        position = progress + along * radius
        if position < minimum_m:
            continue
        if along == 0:
            offset = from_start * radius
        elif along == length:
            offset = angular_distance(end, point) * radius
        else:
            offset = abs(asin(max(-1, min(1, sin(from_start) * sin(angle))))) * radius
        if best is None or offset < best[1] - .001:
            best = (position, offset)
    return best
