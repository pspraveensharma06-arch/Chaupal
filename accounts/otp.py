"""Phone OTP: 6-digit code, hashed in cache, 5 minute expiry, 5 attempts."""
import hashlib
import hmac
import re
import secrets

from django.conf import settings
from django.core.cache import cache

OTP_TTL = 300
MAX_ATTEMPTS = 5
RESEND_GAP = 30
PHONE_RE = re.compile(r"^[6-9]\d{9}$")


def normalize_phone(raw):
    """Accepts 98xxxxxxxx, 098..., +91 98..., returns +9198xxxxxxxx or None."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    digits = digits.lstrip("0")
    return f"+91{digits}" if PHONE_RE.match(digits) else None


def _hash(phone, code):
    return hmac.new(settings.SECRET_KEY.encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def issue(phone):
    """Returns the code, or None if asked again too soon."""
    if not cache.add(f"otp-gap:{phone}", 1, RESEND_GAP):
        return None
    code = f"{secrets.randbelow(1_000_000):06d}"
    cache.set(f"otp:{phone}", {"h": _hash(phone, code), "tries": 0}, OTP_TTL)
    return code


def verify(phone, code):
    key = f"otp:{phone}"
    data = cache.get(key)
    if not data:
        return False
    if data["tries"] >= MAX_ATTEMPTS:
        cache.delete(key)
        return False
    if hmac.compare_digest(data["h"], _hash(phone, (code or "").strip())):
        cache.delete(key)
        return True
    data["tries"] += 1
    cache.set(key, data, OTP_TTL)
    return False
