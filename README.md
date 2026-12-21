# RoISUM

A Django workspace for road observations and journey records, with a responsive
interface using locally served CSS/JavaScript, Leaflet street maps, and SVG.

## Features

- Personal dashboard with real report/trip counts and recent activity.
- Road reports with categories, optional photos, search, pagination, and resolution.
- OpenStreetMap street explorer with report-type/search filters and selectable
  locations. A locally served Leaflet map marks community reports; an expandable
  local coordinate overview shows all matching points (latest 500 active reports).
  The same page now includes route alternatives and opt-in driver guidance.
- Trip creation/editing with optional sensor files and time/coordinate validation.
- Registration with Django password validation, email login, POST-only logout,
  and profile editing.
- Existing report, trip, catalog, and profile APIs, with session authentication
  for browser clients and existing JWT authentication in production mode.
- Route-report lookup accepting OSRM precision-6 polylines. It uses standard-library
  spherical geometry and an approximately 50-metre proximity threshold, including
  finite segment endpoints and routes crossing the date line. It scans active
  reports; large deployments should use approved spatial indexing infrastructure.

## Dependency policy

Following explicit confirmation of organizational approval, Leaflet **1.9.4** was
downloaded from its published npm package and its unmodified distribution files
and BSD licence vendored under `roisumWeb/static/vendor/leaflet`. `package.json`
and `package-lock.json` record that exact dependency. No npm install scripts ran.
Runtime JavaScript/CSS are served locally; only map tiles go to OpenStreetMap and
disclose the visible geographic area. Visible copyright attribution and a
larger-map link are provided. Other workspace pages use local assets and platform
fonts without external resources. This is not a blanket claim that other packages
are Microsoft-approved.

The vendored files are ready to serve; Node/npm are not required to run Django.
If an authorized maintainer needs to reproduce them with approved npm access:

```powershell
npm ci --ignore-scripts --no-audit --no-fund
Copy-Item .\node_modules\leaflet\dist\leaflet.js, .\node_modules\leaflet\dist\leaflet.js.map, .\node_modules\leaflet\dist\leaflet.css, .\node_modules\leaflet\LICENSE .\roisumWeb\static\vendor\leaflet\
Copy-Item .\node_modules\leaflet\dist\images\* .\roisumWeb\static\vendor\leaflet\images\
```

