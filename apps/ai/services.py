import json
import sqlite3
from contextlib import closing
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen

from django.conf import settings

SYSTEM_PROMPT_PATH = Path(__file__).parent / "prompts" / "system.txt"
MAX_REPLY = 256
MAX_INPUT = 3200
MAX_PAIRS = 5


class ChatError(Exception):
    pass


def input_bound(messages):
    # UTF-8 bytes conservatively bound text tokens; allow for chat template overhead.
    return 128 + sum(32 + len(m["content"].encode("utf-8")) for m in messages)


def change_budget(amount):
    path = settings.CHAT_BUDGET_FILE
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS budget (id INTEGER PRIMARY KEY, used INTEGER)")
            db.execute("INSERT OR IGNORE INTO budget VALUES (1, 0)")
            used = db.execute("SELECT used FROM budget WHERE id = 1").fetchone()[0]
            if amount > 0 and used + amount > settings.CHAT_TOKEN_BUDGET:
                raise ChatError("Остатка общего бюджета недостаточно для этого запроса.")
            db.execute("UPDATE budget SET used = used + ? WHERE id = 1", (amount,))
    except (OSError, sqlite3.Error) as exc:
        raise ChatError("Не удалось проверить бюджет чата.") from exc


def reply(history, question):
    if not settings.YANDEX_API_KEY or not settings.YANDEX_FOLDER_ID:
        raise ChatError("Для чата нужно заполнить настройки Yandex в .env.")
    turns = [*history[-2 * MAX_PAIRS :], {"role": "user", "content": question}]
    try:
        prompt = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as exc:
        raise ChatError("Не удалось прочитать системный промпт чата.") from exc
    if not prompt:
        raise ChatError("Системный промпт чата пуст.")
    system = {"role": "system", "content": prompt}
    while len(turns) > 1 and input_bound([system, *turns]) > MAX_INPUT:
        turns = turns[2:]
    messages = [system, *turns]
    bound = input_bound(messages)
    if bound > MAX_INPUT:
        raise ChatError("Сообщение слишком длинное. Сократи его и попробуй снова.")
    folder = settings.YANDEX_FOLDER_ID
    request = Request(
        "https://ai.api.cloud.yandex.net/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.YANDEX_API_KEY}",
            "OpenAI-Project": folder,
            "Content-Type": "application/json",
        },
        data=json.dumps(
            {
                "model": f"gpt://{folder}/{settings.CHAT_MODEL}",
                "messages": messages,
                "max_tokens": MAX_REPLY,
            }
        ).encode(),
    )
    reserved = bound + MAX_REPLY
    change_budget(reserved)
    try:
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
        used = result.get("usage", {}).get("total_tokens")
        if type(used) is int and used > 0 and used <= reserved:
            change_budget(used - reserved)
        answer = result["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("empty answer")
    except (OSError, HTTPException, ValueError, KeyError, TypeError, IndexError) as exc:
        raise ChatError("Не удалось получить ответ от Yandex. Попробуй позже.") from exc
    return [*turns, {"role": "assistant", "content": answer.strip()}][-2 * MAX_PAIRS :]
