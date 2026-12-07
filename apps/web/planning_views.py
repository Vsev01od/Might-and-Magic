from datetime import date, timedelta

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import F
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.economy.models import LedgerEntry
from apps.heroes.models import Hero
from apps.heroes.services import update_profile
from apps.planner import services
from apps.planner.models import Task, WeeklyPlan
from apps.skills.models import Skill
from apps.skills.services import skill_tree

from .activity_forms import SkillChoice, available_skills


class TaskForm(forms.Form):
    title = forms.CharField(label="Название задачи", max_length=160)
    starts_at = forms.TimeField(
        label="Начало",
        required=False,
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
    )
    ends_at = forms.TimeField(
        label="Конец",
        required=False,
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
    )
    estimate_minutes = forms.IntegerField(
        label="Минут без интервала",
        min_value=0,
        max_value=2147483647,
        required=False,
        help_text="Если указаны начало и конец, длительность посчитается автоматически.",
    )
    skill = SkillChoice(label="Навык", queryset=Skill.objects.none(), required=False)
    scheduled_on = forms.DateField(
        label="День выполнения",
        required=False,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        help_text="Оставьте пустым, если задача относится ко всей неделе.",
    )

    def __init__(self, hero, *args, task=None, include_date=True, **kwargs):
        super().__init__(*args, **kwargs)
        choices = available_skills(hero)
        if task and task.skill_id:
            choices = choices | Skill.objects.filter(hero=hero, pk=task.skill_id)
        self.fields["skill"].queryset = choices
        if not include_date:
            self.fields.pop("scheduled_on")
        self.order_fields(
            ["title", "skill", "scheduled_on", "starts_at", "ends_at", "estimate_minutes"]
        )

    def clean_estimate_minutes(self):
        return self.cleaned_data["estimate_minutes"] or 0


class ProfileForm(forms.Form):
    name = forms.CharField(label="Имя героя", max_length=60)
    goal_text = forms.CharField(label="Цель", required=False, widget=forms.Textarea)
    weekly_hours_goal = forms.IntegerField(label="Часов в неделю", min_value=0, max_value=32767)


def plan_url(monday):
    return reverse("web:plan") + "?week=" + monday.isoformat()


def day_url(day):
    return reverse("web:day") + "?date=" + day.isoformat()


def date_offset(day, days):
    try:
        return day + timedelta(days=days)
    except OverflowError:
        return None


def _week_cards(monday, tasks, today):
    cards = {
        day: {"day": day, "url": day_url(day), "today": day == today, "tasks": []}
        for offset in range(7)
        if (day := date_offset(monday, offset))
    }
    backlog = []
    for task in tasks:
        if task.scheduled_on in cards:
            cards[task.scheduled_on]["tasks"].append(task)
        else:
            backlog.append(task)
    return cards.values(), backlog


def return_to_plan(request, task):
    if request.GET.get("from") == "home":
        return reverse("web:hero")
    if request.GET.get("from") == "day" and task.scheduled_on:
        return day_url(task.scheduled_on)
    return plan_url(task.plan.week_start)


