import uuid

from django import forms
from django.conf import settings
from django.utils import timezone

from apps.planner.models import Task
from apps.skills.models import Skill


class SkillChoice(forms.ModelChoiceField):
    def label_from_instance(self, skill):
        names = [skill.name]
        while skill.parent_id:
            skill = skill.parent
            names.append(skill.name)
        return " / ".join(reversed(names))


def available_skills(hero):
    return (
        Skill.objects.filter(hero=hero, is_archived=False)
        .select_related("parent__parent")
        .order_by("name", "pk")
    )


class NewSkillForm(forms.Form):
    name = forms.CharField(label="Название", max_length=60)
    color = forms.ChoiceField(
        label="Цвет в календаре",
        choices=[("", "Автоматически"), *Skill.Color.choices],
        required=False,
    )
    parent = SkillChoice(
        label="Родительский навык",
        queryset=Skill.objects.none(),
        required=False,
        empty_label="Верхний уровень",
    )

    def __init__(self, hero, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["parent"].queryset = available_skills(hero).filter(parent__parent=None)


class TimerForm(forms.Form):
    skill = SkillChoice(label="Навык", queryset=Skill.objects.none())
    task = forms.ModelChoiceField(label="Задача", queryset=Task.objects.none(), required=False)

    def __init__(self, hero, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["skill"].queryset = available_skills(hero)
        self.fields["task"].queryset = Task.objects.filter(
            plan__hero=hero, removed_at=None
        ).order_by("-plan__week_start", "title")


class LogForm(TimerForm):
    minutes = forms.DecimalField(label="Минуты", min_value=0, decimal_places=2)
    logged_on = forms.DateField(
        label="Дата",
        initial=timezone.localdate,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    note = forms.CharField(label="Заметка", required=False)
    request_id = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)

    def __init__(self, hero, *args, **kwargs):
        super().__init__(hero, *args, **kwargs)
        self.fields["minutes"].widget.attrs.update(min="0.01", max=settings.MAX_MINUTES_PER_ENTRY)
