from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.login_page, name="login"),
    path("login/otp/send/", views.otp_send, name="otp_send"),
    path("login/otp/verify/", views.otp_verify, name="otp_verify"),
    path("login/demo/", views.demo_login, name="demo_login"),
    path("logout/", views.logout_view, name="logout"),
    path("onboarding/", views.onboarding, name="onboarding"),
    path("settings/", views.onboarding, name="settings"),
    path("u/<str:username>/", views.profile, name="profile"),
    path("u/<str:username>/follow/", views.follow_toggle, name="follow_toggle"),
    path("chitthi/", views.chitthi_list, name="chitthi"),
    path("chitthi/ghanti/", views.chitthi_badge, name="chitthi_badge"),
    path("push/subscribe/", views.push_subscribe, name="push_subscribe"),
    path("sw.js", views.service_worker, name="service_worker"),
]
