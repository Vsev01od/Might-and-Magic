from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.generics import GenericAPIView, ListAPIView, RetrieveUpdateAPIView
from rest_framework.response import Response

from apps.economy.models import LedgerEntry
from apps.heroes.models import Hero, Rank
from apps.planner import services as planner
from apps.planner.models import Task, WeeklyPlan
from apps.skills.models import Skill
from apps.skills.services import archive_skill, delete_skill, skill_tree
from apps.timelog.models import TimeLog
from apps.timelog.services import delete_time_log, stop_timer

from .serializers import (
    HeroSerializer,
    LedgerSerializer,
    PlanSerializer,
    RankSerializer,
    SkillSerializer,
    SkillTreeSerializer,
    StopTimerSerializer,
    TaskSerializer,
    TimeLogSerializer,
    TimerSerializer,
)


class HeroScope:
    owner = "hero"

    @property
    def hero(self):
        return get_object_or_404(Hero, user=self.request.user)

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        return qs.filter(**{self.owner: self.hero})


class MeView(RetrieveUpdateAPIView):
    queryset = Hero.objects.all()
    serializer_class = HeroSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return get_object_or_404(Hero.objects.select_related("rank"), user=self.request.user)


class RankList(ListAPIView):
    queryset = Rank.objects.all()
    serializer_class = RankSerializer


class Skills(HeroScope, viewsets.ModelViewSet):
    queryset = Skill.objects.order_by("pk")
    serializer_class = SkillSerializer

    def perform_destroy(self, instance):
        delete_skill(self.hero, instance)

    @extend_schema(responses=SkillTreeSerializer(many=True))
    @action(detail=False)
    def tree(self, request):
        return Response(SkillTreeSerializer(skill_tree(self.hero), many=True).data)

    @extend_schema(request=None, responses=SkillSerializer)
    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        skill = self.get_object()
        archive_skill(self.hero, skill)
        skill.refresh_from_db()
        return Response(self.get_serializer(skill).data)


class TimeLogs(
    HeroScope,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    queryset = TimeLog.objects.filter(cancelled_at=None).order_by("-logged_on", "-pk")
    serializer_class = TimeLogSerializer

    def perform_destroy(self, instance):
        delete_time_log(self.hero, instance)


class StartTimer(GenericAPIView):
    serializer_class = TimerSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=201)


class StopTimer(GenericAPIView):
    serializer_class = StopTimerSerializer

    @extend_schema(responses=TimeLogSerializer)
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = stop_timer(get_object_or_404(Hero, user=request.user), **serializer.validated_data)
        return Response(TimeLogSerializer(result.log).data)


class CurrentPlan(GenericAPIView):
    serializer_class = PlanSerializer

    def get(self, request):
        plan = get_object_or_404(
            WeeklyPlan, hero__user=request.user, week_start=planner.week_start()
        )
        return Response(self.get_serializer(plan).data)

    @extend_schema(request=None, responses=PlanSerializer)
    def post(self, request):
        plan = planner.create_plan(get_object_or_404(Hero, user=request.user))
        return Response(self.get_serializer(plan).data)


class Tasks(HeroScope, viewsets.ModelViewSet):
    owner = "plan__hero"
    queryset = Task.objects.filter(removed_at=None).order_by("pk")
    serializer_class = TaskSerializer

    def perform_destroy(self, instance):
        planner.delete_task(self.hero, instance)

    @extend_schema(request=None, responses=TaskSerializer)
    @action(detail=True, methods=["post"])
    def done(self, request, pk=None):
        return Response(
            self.get_serializer(planner.complete_task(self.hero, self.get_object())).data
        )

    @extend_schema(request=None, responses=TaskSerializer)
    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        return Response(self.get_serializer(planner.reopen_task(self.hero, self.get_object())).data)


class LedgerList(HeroScope, ListAPIView):
    queryset = LedgerEntry.objects.order_by("-pk")
    serializer_class = LedgerSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        kind = self.request.query_params.get("kind")
        return qs.filter(kind=kind) if kind else qs
