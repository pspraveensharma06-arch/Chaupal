from django.urls import path

from .consumers import ChaupalConsumer

websocket_urlpatterns = [path("ws/chaupal/<int:room_id>/", ChaupalConsumer.as_asgi())]
