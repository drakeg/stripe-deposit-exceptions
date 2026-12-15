from django import forms
from .models import Client

DATE_FORMATS = [
    ("%Y-%m-%d", "YYYY-MM-DD"),
    ("%m/%d/%Y", "MM/DD/YYYY"),
    ("%m/%d/%y", "MM/DD/YY"),
    ("%d/%m/%Y", "DD/MM/YYYY"),
    ("%Y/%m/%d", "YYYY/MM/DD"),
]
STRIPE_FORMATS = [
    ("%Y-%m-%d %H:%M:%S", "YYYY-MM-DD HH:MM:SS"),
    ("%Y-%m-%d", "YYYY-MM-DD"),
]

class ClientConfigurationForm(forms.ModelForm):
    firm_name = forms.CharField(max_length=160, required=False, help_text="Report heading; defaults to the client name.")
    accent_color = forms.RegexField(regex=r"^#[0-9a-fA-F]{6}$", initial="#245467", max_length=7)
    bank_date = forms.CharField(max_length=200, initial="Date", label="Bank date column")
    bank_amount = forms.CharField(max_length=200, initial="Amount", label="Bank amount column")
    bank_description = forms.CharField(max_length=200, initial="Description", label="Bank description column")
    bank_id = forms.CharField(max_length=200, required=False, label="Bank transaction ID column", help_text="Leave blank if the export has no unique transaction ID.")
    bank_date_format = forms.ChoiceField(choices=DATE_FORMATS, initial="%Y-%m-%d")
    stripe_date_format = forms.ChoiceField(choices=STRIPE_FORMATS, initial="%Y-%m-%d %H:%M:%S")
    bank_credit_sign = forms.TypedChoiceField(choices=[(1,"Positive amounts are deposits"),(-1,"Negative amounts are deposits")], coerce=int, initial=1)
    days_before = forms.IntegerField(min_value=0,max_value=31,initial=0)
    days_after = forms.IntegerField(min_value=0,max_value=31,initial=5)
    post_close_days = forms.IntegerField(min_value=0,max_value=31,initial=5)

    class Meta:
        model = Client
        fields = ("name","members")

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        config = self.instance.configuration or {}
        self.original_config = dict(config)
        for key in ("firm_name","accent_color","bank_date_format","stripe_date_format","bank_credit_sign","days_before","days_after","post_close_days"):
            if key in config:
                self.initial[key] = config[key]
        for key in ("date","amount","description","id"):
            if key in config.get("bank_columns",{}):
                self.initial["bank_"+key] = config["bank_columns"][key]
        for key in ("bank_date_format","stripe_date_format"):
            existing = config.get(key)
            if isinstance(existing,str) and existing not in dict(self.fields[key].choices):
                self.fields[key].choices = [*self.fields[key].choices,(existing,"Existing format: "+existing)]

    def clean(self):
        data = super().clean()
        mapping = {k:data.get("bank_"+k) for k in ("date","amount","description","id")}
        mapping = {k:v for k,v in mapping.items() if v}
        if len(set(mapping.values())) != len(mapping):
            raise forms.ValidationError("Bank column names must be distinct.")
        return data

    def save(self,commit=True):
        client = super().save(commit=False)
        d = self.cleaned_data
        config = dict(self.original_config)
        config.update({k:d[k] for k in ("accent_color","bank_date_format","stripe_date_format","bank_credit_sign","days_before","days_after","post_close_days")})
        config.update(currency="USD", stripe_timezone="UTC", firm_name=d["firm_name"] or d["name"])
        config["bank_columns"] = {k:d["bank_"+k] for k in ("date","amount","description","id") if d["bank_"+k]}
        client.configuration = config
        if commit:
            client.save()
            self.save_m2m()
        return client

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

class InitialOwnerForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")
