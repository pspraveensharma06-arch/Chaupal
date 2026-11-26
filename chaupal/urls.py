from django.urls import path

from . import views

urlpatterns = [
    path("chaupal/", views.home, name="chaupal"),
    path("chaupal/chuno/", views.pick_city, name="chaupal_pick"),
    path("chaupal/shehar/<str:city>/", views.go_city, name="chaupal_city"),
    path("chaupal/shehar/<str:city>/jagah/", views.add_place, name="chaupal_add_place"),
    path("chaupal/<slug:slug>/judo/", views.join_toggle, name="chaupal_join"),
    path("chaupal/sawaal/<int:pk>/", views.go_poll, name="chaupal_poll"),
    path("chaupal/m/<int:pk>/haath/", views.haath, name="chaupal_haath"),
    path("chaupal/m/<int:pk>/chai/", views.chai, name="chaupal_chai"),
    path("chaupal/<slug:slug>/", views.room, name="chaupal_room"),
    path("chaupal/<slug:slug>/bolo/", views.say, name="chaupal_say"),
    path("chaupal/<slug:slug>/awaaz/", views.voice, name="chaupal_voice"),
]
