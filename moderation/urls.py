from django.urls import path

from . import views

urlpatterns = [
    path("report/<str:kind>/<int:pk>/", views.report_view, name="report"),
]
