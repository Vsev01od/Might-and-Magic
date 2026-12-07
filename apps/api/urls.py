from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("skills", views.Skills, basename="skill")
router.register("timelogs", views.TimeLogs, basename="timelog")
router.register("tasks", views.Tasks, basename="task")
urlpatterns = [
    path("me", views.MeView.as_view()),
    path("ranks", views.RankList.as_view()),
    path("timer/start", views.StartTimer.as_view()),
    path("timer/stop", views.StopTimer.as_view()),
    path("plans/current", views.CurrentPlan.as_view()),
    path("ledger", views.LedgerList.as_view()),
    *router.urls,
]
