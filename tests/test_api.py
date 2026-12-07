from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.services import register_hero
from apps.economy.models import LedgerEntry
from apps.timelog.models import ActiveTimer

pytestmark = pytest.mark.django_db
BASE = "/api/v1/"


@pytest.fixture
def client_api():
    user = register_hero(email="api@example.org", password="West-tower-321", hero_name="Герой")
    client = APIClient()
    client.force_login(user)
    return client


def test_api_flow_and_errors(client_api):
    api = client_api
    assert api.get(BASE + "me").data["name"] == "Герой"
    assert api.patch(BASE + "me", {"name": "Эльф"}, format="json").data["name"] == "Эльф"
    assert len(api.get(BASE + "ranks").data) == 10
    skill = api.post(BASE + "skills", {"name": "Python"}, format="json").data["id"]
    task = api.post(
        BASE + "tasks", {"title": "Урок", "estimate_minutes": 30, "skill": skill}, format="json"
    ).data["id"]
    assert api.get(BASE + "plans/current").status_code == 200
    assert (
        api.patch(BASE + f"tasks/{task}", {"title": "Практика"}, format="json").data["title"]
        == "Практика"
    )
    payload = {
        "skill": skill,
        "task": task,
        "minutes": "60",
        "logged_on": timezone.localdate().isoformat(),
    }
    log = api.post(BASE + "timelogs", payload, format="json")
    assert log.status_code == 201 and log.data["task"] == task
    assert len(api.get(BASE + "skills/tree").data) == 1
    assert api.post(BASE + f"tasks/{task}/done").data["status"] == "done"
    assert api.post(BASE + f"tasks/{task}/done").data["status"] == "done"
    assert len(api.get(BASE + "ledger?kind=gold").data) == 2
    assert api.post(BASE + f"tasks/{task}/reopen").data["status"] == "todo"
    error = api.post(BASE + "timelogs", {**payload, "minutes": "481"}, format="json")
    assert error.status_code == 400
    assert set(error.data) == {"code", "message", "fields"}
    assert api.delete(BASE + f"timelogs/{log.data['id']}").status_code == 204
    assert api.get(BASE + "me").data["gold"] == "0.0000"
    assert api.post(BASE + "timer/start", {"skill": skill}, format="json").status_code == 201
    ActiveTimer.objects.update(started_at=timezone.now() - timedelta(minutes=1))
    assert api.post(BASE + "timer/stop", {}, format="json").data["source"] == "timer"
    assert api.delete(BASE + f"tasks/{task}").status_code == 204
    assert api.post(BASE + f"skills/{skill}/archive").data["is_archived"]


def test_csrf_and_isolation(client_api):
    first = client_api
    skill = first.post(BASE + "skills", {"name": "Личный"}, format="json").data["id"]
    user = register_hero(email="other@example.org", password="East-tower-321", hero_name="Бард")
    other = APIClient(enforce_csrf_checks=True)
    other.force_login(user)
    assert other.get(BASE + "skills").data == []
    assert other.get(BASE + f"skills/{skill}").status_code == 404
    denied = other.post(BASE + "skills", {"name": "Нет токена"}, format="json")
    assert denied.status_code == 403 and set(denied.data) == {"code", "message", "fields"}
    other.get("/profile/")
    headers = {"HTTP_X_CSRFTOKEN": other.cookies["csrftoken"].value}
    assert (
        other.post(BASE + "skills", {"name": "Свой"}, format="json", **headers).status_code == 201
    )
    bad = other.post(BASE + "timer/start", {"skill": skill}, format="json", **headers)
    assert bad.status_code == 400 and "skill" in bad.data["fields"]
    assert not LedgerEntry.objects.exists()
    assert APIClient().get(BASE + "me").status_code == 403


def test_documentation_schema(client_api):
    assert client_api.get("/api/docs/").status_code == 200
    result = client_api.get("/api/schema/?format=json")
    assert result.status_code == 200
    paths = result.json()["paths"]
    for path in (
        "me",
        "ranks",
        "skills",
        "skills/tree",
        "timelogs",
        "timer/start",
        "timer/stop",
        "plans/current",
        "tasks",
        "ledger",
    ):
        assert BASE + path in paths
