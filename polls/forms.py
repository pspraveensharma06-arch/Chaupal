import io
from datetime import timedelta

from django import forms
from django.core.files.base import ContentFile
from PIL import Image, ImageOps

from accounts.models import LANGUAGES
from moderation.models import SiteConfig
from moderation.profanity import contains_profanity

from .models import Topic

PROFANE = "Is mein apshabd hain. Kripya bhasha saaf rakhein."
MAX_IMAGE_BYTES = 4 * 1024 * 1024
DURATIONS = [("24h", "24 ghante"), ("7d", "7 din"), ("30d", "30 din"), ("open", "Hamesha khula")]
DURATION_DELTA = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "30d": timedelta(days=30)}


def shrink_image(f, max_w=1200):
    """Resize big uploads to max 1200px wide JPEG so feeds stay fast."""
    img = Image.open(f)
    img = ImageOps.exif_transpose(img).convert("RGB")
    if img.width > max_w:
        img = img.resize((max_w, round(img.height * max_w / img.width)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82, optimize=True)
    return ContentFile(buf.getvalue(), name="sawaal.jpg")


class AskForm(forms.Form):
    question = forms.CharField(label="Aapka sawaal", max_length=150,
                               widget=forms.Textarea(attrs={"rows": 3, "maxlength": 150}))
    option1 = forms.CharField(label="Option 1", max_length=80)
    option2 = forms.CharField(label="Option 2", max_length=80)
    option3 = forms.CharField(label="Option 3 (optional)", max_length=80, required=False)
    option4 = forms.CharField(label="Option 4 (optional)", max_length=80, required=False)
    topic = forms.ModelChoiceField(label="Topic", queryset=Topic.objects.all(), empty_label="Topic chunein")
    city = forms.CharField(label="Shehar (optional)", max_length=60, required=False,
                           widget=forms.TextInput(attrs={"list": "city-list"}))
    lang = forms.ChoiceField(label="Bhasha", choices=LANGUAGES, initial="hinglish")
    image = forms.ImageField(label="Photo (optional)", required=False)
    duration = forms.ChoiceField(label="Avadhi", choices=DURATIONS, initial="7d", required=False)
    allow_comments = forms.BooleanField(label="Comments ki anumati dein", required=False, initial=True)

    def clean_duration(self):
        return self.cleaned_data.get("duration") or "7d"

    def clean_image(self):
        img = self.cleaned_data.get("image")
        if img and img.size > MAX_IMAGE_BYTES:
            raise forms.ValidationError("Photo 4 MB se chhoti honi chahiye.")
        return img

    def clean_question(self):
        q = " ".join(self.cleaned_data["question"].split())
        if len(q) < 10:
            raise forms.ValidationError("Sawaal thoda lamba likhein (kam se kam 10 akshar).")
        if contains_profanity(q):
            raise forms.ValidationError(PROFANE)
        return q

    def clean_topic(self):
        topic = self.cleaned_data["topic"]
        if topic.is_election and SiteConfig.get().election_polls_disabled:
            raise forms.ValidationError(
                "Chunav ke dauraan Rajneeti mein naye sawaal abhi band hain.")
        return topic

    def clean(self):
        data = super().clean()
        opts = [" ".join((data.get(f"option{i}") or "").split()) for i in range(1, 5)]
        opts = [o for o in opts if o]
        if len(opts) < 2:
            raise forms.ValidationError("Kam se kam 2 option chahiye.")
        if len({o.lower() for o in opts}) != len(opts):
            raise forms.ValidationError("Sab options alag hone chahiye.")
        if any(contains_profanity(o) for o in opts):
            raise forms.ValidationError(PROFANE)
        data["options"] = opts
        return data
