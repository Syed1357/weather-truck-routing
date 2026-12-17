from django.urls import path

from .views import routes_view

urlpatterns = [
    path("routes/", routes_view, name="routes"),
]