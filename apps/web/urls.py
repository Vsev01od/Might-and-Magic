from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from . import activity_views, goal_views, planning_views, stat_views
from .chat_views import chat_page, clear_chat
from .forms import EmailLoginForm
from .questionnaire import planning_questionnaire
from .views import hero_page, home, register, status_page

app_name = "web"
urlpatterns = [
    path("chat/", chat_page, name="chat"),
    path("chat/clear/", clear_chat, name="chat-clear"),
    path("statistics/", stat_views.statistics_page, name="statistics"),
    path("goals/", goal_views.goal_list, name="goals"),
    path("goals/new/", goal_views.goal_edit, name="goal-new"),
    path("goals/<int:pk>/", goal_views.goal_page, name="goal"),
    path("goals/<int:pk>/edit/", goal_views.goal_edit, name="goal-edit"),
    path("goals/<int:goal_pk>/steps/new/", goal_views.step_edit, name="step-new"),
    path("goals/<int:goal_pk>/steps/<int:pk>/edit/", goal_views.step_edit, name="step-edit"),
    path("steps/<int:pk>/schedule/", goal_views.schedule, name="step-schedule"),
    path("steps/<int:pk>/<slug:action>/", goal_views.step_action, name="step-action"),
    path("day/", planning_views.day_page, name="day"),
    path("plan/", planning_views.plan_page, name="plan"),
    path("tasks/<int:pk>/edit/", planning_views.task_edit, name="task-edit"),
    path("tasks/<int:pk>/<slug:action>/", planning_views.task_action, name="task-action"),
    path("profile/", planning_views.profile_page, name="profile"),
    path("profile/questionnaire/", planning_questionnaire, name="planning-questionnaire"),
    path("history/", planning_views.history_page, name="history"),
    path("", home, name="home"),
    path("health/", status_page, name="status"),
    path("register/", register, name="register"),
    path(
        "login/",
        LoginView.as_view(
            authentication_form=EmailLoginForm,
            template_name="web/login.html",
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("hero/", hero_page, name="hero"),
    path("skills/", activity_views.skills_page, name="skills"),
    path("skills/<int:pk>/<slug:action>/", activity_views.change_skill, name="skill-action"),
    path("time/", activity_views.time_page, name="time"),
    path("time/<int:pk>/cancel/", activity_views.remove_log, name="remove-log"),
    path("timer/<int:pk>/<slug:action>/", activity_views.finish_timer, name="finish-timer"),
]
