from django import forms
from django.contrib.auth.forms import AuthenticationForm

from apps.heroes.models import Hero


class RegisterForm(forms.Form):
    email = forms.EmailField(
        label="Электронная почта", widget=forms.EmailInput(attrs={"autocomplete": "email"})
    )
    hero_name = Hero._meta.get_field("name").formfield()
    password = forms.CharField(
        label="Пароль",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Минимум 8 символов. Выберите пароль, который сложно угадать.",
    )


class EmailLoginForm(AuthenticationForm):
    username = forms.EmailField(
        label="Электронная почта", widget=forms.EmailInput(attrs={"autocomplete": "username"})
    )
