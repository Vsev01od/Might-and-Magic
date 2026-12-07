from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from apps.heroes.models import Hero
from apps.planner.models import Task
from apps.skills.models import Skill
from apps.skills.services import archive_skill, create_skill, delete_skill, rename_skill, skill_tree
from apps.timelog.models import ActiveTimer, TimeLog
from apps.timelog.services import cancel_timer, delete_time_log, log_time, start_timer, stop_timer

from .activity_forms import LogForm, NewSkillForm, TimerForm, available_skills
from .dashboard import hourly_rates


@login_required
@require_http_methods(["GET", "POST"])
def skills_page(request):
    hero = get_object_or_404(Hero, user=request.user)
    form = NewSkillForm(hero, request.POST if request.method == "POST" else None)
    if form.is_bound and form.is_valid():
        try:
            create_skill(hero, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Навык добавлен. Теперь по нему можно записать занятие.")
            return redirect("web:skills")
    return render(
        request,
        "web/skills.html",
        {
            "form": form,
            "nodes": skill_tree(hero),
            "colors": Skill.Color.choices,
        },
    )


@login_required
@require_POST
def change_skill(request, pk, action):
    hero = get_object_or_404(Hero, user=request.user)
    skill = get_object_or_404(Skill, hero=hero, pk=pk)
    try:
        if action == "rename":
            rename_skill(hero, skill, request.POST.get("name", ""), color=request.POST.get("color"))
        elif action == "archive":
            archive_skill(hero, skill)
        elif action == "delete":
            delete_skill(hero, skill)
        else:
            raise Http404
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    return redirect("web:skills")


@login_required
@require_http_methods(["GET", "POST"])
def time_page(request):
    hero = get_object_or_404(Hero, user=request.user)
    action = request.POST.get("action") if request.method == "POST" else None
    if request.method == "POST" and action not in ("log", "start"):
        raise Http404
    initial = {}
    task_id = request.GET.get("task", "")
    if task_id.isascii() and task_id.isdecimal() and len(task_id) <= 18:
        task = (
            Task.objects.filter(plan__hero=hero, removed_at=None, pk=int(task_id))
            .select_related("skill")
            .first()
        )
        if task:
            initial["task"] = task.pk
            if task.skill and not task.skill.is_archived:
                initial["skill"] = task.skill_id
    form = LogForm(hero, request.POST if action == "log" else None, initial=initial)
    timer_form = TimerForm(
        hero, request.POST if action == "start" else None, initial=initial, auto_id="timer_%s"
    )
    if action:
        submitted = form if action == "log" else timer_form
        if submitted.is_valid():
            try:
                if action == "start":
                    start_timer(hero, **submitted.cleaned_data)
                    messages.success(request, "Таймер запущен.")
                else:
                    result = log_time(hero, **submitted.cleaned_data)
                    messages.success(request, "Занятие сохранено. Начисления появились в истории.")
                    if result.rank_changed:
                        messages.success(request, "Ранг героя изменился.")
            except ValidationError as error:
                submitted.add_error(None, error)
            else:
                return redirect("web:time")
    return render(
        request,
        "web/time.html",
        {
            "form": form,
            "timer_form": timer_form,
            "hero": hero,
            "has_skills": available_skills(hero).exists(),
            "rates": hourly_rates(),
            "timer": ActiveTimer.objects.filter(hero=hero).select_related("skill").first(),
            "logs": TimeLog.objects.filter(hero=hero, cancelled_at=None)
            .select_related("skill", "task")
            .order_by("-logged_on", "-pk")[:30],
        },
    )


@login_required
@require_POST
def finish_timer(request, pk, action):
    hero = get_object_or_404(Hero, user=request.user)
    try:
        if action == "stop":
            result = stop_timer(hero, timer_id=pk)
            messages.success(request, "Занятие сохранено. Начисления появились в истории.")
            if result.rank_changed:
                messages.success(request, "Ранг героя изменился.")
        elif action == "cancel":
            cancel_timer(hero, timer_id=pk)
            messages.success(request, "Таймер сброшен. Занятие не записано.")
        else:
            raise Http404
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    return redirect("web:time")


@login_required
@require_POST
def remove_log(request, pk):
    hero = get_object_or_404(Hero, user=request.user)
    log = get_object_or_404(TimeLog, hero=hero, pk=pk)
    if delete_time_log(hero, log):
        messages.success(request, "После отмены ранг героя изменился.")
    return redirect("web:time")
