from unittest.mock import patch

import pytest
from django.contrib.staticfiles import finders
from django.db import OperationalError
from django.urls import reverse


@pytest.mark.django_db
def test_status_checks_the_database(client, django_assert_num_queries):
    with django_assert_num_queries(1):
        response = client.get(reverse("web:status"))

    assert response.status_code == 200
    assert "Подключена" in response.content.decode()


def test_status_when_database_is_unavailable(client):
    with patch("apps.web.health.connection.cursor", side_effect=OperationalError("private detail")):
        response = client.get(reverse("web:status"))

    assert response.status_code == 503
    assert "Недоступна" in response.content.decode()
    assert b"private detail" not in response.content


def test_status_uses_project_stylesheet(client):
    with patch("apps.web.views.database_available", return_value=True):
        response = client.get(reverse("web:status"))

    assert b'href="/static/css/app.css"' in response.content
    assert finders.find("css/app.css")
