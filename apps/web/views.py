from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.services import register_hero
from apps.heroes.models import Hero

from .dashboard import dashboard, hourly_rates
from .forms import RegisterForm
from .health import database_available


@require_safe
@never_cache
def home(request):
    if request.user.is_authenticated:
        return redirect("web:hero")
    return render(request, "web/home.html", {"rates": hourly_rates()})


@require_safe
@never_cache
def status_page(request):
    available = database_available()
    return render(
        request,
        "web/status.html",
        {"database_ok": available},
        status=200 if available else 503,
    )


@sensitive_post_parameters("password")
@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("web:hero")
    form = RegisterForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            user = register_hero(**form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            login(request, user)
            return redirect("web:hero")
    return render(request, "web/register.html", {"form": form})


@login_required
@require_safe
def hero_page(request):
    hero = get_object_or_404(Hero.objects.select_related("rank"), user=request.user)
    return render(request, "web/hero.html", dashboard(hero))
