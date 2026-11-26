"""Bhashini (ULCA / Dhruva) client for phase-2 multi-language.

- Hinglish <-> Hindi: transliteration (same language, different script)
- anything else: translation (Hinglish is first transliterated to Hindi)
"""
import requests
from django.conf import settings


class BhashiniError(Exception):
    pass


def _pipeline(task, source, src_lang, tgt_lang, service_id):
    if not settings.BHASHINI_API_KEY:
        raise BhashiniError("BHASHINI_API_KEY not configured")
    body = {
        "pipelineTasks": [{
            "taskType": task,
            "config": {"language": {"sourceLanguage": src_lang, "targetLanguage": tgt_lang},
                       "serviceId": service_id},
        }],
        "inputData": {"input": [{"source": source}]},
    }
    try:
        resp = requests.post(settings.BHASHINI_INFERENCE_URL, json=body,
                             headers={"Authorization": settings.BHASHINI_API_KEY}, timeout=15)
        resp.raise_for_status()
        return resp.json()["pipelineResponse"][0]["output"][0]["target"]
    except (requests.RequestException, KeyError, IndexError, ValueError) as e:
        raise BhashiniError(str(e)) from e


def transliterate(text, to_script_lang="hi"):
    # Bhashini transliteration: en (Latin) -> hi (Devanagari), or reverse.
    src, tgt = ("en", "hi") if to_script_lang == "hi" else ("hi", "en")
    return _pipeline("transliteration", text, src, tgt, settings.BHASHINI_TRANSLITERATION_SERVICE_ID)


def translate(text, src, tgt):
    return _pipeline("translation", text, src, tgt, settings.BHASHINI_TRANSLATION_SERVICE_ID)


def convert(text, src_lang, tgt_lang):
    if src_lang == tgt_lang:
        return text
    if src_lang == "hinglish" and tgt_lang == "hi":
        return transliterate(text, "hi")
    if src_lang == "hi" and tgt_lang == "hinglish":
        return transliterate(text, "en")
    if src_lang == "hinglish":
        text, src_lang = transliterate(text, "hi"), "hi"
    if tgt_lang == "hinglish":
        return transliterate(translate(text, src_lang, "hi"), "en")
    return translate(text, src_lang, tgt_lang)
