from django.urls import path

from .consumers import PollResultsConsumer

websocket_urlpatterns = [path("ws/polls/", PollResultsConsumer.as_asgi())]
