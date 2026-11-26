from django.urls import path

from . import views

urlpatterns = [
    path("p/<int:pk>/comment/", views.add_comment, name="add_comment"),
    path("react/<str:kind>/<int:pk>/", views.react, name="react"),
]
