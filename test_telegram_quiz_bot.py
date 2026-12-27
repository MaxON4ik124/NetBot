import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from telegram_quiz_bot import BY_NUMBER, app


class TelegramQuizTest(unittest.TestCase):
    client = TestClient(app)

    def test_quiz_modes_and_scoring(self):
        for mode, total in (("marathon", 49), ("variant", 20)):
            with self.subTest(mode=mode):
                questions = self.client.get(f"/api/quiz/{mode}").json()
                self.assertEqual(len({q["number"] for q in questions}), total)
                self.assertTrue(all("correct" not in q for q in questions))
                answers = [{"number": q["number"], "choices": BY_NUMBER[q["number"]]["correct"]} for q in questions]
                payload = {"mode": mode, "answers": answers}
                self.assertEqual(self.client.post("/api/quiz/submit", json=payload).json(), {
                    "score": total, "total": total, "errors": [],
                })
                first = BY_NUMBER[answers[0]["number"]]
                wrong = next(key for key in first["options"] if key not in first["correct"])
                answers[0]["choices"] = [wrong]
                self.assertEqual(self.client.post("/api/quiz/submit", json=payload).json(), {
                    "score": total - 1, "total": total,
                    "errors": [{"number": first["number"], "correct": first["correct"]}],
                })
                answers[0]["choices"] = []
                self.assertEqual(self.client.post("/api/quiz/submit", json=payload).status_code, 422)
                answers[0] = answers[1]
                self.assertEqual(self.client.post("/api/quiz/submit", json=payload).status_code, 422)

    def test_webhook(self):
        update = {"message": {"chat": {"id": 123, "type": "private"}, "text": "/start xyz"}}
        with patch.dict(os.environ, {"TELEGRAM_WEBHOOK_SECRET": "secret-for-test", "PUBLIC_BASE_URL": "https://example.com"}), \
             patch("telegram_quiz_bot.telegram") as telegram:
            self.assertEqual(self.client.post("/telegram/webhook", json=update).status_code, 403)
            telegram.assert_not_called()
            headers = {"X-Telegram-Bot-Api-Secret-Token": "secret-for-test"}
            self.assertEqual(self.client.post("/telegram/webhook", json=update, headers=headers).json(), {"ok": True})
            method, body = telegram.call_args.args
            self.assertEqual(method, "sendMessage")
            self.assertEqual(body["chat_id"], 123)
            self.assertEqual(body["reply_markup"]["inline_keyboard"][0][0]["web_app"]["url"], "https://example.com/")
            update["message"]["chat"]["type"] = "group"
            self.assertEqual(self.client.post("/telegram/webhook", json=update, headers=headers).status_code, 200)
            telegram.assert_called_once()

    def test_mini_app_is_served(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("telegram-web-app.js", page.text)
        self.assertEqual(self.client.get("/questions.json").status_code, 404)


if __name__ == "__main__":
    unittest.main()
