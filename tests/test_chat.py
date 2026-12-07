import io
import json
from unittest.mock import patch

import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.ai.services import ChatError, change_budget, reply

TEST_PROMPT = "Отвечай кратко."


@pytest.fixture
def budget(settings, tmp_path, monkeypatch):
    prompt_path = tmp_path / "system.txt"
    prompt_path.write_text(TEST_PROMPT, encoding="utf-8")
    monkeypatch.setattr("apps.ai.services.SYSTEM_PROMPT_PATH", prompt_path)
    settings.CHAT_BUDGET_FILE = tmp_path / "budget.sqlite3"
    settings.CHAT_TOKEN_BUDGET = 1500
    settings.YANDEX_FOLDER_ID = "test"
    settings.YANDEX_API_KEY = "test"


@pytest.mark.django_db
def test_chat_remembers_only_session(client, budget):
    url = reverse("web:chat")
    assert client.get(url).status_code == 302
    user = User.objects.create_user(email="chat@example.org", password="test")
    client.force_login(user)
    data = {"choices": [{"message": {"content": "Ответ"}}], "usage": {"total_tokens": 25}}
    with patch(
        "apps.ai.services.urlopen", side_effect=lambda *a, **k: io.StringIO(json.dumps(data))
    ) as api:
        for question in ("Привет", "Продолжай"):
            assert client.post(url, {"question": question}).status_code == 302
        messages = json.loads(api.call_args.args[0].data)["messages"]
    assert messages[0] == {"role": "system", "content": TEST_PROMPT}
    assert [m["content"] for m in messages[1:]] == ["Привет", "Ответ", "Продолжай"]
    assert "Продолжай" in client.get(url).content.decode()
    client.logout()
    client.force_login(user)
    assert not client.get(url).context["history"]
    change_budget(1450)
    with pytest.raises(ChatError):
        change_budget(1)


@pytest.mark.django_db
def test_clear_chat(client):
    url = reverse("web:chat-clear")
    client.force_login(User.objects.create_user(email="clear@example.org", password="test"))
    session = client.session
    session["chat_history"] = [{"role": "user", "content": "Старый вопрос"}]
    session.save()
    assert client.get(url).status_code == 405
    assert "Очистить чат" in client.get(reverse("web:chat")).content.decode()
    response = client.post(url, follow=True)
    assert response.redirect_chain == [(reverse("web:chat"), 302)]
    assert response.context["history"] == []
    assert "chat_history" not in client.session
    assert "Очистить чат" not in response.content.decode()


def test_budget_blocks_call_and_survives_unknown_usage(budget, settings):
    settings.CHAT_TOKEN_BUDGET = 800
    with patch("apps.ai.services.urlopen", side_effect=TimeoutError) as api:
        with pytest.raises(ChatError, match="Yandex"):
            reply([], "Привет")
        with pytest.raises(ChatError, match="бюджета"):
            reply([], "Привет")
        assert api.call_count == 1
