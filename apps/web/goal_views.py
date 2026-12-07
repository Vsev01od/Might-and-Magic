from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.goals import services as goals
from apps.heroes.models import Hero
from apps.planner import services
from apps.planner.models import Goal, GoalStep
from apps.skills.models import Skill
from apps.skills.services import SkillNode, skill_tree

from .activity_forms import SkillChoice


class GoalForm(forms.Form):
    title = forms.CharField(label="Название цели", max_length=160)
    description = forms.CharField(
        label="Какой результат нужен", required=False, widget=forms.Textarea(attrs={"rows": 3})
    )
    due_on = forms.DateField(
        label="Срок всего дерева",
        required=False,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    skills = forms.ModelMultipleChoiceField(
        label="Связанные навыки",
        queryset=Skill.objects.none(),
        required=False,
        help_text="Список навыков можно пополнить в профиле.",
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, hero, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["skills"].queryset = Skill.objects.filter(hero=hero).order_by("name", "pk")


class StepForm(forms.Form):
    title = forms.CharField(label="Название шага", max_length=160)
    description = forms.CharField(
        label="Подробности", required=False, widget=forms.Textarea(attrs={"rows": 3})
    )
    parent = forms.ModelChoiceField(
        label="Вложить в шаг",
        queryset=GoalStep.objects.none(),
        required=False,
        empty_label="Верхний уровень",
    )
    position = forms.IntegerField(
        label="Порядок в ветке",
        min_value=0,
        max_value=2147483647,
        initial=0,
        required=False,
        help_text="Меньшее число поднимает шаг выше.",
    )
    skill = SkillChoice(label="Навык", queryset=Skill.objects.none(), required=False)
    due_on = forms.DateField(
        label="Срок шага",
        required=False,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )

    def __init__(self, hero, goal, *args, step=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["parent"].queryset = (
            goal.steps.filter(archived_at=None)
            .exclude(pk=step.pk if step else None)
            .order_by("title", "pk")
        )
        self.fields["skill"].queryset = (
            Skill.objects.filter(hero=hero).select_related("parent__parent").order_by("name", "pk")
        )

    def clean_position(self):
        return self.cleaned_data["position"] or 0


class ScheduleForm(forms.Form):
    day = forms.DateField(
        label="День выполнения",
        initial=timezone.localdate,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    estimate_minutes = forms.IntegerField(
        label="Оценка в минутах", min_value=0, max_value=2147483647, initial=30
    )


def _hero(request):
    return get_object_or_404(Hero, user=request.user)


def _step(hero, pk):
    return get_object_or_404(
        GoalStep.objects.select_related("goal"), goal__hero=hero, pk=pk, archived_at=None
    )


def _form(request, title, form, back):
    return render(request, "web/edit_goal.html", {"title": title, "form": form, "back": back})


def _add_error(form, error):
    form.add_error(None, " ".join(error.messages))


def _skill_branch(nodes, selected):
    result = []
    for node in nodes:
        children = _skill_branch(node.children, selected)
        if children or node.skill.pk in selected:
            result.append(SkillNode(node.skill, node.total, children))
    return result


@login_required
@require_safe
def goal_list(request):
    hero = _hero(request)
    visible = Q(steps__archived_at=None)
    items = (
        Goal.objects.filter(hero=hero)
        .annotate(
            total=Count("steps", filter=visible),
            done=Count("steps", filter=visible & Q(steps__done_at__isnull=False)),
        )
        .order_by("-pk")
    )
    return render(request, "web/goals.html", {"goals": items})


@login_required
@require_safe
def goal_page(request, pk):
    hero = _hero(request)
    goal = get_object_or_404(Goal, hero=hero, pk=pk)
    rows = goals.step_tree(goal)
    related = set(goal.skills.values_list("pk", flat=True))
    return render(
        request,
        "web/goal.html",
        {
            "goal": goal,
            "rows": rows,
            "today": timezone.localdate(),
            "done": sum(bool(row.step.done_at) for row in rows),
            "nodes": _skill_branch(skill_tree(hero), related) if related else [],
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def goal_edit(request, pk=None):
    hero = _hero(request)
    goal = get_object_or_404(Goal, hero=hero, pk=pk) if pk is not None else None
    initial = (
        {
            "title": goal.title,
            "description": goal.description,
            "skills": goal.skills.all(),
            "due_on": goal.due_on,
        }
        if goal
        else {}
    )
    form = GoalForm(hero, request.POST if request.method == "POST" else None, initial=initial)
    if form.is_bound and form.is_valid():
        try:
            goal = goals.save_goal(hero, goal=goal, **form.cleaned_data)
        except ValidationError as error:
            _add_error(form, error)
        else:
            return redirect("web:goal", pk=goal.pk)
    return _form(request, "Изменить дерево" if goal else "Новое дерево задач", form, goal)


@login_required
@require_http_methods(["GET", "POST"])
def step_edit(request, goal_pk, pk=None):
    hero = _hero(request)
    goal = get_object_or_404(Goal, hero=hero, pk=goal_pk)
    step = get_object_or_404(goal.steps, pk=pk, archived_at=None) if pk is not None else None
    initial = {"parent": request.GET.get("parent")}
    if step:
        initial = {field: getattr(step, field) for field in StepForm.base_fields}
    form = StepForm(
        hero, goal, request.POST if request.method == "POST" else None, initial=initial, step=step
    )
    if form.is_bound and form.is_valid():
        try:
            step = goals.save_step(hero, goal, step=step, **form.cleaned_data)
        except ValidationError as error:
            _add_error(form, error)
        else:
            return redirect("web:goal", pk=goal.pk)
    return _form(request, "Изменить шаг" if step else "Новый шаг", form, goal)


@login_required
@require_http_methods(["GET", "POST"])
def schedule(request, pk):
    hero = _hero(request)
    step = _step(hero, pk)
    task = goals.scheduled_task(step)
    initial = (
        {
            "day": task.scheduled_on or task.plan.week_start,
            "estimate_minutes": task.estimate_minutes,
        }
        if task
        else {}
    )
    form = ScheduleForm(request.POST if request.method == "POST" else None, initial=initial)
    if form.is_bound and form.is_valid():
        try:
            goals.schedule_step(hero, step, **form.cleaned_data)
        except ValidationError as error:
            _add_error(form, error)
        else:
            messages.success(request, "Шаг добавлен в план дня и недели.")
            return redirect("web:goal", pk=step.goal_id)
    return _form(request, "Запланировать шаг", form, step.goal)


@login_required
@require_POST
def step_action(request, pk, action):
    hero = _hero(request)
    step = _step(hero, pk)
    try:
        if action in ("done", "reopen"):
            goals.set_step_done(hero, step, action == "done")
        elif action == "archive":
            goals.archive_step(hero, step)
        elif action == "unschedule":
            task = goals.scheduled_task(step)
            if task:
                services.delete_task(hero, task)
        else:
            raise Http404
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    return redirect("web:goal", pk=step.goal_id)
