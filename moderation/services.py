from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, transaction

from .models import Report


def report(user, obj, reason):
    """File a report; hide the content once it has enough open reports.
    Returns (created, hidden)."""
    ct = ContentType.objects.get_for_model(obj)
    try:
        with transaction.atomic():
            Report.objects.create(reporter=user, content_type=ct, object_id=obj.pk, reason=reason)
        created = True
    except IntegrityError:
        created = False
    open_reports = Report.objects.filter(content_type=ct, object_id=obj.pk, resolved=False).count()
    hidden = False
    if open_reports >= settings.RAAY_REPORTS_TO_HIDE and obj.status != "hidden":
        type(obj).objects.filter(pk=obj.pk).update(status="hidden")
        hidden = True
    return created, hidden
