from allauth.socialaccount.adapter import DefaultSocialAccountAdapter


class SocialAdapter(DefaultSocialAccountAdapter):
    """Google login: fill name from the Google profile; onboarding collects the rest."""

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        if not user.first_name:
            user.first_name = (data.get("name") or data.get("first_name") or "")[:150]
        return user

    def is_auto_signup_allowed(self, request, sociallogin):
        return True
