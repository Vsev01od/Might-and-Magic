from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.economy.models import LedgerEntry
from apps.heroes.models import Hero, Rank
from apps.heroes.services import update_profile
from apps.planner import services as planner
from apps.planner.models import Task, WeeklyPlan
from apps.skills.models import Skill
from apps.skills.services import create_skill, rename_skill
from apps.timelog.models import ActiveTimer, TimeLog
from apps.timelog.services import log_time, start_timer


class OwnedKey(serializers.PrimaryKeyRelatedField):
    def __init__(self, model, owner="hero", **kwargs):
        self.owner = owner
        super().__init__(queryset=model.objects.all(), **kwargs)

    def get_queryset(self):
        qs = super().get_queryset()
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return qs.none()
        return qs.filter(**{self.owner + "__user": request.user})


class RankSerializer(serializers.ModelSerializer):
    class Meta:
        model = Rank
        fields = ("id", "order", "slug", "name", "min_xp", "description")


class HeroSerializer(serializers.ModelSerializer):
    rank = RankSerializer(read_only=True)

    class Meta:
        model = Hero
        fields = ("id", "name", "rank", "xp", "gold", "goal_text", "weekly_hours_goal")
        read_only_fields = ("xp", "gold")

    def update(self, instance, validated_data):
        return update_profile(instance, **validated_data)


class SkillSerializer(serializers.ModelSerializer):
    parent = OwnedKey(Skill, allow_null=True, required=False)

    class Meta:
        model = Skill
        fields = ("id", "name", "parent", "points", "is_archived")
        read_only_fields = ("points", "is_archived")
        validators = []

    def create(self, validated_data):
        return create_skill(self.context["request"].user.hero, **validated_data)

    def update(self, instance, validated_data):
        if "parent" in validated_data and validated_data["parent"] != instance.parent:
            raise serializers.ValidationError({"parent": "Родителя выбирают при создании навыка."})
        return rename_skill(
            self.context["request"].user.hero, instance, validated_data.get("name", instance.name)
        )


class SkillTreeSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="skill.pk")
    name = serializers.CharField(source="skill.name")
    is_archived = serializers.BooleanField(source="skill.is_archived")
    total = serializers.DecimalField(max_digits=16, decimal_places=4)
    children = serializers.SerializerMethodField()

    @extend_schema_field({"type": "array", "items": {"$ref": "#/components/schemas/SkillTree"}})
    def get_children(self, node):
        return SkillTreeSerializer(node.children, many=True).data


class TaskSerializer(serializers.ModelSerializer):
    plan = OwnedKey(WeeklyPlan, required=False)
    skill = OwnedKey(Skill, allow_null=True, required=False)

    class Meta:
        model = Task
        fields = (
            "id",
            "plan",
            "title",
            "estimate_minutes",
            "scheduled_on",
            "starts_at",
            "ends_at",
            "skill",
            "status",
            "done_at",
            "created_by",
        )
        read_only_fields = ("status", "done_at", "created_by")

    def create(self, validated_data):
        hero = self.context["request"].user.hero
        plan = validated_data.pop("plan", None)
        return planner.create_task(hero, plan, **validated_data)

    def update(self, instance, validated_data):
        if validated_data.pop("plan", instance.plan) != instance.plan:
            raise serializers.ValidationError({"plan": "Задача принадлежит исходному плану."})
        return planner.update_task(self.context["request"].user.hero, instance, **validated_data)


class PlanSerializer(serializers.ModelSerializer):
    tasks = serializers.SerializerMethodField()

    @extend_schema_field(TaskSerializer(many=True))
    def get_tasks(self, plan):
        return TaskSerializer(plan.tasks.filter(removed_at=None).order_by("pk"), many=True).data

    class Meta:
        model = WeeklyPlan
        fields = ("id", "week_start", "status", "created_by", "tasks")


class TimeLogSerializer(serializers.ModelSerializer):
    skill = OwnedKey(Skill)
    task = OwnedKey(Task, owner="plan__hero", allow_null=True, required=False)
    request_id = serializers.UUIDField(required=False, write_only=True)

    class Meta:
        model = TimeLog
        fields = (
            "id",
            "skill",
            "task",
            "minutes",
            "logged_on",
            "note",
            "source",
            "started_at",
            "ended_at",
            "request_id",
        )
        read_only_fields = ("source", "started_at", "ended_at")
        validators = []

    def create(self, validated_data):
        return log_time(self.context["request"].user.hero, **validated_data).log


class TimerSerializer(serializers.ModelSerializer):
    skill = OwnedKey(Skill)
    task = OwnedKey(Task, owner="plan__hero", allow_null=True, required=False)

    class Meta:
        model = ActiveTimer
        fields = ("id", "skill", "task", "started_at")
        read_only_fields = ("started_at",)

    def create(self, validated_data):
        return start_timer(self.context["request"].user.hero, **validated_data)


class StopTimerSerializer(serializers.Serializer):
    timer_id = serializers.IntegerField(min_value=1, required=False)


class LedgerSerializer(serializers.ModelSerializer):
    class Meta:
        model = LedgerEntry
        fields = (
            "id",
            "kind",
            "amount",
            "skill",
            "reason",
            "timelog",
            "task",
            "reverses",
            "goal_step",
            "created_at",
        )
