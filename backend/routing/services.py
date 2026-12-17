import requests
from datetime import timedelta, timezone
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"

def get_routes(origin, destination):
    coords = f"{origin['lng']},{origin['lat']};{destination['lng']},{destination['lat']}"
    params = {
    "alternatives": 3,
    "overview": "full",
    "geometries": "geojson",
    "annotations": "distance,duration",
    }
    response = requests.get(f"{OSRM_URL}/{coords}", params=params, timeout=10)

    data = response.json()
    if data.get("code") != "Ok":
        raise RuntimeError("routing service unavailable")

    routes = []
    for index, route in enumerate(data["routes"]):
        routes.append({
            "id": index,
            "distance_m": route["distance"],
            "duration_s": route["duration"],
            "geometry": route["geometry"]["coordinates"],
            "annotation": route["legs"][0]["annotation"],
        })
    return routes


RISK_LABELS = ["Low", "Moderate", "High", "Severe", "No Travel"]


def _score(value, cuts):
    score = 0
    for cut in cuts:
        if value >= cut:
            score += 1
    return score


def classify_risk(wind_mph, rain_in, snow_in, load_lb):
    wind_score = _score(wind_mph, (25, 35, 45, 55))
    rain_score = _score(rain_in, (0.10, 0.25, 0.50)) + (1 if rain_in > 1.00 else 0)
    snow_score = _score(snow_in, (0.5, 1.0, 2.0)) + (1 if snow_in > 3.0 else 0)
    score = max(wind_score, rain_score, snow_score)

    if wind_mph >= 55:
        score = 4
    elif wind_mph >= 45 and load_lb > 30000:
        score = 4
    elif wind_mph >= 35 and load_lb > 40000:
        score = max(score, 3)

    return {"score": score, "label": RISK_LABELS[score]}


def build_checkpoints(route, interval_miles=25):
    coords = route["geometry"]
    distances = route["annotation"].get("distance", [])
    durations = route["annotation"].get("duration", [])
    interval_m = interval_miles * 1609.344

    checkpoints = []
    travelled_m = 0
    elapsed_s = 0
    next_at_m = 0

    for i in range(len(coords) - 1):
        segment_m = distances[i] if i < len(distances) else 0
        segment_s = durations[i] if i < len(durations) else 0

        while segment_m > 0 and next_at_m <= travelled_m + segment_m:
            fraction = (next_at_m - travelled_m) / segment_m
            lng = coords[i][0] + (coords[i + 1][0] - coords[i][0]) * fraction
            lat = coords[i][1] + (coords[i + 1][1] - coords[i][1]) * fraction
            checkpoints.append({
                "lat": lat,
                "lng": lng,
                "distance_miles": round(next_at_m / 1609.344, 1),
                "eta_offset_s": round(elapsed_s + segment_s * fraction),
            })
            next_at_m += interval_m

        travelled_m += segment_m
        elapsed_s += segment_s

    total_miles = route["distance_m"] / 1609.344
    if not checkpoints or checkpoints[-1]["distance_miles"] < total_miles - 1:
        checkpoints.append({
            "lat": coords[-1][1],
            "lng": coords[-1][0],
            "distance_miles": round(total_miles, 1),
            "eta_offset_s": round(route["duration_s"]),
        })

    return checkpoints


def add_weather(checkpoints, departure, load_lb):
    if not checkpoints:
        return checkpoints

    params = {
        "latitude": ",".join(str(c["lat"]) for c in checkpoints),
        "longitude": ",".join(str(c["lng"]) for c in checkpoints),
        "hourly": "wind_speed_10m,rain,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "UTC",
        "forecast_days": 16,
    }
    response = requests.get(
        "https://api.open-meteo.com/v1/forecast", params=params, timeout=20
    )
    data = response.json()
    if isinstance(data, dict):
        data = [data]

    departure_hour = departure.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:00")

    for checkpoint, location in zip(checkpoints, data):
        hourly = location["hourly"]
        times = hourly["time"]
        eta = departure + timedelta(seconds=checkpoint["eta_offset_s"])
        eta_hour = eta.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:00")
        index = times.index(eta_hour) if eta_hour in times else len(times) - 1

        wind = hourly["wind_speed_10m"][index] or 0
        rain = hourly["rain"][index] or 0
        snow = hourly["snowfall"][index] or 0

        checkpoint["eta"] = eta.astimezone(timezone.utc).isoformat()
        checkpoint["wind_mph"] = round(wind, 1)
        checkpoint["rain_in"] = round(rain, 3)
        checkpoint["snow_in"] = round(snow, 3)
        checkpoint["risk"] = classify_risk(wind, rain, snow, load_lb)

        start = times.index(departure_hour) if departure_hour in times else 0
        hourly_risk = []
        for hour in range(49):
            i = min(start + hour, len(times) - 1)
            risk = classify_risk(
                hourly["wind_speed_10m"][i] or 0,
                hourly["rain"][i] or 0,
                hourly["snowfall"][i] or 0,
                load_lb,
            )
            hourly_risk.append(risk["score"])
        checkpoint["hourly_risk"] = hourly_risk

    return checkpoints


def summarize_route(route, checkpoints):
    severe_miles = 0
    high_miles = 0
    weighted_risk = 0
    covered_miles = 0

    for i, checkpoint in enumerate(checkpoints):
        next_miles = (
            checkpoints[i + 1]["distance_miles"]
            if i + 1 < len(checkpoints)
            else checkpoint["distance_miles"]
        )
        segment_miles = max(next_miles - checkpoint["distance_miles"], 0)
        score = checkpoint["risk"]["score"]

        if score >= 3:
            severe_miles += segment_miles
        elif score == 2:
            high_miles += segment_miles

        weighted_risk += score * segment_miles
        covered_miles += segment_miles

    worst = max(checkpoints, key=lambda c: c["risk"]["score"])["risk"]["label"]

    return {
        "distance_miles": round(route["distance_m"] / 1609.344, 1),
        "duration_hours": round(route["duration_s"] / 3600, 2),
        "severe_miles": round(severe_miles, 1),
        "high_miles": round(high_miles, 1),
        "average_risk": round(weighted_risk / covered_miles, 2) if covered_miles else 0,
        "worst_risk": worst,
    }


def analyze_routes(origin, destination, departure, load_lb, interval_miles=25):
    routes = get_routes(origin, destination)

    for route in routes:
        checkpoints = add_weather(
            build_checkpoints(route, interval_miles), departure, load_lb
        )
        route["checkpoints"] = checkpoints
        route["summary"] = summarize_route(route, checkpoints)
        route.pop("annotation", None)

    recommended = min(
        routes,
        key=lambda r: (
            r["summary"]["severe_miles"],
            r["summary"]["high_miles"],
            r["summary"]["average_risk"],
            r["duration_s"],
        ),
    )

    return {"routes": routes, "recommended_route_id": recommended["id"]}