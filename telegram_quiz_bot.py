import hmac
import json
import os
import random
import re
import sys
from pathlib import Path
from typing import Annotated, Literal
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field


HERE = Path(__file__).resolve().parent
QUESTIONS = json.loads((HERE / "questions.json").read_text(encoding="utf-8-sig"))
BY_NUMBER = {question["number"]: question for question in QUESTIONS}
VARIANT_SIZE = 20
Mode = Literal["marathon", "variant"]

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class Answer(BaseModel):
    number: int
    choices: list[str] = Field(min_length=1, max_length=10)


class Attempt(BaseModel):
    mode: Mode
    answers: list[Answer] = Field(min_length=1, max_length=len(QUESTIONS))


@app.get("/", response_class=FileResponse)
def mini_app():
    return FileResponse(HERE / "telegram_quiz.html", media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/api/quiz/{mode}")
def quiz(mode: Mode):
    questions = QUESTIONS if mode == "marathon" else random.sample(QUESTIONS, VARIANT_SIZE)
    return [
        {"number": q["number"], "prompt": q["prompt"], "options": q["options"], "multiple": len(q["correct"]) > 1}
        for q in questions
    ]


@app.post("/api/quiz/submit")
def grade(attempt: Attempt):
    total = len(QUESTIONS) if attempt.mode == "marathon" else VARIANT_SIZE
    numbers = {answer.number for answer in attempt.answers}
    if len(attempt.answers) != total or len(numbers) != total or not numbers <= BY_NUMBER.keys():
        raise HTTPException(422, "Проверьте список вопросов.")

    errors = []
    for answer in attempt.answers:
        question = BY_NUMBER[answer.number]
        correct = set(question["correct"])
        selected = set(answer.choices)
        if (
            len(selected) != len(answer.choices) or not selected <= question["options"].keys()
            or (len(correct) == 1 and len(selected) != 1)
        ):
            raise HTTPException(422, "Некорректный вариант ответа.")
        if selected != correct:
            errors.append({"number": answer.number, "correct": question["correct"]})
    return {"score": total - len(errors), "total": total, "errors": errors}


def webhook_secret():
    secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", secret):
        raise RuntimeError("Задайте TELEGRAM_WEBHOOK_SECRET: 1–256 символов A–Z, a–z, 0–9, _ или -.")
    return secret


def public_url():
    url = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or any((parsed.username, parsed.password, parsed.query, parsed.fragment)):
        raise RuntimeError("Задайте PUBLIC_BASE_URL — публичный HTTPS-адрес приложения.")
    return url


def telegram(method, payload):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise RuntimeError("Задайте TELEGRAM_BOT_TOKEN.")
    request = Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=8) as response:
            if json.load(response).get("ok") is True:
                return
    except (URLError, OSError, ValueError):
        pass
    raise RuntimeError("Не удалось выполнить запрос к Telegram Bot API.")


@app.post("/telegram/webhook")
def webhook(
    update: dict,
    secret_token: Annotated[str, Header(alias="X-Telegram-Bot-Api-Secret-Token")] = "",
):
    try:
        secret = webhook_secret()
    except RuntimeError:
        raise HTTPException(503, "Webhook не настроен.") from None
    if not hmac.compare_digest(secret_token.encode("utf-8"), secret.encode("ascii")):
        raise HTTPException(403, "Недействительный секрет.")

    message = update.get("message")
    if isinstance(message, dict):
        chat = message.get("chat")
        text = message.get("text")
        command = text.split(maxsplit=1)[0].split("@", 1)[0] if isinstance(text, str) and text.strip() else ""
        if (
            command == "/start" and isinstance(chat, dict)
            and chat.get("type") == "private" and type(chat.get("id")) is int
        ):
            try:
                telegram("sendMessage", {
                    "chat_id": chat["id"],
                    "text": "Компьютерные сети: пройди марафон или реши случайный вариант.",
                    "reply_markup": {"inline_keyboard": [[
                        {"text": "Открыть тест", "web_app": {"url": public_url() + "/"}},
                    ]]},
                })
            except (RuntimeError, ValueError):
                raise HTTPException(502, "Не удалось отправить кнопку теста.") from None
    return {"ok": True}


if __name__ == "__main__":
    if sys.argv[1:] != ["set-webhook"]:
        raise SystemExit("Использование: python telegram_quiz_bot.py set-webhook")
    try:
        telegram("setWebhook", {
            "url": public_url() + "/telegram/webhook",
            "secret_token": webhook_secret(),
            "allowed_updates": ["message"],
        })
    except (RuntimeError, ValueError) as exc:
        raise SystemExit(str(exc)) from None
    print("Вебхук зарегистрирован.")
