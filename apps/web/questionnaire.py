from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from apps.heroes.models import Hero, PlanningQuestionnaire
from apps.heroes.services import save_planning_questionnaire


class QuestionnaireForm(forms.ModelForm):
    class Meta:
        model = PlanningQuestionnaire
        fields = (
            "desired_outcome",
            "priorities",
            "available_hours",
            "schedule",
            "commitments",
            "strengths",
            "obstacles",
            "preferences",
        )
        widgets = {
            field: forms.Textarea(attrs={"rows": 3})
            for field in fields
            if field != "available_hours"
        }
        help_texts = {
            "desired_outcome": "Укажите, чего хотите добиться в ближайшие месяцы.",
            "priorities": "Назовите 1–3 задачи или результата, по которым оцените неделю.",
            "available_hours": "Укажите только время на задачи из плана.",
            "schedule": "Например, по будням после 19:00, в субботу с 10:00 до 12:00.",
            "preferences": "Например, короткие занятия по 25 минут или один длинный блок.",
        }


@login_required
@require_http_methods(["GET", "POST"])
def planning_questionnaire(request):
    hero = get_object_or_404(Hero, user=request.user)
    questionnaire = PlanningQuestionnaire.objects.filter(hero=hero).first()
    form = QuestionnaireForm(
        request.POST if request.method == "POST" else None, instance=questionnaire
    )
    if form.is_valid():
        save_planning_questionnaire(hero, form.cleaned_data)
        messages.success(request, "Ответы сохранены.")
        return redirect("web:planning-questionnaire")
    return render(request, "web/planning_questionnaire.html", {"form": form})