@login_required
@require_http_methods(["GET", "POST"])
def day_page(request):
    hero = get_object_or_404(Hero, user=request.user)
    try:
        raw = request.GET.get("date")
        day = date.fromisoformat(raw) if raw else timezone.localdate()
    except ValueError as error:
        raise Http404 from error
    form = TaskForm(hero, request.POST if request.method == "POST" else None, include_date=False)
    if form.is_bound and form.is_valid():
        try:
            services.create_task(hero, None, scheduled_on=day, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            return redirect(day_url(day))
    tasks = list(services.daily_tasks(hero, day))
    previous, following = date_offset(day, -1), date_offset(day, 1)
    return render(
        request,
        "web/day.html",
        {
            "day": day,
            "previous": day_url(previous) if previous else None,
            "following": day_url(following) if following else None,
            "week_url": plan_url(services.week_start(day)),
            "tasks": tasks,
            "pending": [task for task in tasks if not task.done_at],
            "completed": [task for task in tasks if task.done_at],
            "minutes": sum(task.estimate_minutes for task in tasks),
            "task_points": settings.TASK_DONE_SKILL_POINTS,
            "form": form,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def plan_page(request):
    hero = get_object_or_404(Hero, user=request.user)
    try:
        week = request.GET.get("week")
        monday = services.week_start(date.fromisoformat(week) if week else None)
    except ValueError as error:
        raise Http404 from error
    plan = WeeklyPlan.objects.filter(hero=hero, week_start=monday).first()
    action = request.POST.get("action")
    form = TaskForm(hero, request.POST if action == "add" else None)
    if request.method == "POST":
        if action == "create":
            services.create_plan(hero, monday)
            return redirect(plan_url(monday))
        if action == "approve":
            if not plan:
                raise Http404
            services.approve_plan(hero, plan)
            return redirect(plan_url(monday))
        if action != "add":
            raise Http404
        if form.is_valid():
            try:
                task = services.create_task(hero, plan, week_of=monday, **form.cleaned_data)
            except ValidationError as error:
                form.add_error(None, " ".join(error.messages))
            else:
                return redirect(plan_url(task.plan.week_start))
    tasks = (
        list(
            plan.tasks.filter(removed_at=None)
            .select_related("skill", "goal_step__goal")
            .order_by("scheduled_on", F("starts_at").asc(nulls_last=True), "pk")
        )
        if plan
        else []
    )
    cards, backlog = _week_cards(monday, tasks, timezone.localdate())
    return render(
        request,
        "web/plan.html",
        {
            "plan": plan,
            "cards": cards,
            "backlog": backlog,
            "form": form,
            "monday": monday,
            "sunday": date_offset(monday, 6),
            "previous": plan_url(previous) if (previous := date_offset(monday, -7)) else None,
            "following": plan_url(following) if (following := date_offset(monday, 7)) else None,
            "minutes": sum(t.estimate_minutes for t in tasks),
            "limit": hero.weekly_hours_goal * 60,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def task_edit(request, pk):
    hero = get_object_or_404(Hero, user=request.user)
    task = get_object_or_404(Task, plan__hero=hero, pk=pk, removed_at=None)
    form = TaskForm(
        hero,
        request.POST if request.method == "POST" else None,
        task=task,
        initial={
            "title": task.title,
            "skill": task.skill_id,
            "estimate_minutes": task.estimate_minutes,
            "scheduled_on": task.scheduled_on,
            "starts_at": task.starts_at,
            "ends_at": task.ends_at,
        },
    )
    if form.is_bound and form.is_valid():
        try:
            task = services.update_task(hero, task, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            return redirect(return_to_plan(request, task))
    return render(
        request,
        "web/edit.html",
        {
            "title": "Изменить задачу",
            "form": form,
            "back_url": return_to_plan(request, task),
        },
    )


@login_required
@require_POST
def task_action(request, pk, action):
    hero = get_object_or_404(Hero, user=request.user)
    task = get_object_or_404(Task, plan__hero=hero, pk=pk, removed_at=None)
    actions = {
        "done": services.complete_task,
        "reopen": services.reopen_task,
        "delete": services.delete_task,
    }
    if action not in actions:
        raise Http404
    try:
        actions[action](hero, task)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        feedback = {
            "done": "Задача выполнена.",
            "reopen": "Задача возвращена в работу.",
            "delete": "Задача убрана из плана.",
        }
        messages.success(request, feedback[action])
    return redirect(return_to_plan(request, task))


@login_required
@require_http_methods(["GET", "POST"])
def profile_page(request):
    hero = get_object_or_404(Hero, user=request.user)
    form = ProfileForm(
        request.POST if request.method == "POST" else None,
        initial={field: getattr(hero, field) for field in ProfileForm.base_fields},
    )
    if form.is_bound and form.is_valid():
        update_profile(hero, **form.cleaned_data)
        messages.success(request, "Профиль сохранён.")
        return redirect("web:profile")
    return render(
        request, "web/profile.html", {"hero": hero, "form": form, "nodes": skill_tree(hero)}
    )


@login_required
@require_safe
def history_page(request):
    hero = get_object_or_404(Hero, user=request.user)
    entries = (
        LedgerEntry.objects.filter(hero=hero)
        .select_related("timelog__skill", "task", "goal_step", "skill")
        .order_by("-pk")
    )
    kind = request.GET.get("kind", "")
    if kind:
        entries = entries.filter(kind=kind)
    return render(
        request,
        "web/history.html",
        {
            "page": Paginator(entries, 30).get_page(request.GET.get("page")),
            "kinds": LedgerEntry.Kind.choices,
            "kind": kind,
        },
    )
