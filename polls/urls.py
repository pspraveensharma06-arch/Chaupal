from django.templatetags.static import static
from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("trending/", views.trending, name="trending"),
    path("ask/", views.ask, name="ask"),
    path("aaj/", views.daily, name="daily"),
    path("t/<slug:slug>/", views.topic, name="topic"),
    path("p/<int:pk>/", views.poll_detail, name="poll_detail"),
    path("p/<int:pk>/vote/", views.vote, name="vote"),
    path("p/<int:pk>/save/", views.save_toggle, name="save_toggle"),
    path("p/<int:pk>/og.png", views.og_image, name="og_image"),
    path("p/<int:pk>/story.png", views.story_image, name="story_image"),
    path("jhatpat/", views.jhatpat, name="jhatpat"),
    path("terms/", views.legal, {"page": "terms"}, name="terms"),
    path("privacy/", views.legal, {"page": "privacy"}, name="privacy"),
    path("grievance/", views.legal, {"page": "grievance"}, name="grievance"),
    path("favicon.ico", RedirectView.as_view(url=static("img/favicon.svg"), permanent=True)),
]
