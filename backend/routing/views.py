from django.shortcuts import render

# Create your views here.
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from .services import get_routes


@api_view(["POST"])
def routes_view(request):
    origin = request.data.get("origin")
    destination = request.data.get("destination")

    if not origin or not destination:
        return Response(
            {"error": "origin and destination are required"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        routes = get_routes(origin, destination)
    except Exception:
        return Response(
            {"error": "routing service unavailable"},
            status=status.HTTP_502_BAD_GATEWAY,
        )

    return Response({"routes": routes})