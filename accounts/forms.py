from django import forms

from moderation.profanity import contains_profanity

from .models import AGE_GROUPS, AREAS, CITIES, LANGUAGES, User


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(label="Aapka naam", max_length=60)
    city = forms.CharField(label="Aapka shehar ya zila", max_length=60,
                           widget=forms.TextInput(attrs={"list": "city-list", "autocomplete": "address-level2"}))
    area = forms.ChoiceField(label="Aap kahan rehte hain?", choices=AREAS, widget=forms.RadioSelect)
    age_group = forms.ChoiceField(label="Umar", choices=AGE_GROUPS, widget=forms.RadioSelect)
    lang = forms.ChoiceField(label="Pasandida bhasha", choices=LANGUAGES)

    class Meta:
        model = User
        fields = ["first_name", "city", "area", "age_group", "lang"]

    def clean_first_name(self):
        name = self.cleaned_data["first_name"].strip()
        if contains_profanity(name):
            raise forms.ValidationError("Kripya saaf-suthra naam rakhein.")
        return name

    def clean_city(self):
        city = self.cleaned_data["city"].strip()
        for known in CITIES:
            if known.lower() == city.lower():
                return known
        return city.title()
