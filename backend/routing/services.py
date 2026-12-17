import requests

OSRM_URL = "https://router.project-osrm.org/route/v1/driving"

def get_routes(origin, destination):
    coords = f"{origin['lng']},{origin['lat']};{destination['lng']},{destination['lat']}"
    params = {
    "alternatives": 2,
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