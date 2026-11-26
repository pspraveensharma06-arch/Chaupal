"""Display-language lookup. Returns the cached translation if present; otherwise queues
a Celery task (only when Bhashini is configured) and shows the original meanwhile."""
from django.conf import settings
from django.contrib.contenttypes.models import ContentType

from .models import Translation


def viewer_lang(request):
    if request.user.is_authenticated:
        return request.user.lang
    return request.session.get("lang", "hinglish")


def translated(obj, field, lang):
    original = getattr(obj, field)
    src = getattr(obj, "lang", "hinglish")
    if not lang or lang == src:
        return {"text": original, "original": original, "is_translated": False}
    ct = ContentType.objects.get_for_model(obj)
    t = Translation.objects.filter(content_type=ct, object_id=obj.pk, field=field, lang=lang).first()
    if t:
        return {"text": t.text, "original": original, "is_translated": True}
    if settings.BHASHINI_API_KEY:
        from .tasks import translate_object

        translate_object.delay(ct.id, obj.pk, field, lang)
    return {"text": original, "original": original, "is_translated": False}
