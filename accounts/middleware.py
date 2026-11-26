from django.shortcuts import redirect

SKIP_PREFIXES = ("/onboarding/", "/logout/", "/admin/", "/accounts/", "/static/", "/media/", "/ws/",
                 "/sw.js", "/terms/", "/privacy/", "/grievance/", "/login/")


class OnboardingMiddleware:
    """Logged-in users must pick name, city and age group before using the site."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if (
            user.is_authenticated
            and not user.is_staff
            and not user.is_onboarded
            and not request.path.startswith(SKIP_PREFIXES)
            and not request.path.endswith("/og.png")
        ):
            return redirect(f"/onboarding/?next={request.path}")
        return self.get_response(request)