The local coordinate overview and report list remain usable if external maps
cannot load. The map shows all matching reports within street-tile coverage;
polar coordinates remain in the local overview with an explanation. It supplies
street context; the separate navigation API supplies routing and advisory alerts.
OSM's public services have no SLA;
review the [tile usage policy](https://operations.osmfoundation.org/policies/tiles/)
and provision an approved service for production scale. Do not bulk-download tiles.

## Local development without downloads

Local mode requires already-installed Django, Django REST Framework, and Pillow.
It explicitly disables optional JWT/allauth integrations and uses SQLite and
Django session authentication instead. Missing dependencies are not installed
automatically. Do not use this mode in production.

In PowerShell, from the repository root:

```powershell
$env:ROISUM_LOCAL = '1'
$env:DJANGO_SECRET_KEY = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

Open `http://127.0.0.1:8000/`. Keep the same secret key across restarts if you want
existing sessions to remain valid; never commit a real deployment secret.

Before creating reports, sign in to `/admin/` as an administrator and add a report
type and its report subtypes (categories). No sample data is inserted automatically.
All displayed/entered times are UTC. Uploaded media is served by Django only
during local development.

Run the regression tests with the same environment variables:

```powershell
python manage.py test apps.accounts apps.sensor apps.reports --noinput
python manage.py check
python manage.py makemigrations --check --dry-run
node --check .\roisumWeb\static\assets\js\roisum.js
```

## Production and compatibility

Unset `ROISUM_LOCAL` for the existing PostgreSQL/JWT/allauth configuration.
Production still requires its existing dependencies from an organization-approved
source, environment configuration, HTTPS, and a web server for static/media files.
The existing production dependency stack must be validated in that environment;
the no-download local mode does not exercise JWT or allauth.

Database migrations are now versioned. For an existing database whose tables were
created without migrations, back it up and compare its schema to the initial
migrations before considering Django's `migrate --fake-initial`. Do not apply
that option blindly to an existing deployment.

API behavior changes:

- Report detail reads/updates are limited to the owning user; missing/inaccessible
  reports return 404.
- Creating/deleting report types or categories requires staff access. Catalog
  reads require authentication, and empty catalogs return an empty list.
- Invalid coordinates, category/type mismatches, reversed trip times, and malformed
  routes return validation errors rather than being saved or hidden.
- Browser logout requires a CSRF-protected POST. Existing URL paths are preserved.

The sensor ML scripts remain standalone experiments using simulated data. Uploaded
trip files are stored, not automatically analyzed; no production road-condition
classifier or digital twin is claimed.

## Mobile service API

The sibling Flutter project `roisum-mobile-app` uses these endpoints. Run
`python manage.py migrate` before connecting it. Local mode supports these APIs
without JWT/allauth packages; the existing production JWT routes remain available.

Native clients use `Authorization: Token <access>` with the opaque token returned
by the mobile authentication endpoints. Tokens expire after seven days by default
(`MOBILE_TOKEN_LIFETIME`), and expired sessions must sign in again. There is no
mobile refresh token. Online logout revokes the user's shared mobile token across
devices. Serve authentication and data over HTTPS outside local development.
Authentication endpoints are limited to ten requests per minute per IP by the
default throttle; configure an approved shared Django cache for multi-worker
production deployments rather than relying on a per-process cache.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health/` | Public service/API-version probe |
| POST | `/api/mobile/auth/register/` | `first_name`, `last_name`, `email`, `password1`, `password2` |
| POST | `/api/mobile/auth/login/` | `email`, `password` |
| POST | `/api/mobile/auth/logout/` | Revoke the current mobile token; returns 204 |
| GET/PATCH | `/api/mobile/profile/` | Current profile; multipart accepts `profile_pic` |
| GET | `/api/mobile/dashboard/` | User, counts, recent reports and trips |
| GET | `/api/resources/categories/` | Report types with nested `report_sub_types` |
| GET/POST | `/api/reports/` | Personal active reports / create a report |
| GET/PATCH | `/api/reports/<id>/` | Owner-only detail / update or resolve |
| GET | `/api/reports/on-road/?polyline=...` | Reports near an OSRM precision-6 route |
| POST | `/api/navigation/routes/` | Driving alternatives, geometry, instructions, and report counts |
| POST | `/api/navigation/alerts/` | Fresh route-progress assessment and reported dangers ahead |
| GET/POST | `/api/trips/` | Personal trips / create or retry an upload |
| GET/PATCH/DELETE | `/api/trips/<id>/` | Owner-only trip operations |
| GET | `/api/trips/<id>/data/` | Owner-authenticated sensor-file download |

Successful registration/login returns:

```json
{
  "access": "<opaque token>",
  "token_type": "Token",
  "expires_at": "<ISO-8601 UTC expiry>",
  "user": {
    "id": 1,
    "first_name": "Alex",
    "last_name": "Driver",
    "email": "alex@example.test",
    "bio": "",
    "phone_number": "",
    "profile_pic": null
  }
}
```

Lists remain JSON arrays to match the mobile client. Errors use Django REST
Framework field errors or `detail`; 400 means invalid input, 401 invalid/expired
mobile authentication, 403 insufficient permissions, 404 missing/inaccessible
records, and 429 throttling.

### Reports

Report creation accepts JSON or multipart with `report_type`, `report_sub_type`,
`reported_at` (ISO-8601), `latitude`, `longitude`, an optional
`report_description` (at most 50 characters), and optional `image`.
Category IDs must belong to the selected report type. The current user is
assigned by the server.

Without location parameters, reports belong to the caller. Add
`include_resolved=true` for personal history. Supplying **all three** parameters
`latitude`, `longitude`, and `distance` returns active **community** reports within
that radius in kilometres (0.01-100 km), regardless of `include_resolved`.
Optional `q` searches descriptions/type names. This is spherical proximity, not
a verified road hazard or navigation guarantee.

### Navigation and road-danger warnings

The web explorer and mobile navigation use the same authenticated endpoints.
Web clients use the existing session and CSRF token; native clients use their
mobile token. No extra routing library is required.

`POST /api/navigation/routes/` accepts:

```json
{
  "start": {"latitude": -1.272751, "longitude": 36.805506},
  "destination": {"latitude": -1.2921, "longitude": 36.8219}
}
```

It returns 201 with `plan_id`, `expires_in_s`, and up to three genuine `routes`.
Each includes `id`, `distance_m`, `duration_s`, GeoJSON `geometry`, normalized
`steps`, `hazards`, and planning-time `report_count`. A provider may return just
one route. Clients can select the fastest estimate or fewer reports; **fewer
reports does not imply a safer road**. Coordinates must be within street-map
coverage and endpoints 10 m-750 km apart.

`POST /api/navigation/alerts/` accepts `plan_id`, `route_id`, `position` (the same
coordinate shape), `accuracy_m`, optional `speed_mps`, and optional previous
`progress_m`. It returns `tracking_status`, `message`, `progress_m`, `arrived`,
`hazards`, and `next_maneuver`. On-route assessments also include remaining and
warning distances. Each danger has a stable report `id` and `distance_ahead_m`.
Clients poll every five seconds, discard stale/in-flight results after stopping,
and announce each danger once per journey, including across automatic reroutes.

Only active community reports within a 50 m route corridor and ahead are
included. The warning window is 300 m minimum, extends to 20 seconds of reported
speed, and is capped at 1 km. GPS accuracy worse than 50 m yields `low_accuracy`;
departing the corridor yields `off_route`, not an assertion that the road is clear.
Clients reject fixes older than 15 seconds and delayed assessments after
substantial movement. Resolutions and new reports are reflected on subsequent
polls. Parallel roads, intersections, GPS errors, loops, stale/unreported dangers,
and network interruptions limit the assessment. This is advisory guidance, not a
validated safety or emergency system. Arrival requires proximity to the route end.

Plans expire after one hour, are scoped to their creator, and return 404 when
expired/unavailable. Routes are limited to 12 requests/minute/user and assessments
to 60. Routing/provider failures return 503 explicitly; invalid input returns 400.
Clients replan after off-route detection or plan expiration with a 30-second
cooldown and retain warning deduplication.

The user approved the public OSRM demo **for local development/test coordinates
only**. It receives the journey's start/destination, not the backend token.
Production must set `ROISUM_OSRM_URL` to an approved HTTPS OSRM-compatible driving
service; the public demo is rejected outside local mode. Configure an approved
shared cache for multi-worker deployments. The built-in database cache needs no
new library:

```powershell
$env:ROISUM_CACHE_TABLE = 'roisum_cache'
python manage.py createcachetable
```

Run that once against the deployment database before starting workers. Otherwise
Django's default per-process memory cache is suitable only for development.
Plan data contains journey coordinates; protect and expire the cache accordingly.
The current bounded in-process geometry assessment supports at most 10,000 route
vertices and 500 candidate reports; larger responses fail explicitly. Provision
approved spatial indexing and load-test before production-scale driver use.

Web guidance is opt-in, uses browser GPS and optional speech, and requires HTTPS
(localhost is supported for development). Stop cancels GPS, polling, and speech.
Keep the page open; mobile-browser background delivery is not guaranteed. Web
driver alerts do not automatically create trip records.

### Trips and uploads

Trip creation accepts `start_time`, optional `end_time`, `start_point_lat`,
`start_point_long`, `destination_lat`, `destination_long`, optional `client_id`,
and optional multipart `trip_data`. Coordinates and time order are validated.

A non-empty `client_id` is unique per user and immutable after creation. The first
POST returns 201; a valid repeated POST with the same user/client ID returns the
original trip and 200 without saving a duplicate file. Reuse an ID only when
retrying the same intended trip. Old clients may omit it, but retries then
cannot be deduplicated.

API `trip_data` URLs point to the owner-authenticated download endpoint. Production
storage/web-server configuration must also prevent direct public access to raw
trip uploads; changing the API URL alone does not make an existing public media
directory private. Development media serving is not a production access policy.

### Device connectivity and checks

Android emulator debug builds connect to `http://10.0.2.2:8000`; this host is
allowed only in local mode. For a physical device, set `DJANGO_ALLOWED_HOSTS` to
the actual approved server/LAN hostname and configure the mobile
`ROISUM_API_URL` accordingly. Native clients do not need a browser CORS library.

The backend tests include token expiry/revocation, partial profiles, nearby
community reports, trip-upload retry deduplication, protected file downloads,
and a complete mobile journey over a real local HTTP connection:

```powershell
python manage.py test apps.accounts apps.sensor apps.reports --noinput
```
