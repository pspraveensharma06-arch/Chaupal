"""Pluggable SMS providers for phone OTP. Pick one with SMS_PROVIDER in .env."""
import logging

import requests
from django.conf import settings

log = logging.getLogger(__name__)


class SMSError(Exception):
    pass


class ConsoleSMS:
    """Development: prints the OTP to the server log instead of sending it."""

    def send_otp(self, phone, code):
        log.warning("OTP for %s: %s", phone, code)


class MSG91SMS:
    url = "https://control.msg91.com/api/v5/otp"

    def send_otp(self, phone, code):
        resp = requests.post(
            self.url,
            params={"template_id": settings.MSG91_TEMPLATE_ID, "mobile": phone.lstrip("+"), "otp": code},
            headers={"authkey": settings.MSG91_AUTH_KEY},
            timeout=10,
        )
        if resp.status_code != 200 or resp.json().get("type") != "success":
            raise SMSError(resp.text[:200])


class TwoFactorSMS:
    def send_otp(self, phone, code):
        url = f"https://2factor.in/API/V1/{settings.TWOFACTOR_API_KEY}/SMS/{phone}/{code}/OTP1"
        resp = requests.get(url, timeout=10)
        if resp.status_code != 200 or resp.json().get("Status") != "Success":
            raise SMSError(resp.text[:200])


PROVIDERS = {"console": ConsoleSMS, "msg91": MSG91SMS, "2factor": TwoFactorSMS}


def get_sms_provider():
    return PROVIDERS.get(settings.SMS_PROVIDER, ConsoleSMS)()
