from datetime import datetime, timezone

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .services import analyze_routes


@api_view(["POST"])
def routes_view(request):
    origin = request.data.get("origin")
    destination = request.data.get("destination")
    departure_raw = request.data.get("departure")
    load_lb = request.data.get("load_lb", 35000)
    interval_miles = request.data.get("interval_miles", 25)

    if not origin or not destination:
        return Response(
            {"error": "origin and destination are required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        departure = (
            datetime.fromisoformat(departure_raw.replace("Z", "+00:00"))
            if departure_raw
            else datetime.now(timezone.utc)
        )
    except ValueError:
        return Response(
            {"error": "departure must be an ISO date/time"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)

    try:
        result = analyze_routes(
            origin, destination, departure, float(load_lb), int(interval_miles)
        )
    except Exception:
        return Response(
            {"error": "routing service unavailable"},
            status=status.HTTP_502_BAD_GATEWAY,
        )

    return Response(result)