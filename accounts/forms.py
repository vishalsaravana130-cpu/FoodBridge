from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError

from organizations.models import Organization


class OrganizationRegistrationForm(UserCreationForm):

    organization_name = forms.CharField(max_length=200)
    organization_type = forms.ChoiceField(
        choices=Organization.OrganizationType.choices
    )

    recipient_category = forms.ChoiceField(
        choices=[("", "---------")] + list(Organization.RecipientCategory.choices),
        required=False,
    )

    registration_number = forms.CharField(max_length=100)
    email = forms.EmailField()
    phone = forms.CharField(max_length=15)
    address = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}))
    city = forms.CharField(max_length=100)
    state = forms.CharField(max_length=100)
    pincode = forms.CharField(max_length=10)

    class Meta:
        model = User
        fields = (
            "username",
            "email",
            "password1",
            "password2",
        )

    def clean_registration_number(self):
        reg_number = self.cleaned_data.get("registration_number", "").strip()
        if Organization.objects.filter(registration_number__iexact=reg_number).exists():
            raise ValidationError(
                "An organization with this registration number is already registered."
            )
        return reg_number

    def clean(self):
        cleaned_data = super().clean()
        org_type = cleaned_data.get("organization_type")
        recipient_category = cleaned_data.get("recipient_category")

        if org_type == Organization.OrganizationType.RECIPIENT and not recipient_category:
            self.add_error(
                "recipient_category",
                "Please select a recipient category for Recipient Organizations.",
            )
        elif org_type == Organization.OrganizationType.NGO:
            cleaned_data["recipient_category"] = ""

        return cleaned_data
