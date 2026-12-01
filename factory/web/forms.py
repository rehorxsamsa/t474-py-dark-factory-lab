from typing import ClassVar

from django import forms

from web.models import Ticket


class TicketForm(forms.ModelForm[Ticket]):
    class Meta:
        model = Ticket
        fields = ("title", "description", "steps_to_reproduce", "expected_behavior")
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "steps_to_reproduce": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "expected_behavior": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }
