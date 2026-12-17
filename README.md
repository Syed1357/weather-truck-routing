# Weather-Aware Truck Routing

A full-stack web app that compares truck routes by travel time and the
weather the truck will actually meet along the way. For each route it
samples checkpoints every 10, 25 or 50 miles, fetches the forecast for
the truck's estimated arrival time at each checkpoint, classifies the
weather risk for the given load weight, and recommends the safest route.

**Live app:** https://weather-truck-routing-syed1357.vercel.app

## Features

- Origin, destination, departure date/time, load weight (lb) and
  checkpoint interval (10 / 25 / 50 miles) inputs
- Up to 3 route options from the OSRM routing API (the public OSRM
  server returns as many alternatives as it finds, so some city pairs
  return 2 routes instead of 3)
- Checkpoints sampled along each route with cumulative distance and
  ETA, derived from OSRM segment distance/duration annotations
- Weather at each checkpoint's ETA hour from Open-Meteo (wind, rain,
  snowfall), fetched for all checkpoints in one batched request
- Risk classification (Low / Moderate / High / Severe / No Travel)
  using the assessment thresholds plus load-weight wind rules
- Route recommendation ordered by fewest Severe miles, then fewest
  High miles, then lowest average risk, then shortest travel time
- Leaflet map with route lines, risk-coloured checkpoint markers with
  weather popups, route summary cards and a checkpoint list
- Forecast heatmap along the selected route corridor with a
  0–48 hour slider; hourly risk scores are precomputed by the API, so
  moving the slider does not refetch

## Risk rules

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind | <25 mph | 25–34 | 35–44 | 45–54 | ≥55 mph |
| Rain | <0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow | <0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

Load rules: wind ≥55 mph is No Travel for any load; 45–54 mph with a
load over 30,000 lb is No Travel; 35–44 mph with a load over
40,000 lb is at least Severe. Severe/High miles are weighted by
segment length, not checkpoint count.

## Architecture

- `frontend/` — React + Vite single-page app, Leaflet/OpenStreetMap
  map. Geocoding uses Nominatim.
- `backend/` — Django + Django REST Framework API. All route, weather
  and risk logic lives in `backend/routing/services.py` as plain
  functions (`get_routes`, `build_checkpoints`, `add_weather`,
  `classify_risk`, `summarize_route`, `analyze_routes`); the view only
  validates input and calls the service layer.
- `api/index.py` — Vercel Python entry point that exposes the Django
  WSGI application, so the frontend and API deploy as one Vercel
  project on one domain.

### API

`POST /api/routes/`

```json
{
  "origin": { "lat": 41.8781, "lng": -87.6298 },
  "destination": { "lat": 39.7392, "lng": -104.9903 },
  "departure": "2026-12-18T03:00:00Z",
  "load_lb": 35000,
  "interval_miles": 25
}

Returns the routes with geometry, checkpoints (distance, ETA, wind,
rain, snow, risk, 49 hourly risk scores), a per-route summary and
recommended_route_id.

Run locally
Backend (Python 3.13):

cd backend
python -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt
python manage.py runserver

Frontend (Node):
cd frontend
npm install
npm run dev


The frontend calls http://127.0.0.1:8000 in development and the same
origin in production.

Tests
cd backend
python manage.py test routing

Unit tests cover the risk classification rules, including the
load-weight wind overrides.

Deployment
Deployed on Vercel as a single project: vercel.json builds the Vite
frontend and routes /api/* to the Django WSGI function in
api/index.py. Environment variables: DJANGO_SECRET_KEY,
DJANGO_DEBUG, DJANGO_ALLOWED_HOSTS.

Assumptions and limitations
Weather is sampled at the forecast hour containing each
checkpoint's ETA.
Rain/snow boundary values follow the table literally: exactly
1.00 in/hr rain and 3.0 in/hr snow are Severe, above that is
No Travel.
The public OSRM server decides how many alternative routes exist;
the UI shows up to 3 and labels the recommendation accordingly.
No database is used; every analysis is computed from the routing
and weather APIs per request.