from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import FoodDonation


class FoodDonationForm(forms.ModelForm):
    prepared_at = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'})
    )

    available_until = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'})
    )

    class Meta:
        model = FoodDonation
        fields = [
            'food_name',
            'category',
            'description',
            'quantity',
            'quantity_unit',
            'prepared_at',
            'available_until',
        ]

        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_quantity(self):
        quantity = self.cleaned_data.get('quantity')
        if quantity is not None and quantity <= 0:
            raise ValidationError("Quantity must be greater than zero.")
        return quantity

    def clean(self):
        cleaned_data = super().clean()
        prepared_at = cleaned_data.get('prepared_at')
        available_until = cleaned_data.get('available_until')

        if available_until and available_until <= timezone.now():
            self.add_error(
                'available_until',
                "Availability deadline must be in the future."
            )

        if prepared_at and available_until and available_until <= prepared_at:
            self.add_error(
                'available_until',
                "Availability deadline must be after the preparation time."
            )

        return cleaned_data
