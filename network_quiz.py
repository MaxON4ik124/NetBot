import json
import random
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox, ttk


QUESTIONS_FILE = Path(__file__).resolve().with_name("questions.json")
VARIANT_SIZE = 20
RADIO_TRISTATE = "__indeterminate__"

BG = "#f1f5f9"
WHITE = "#ffffff"
INK = "#16243a"
MUTED = "#475569"
FONT = ("Segoe UI", 11)


@dataclass(frozen=True)
class Question:
    number: int
    prompt: str
    options: tuple[tuple[str, str], ...]
    correct: frozenset[str]


def load_questions(path):
    with path.open(encoding="utf-8-sig") as file:
        data = json.load(file)
    if not isinstance(data, list) or len(data) < VARIANT_SIZE:
        raise ValueError(f"База должна содержать не менее {VARIANT_SIZE} вопросов.")

    questions = []
    seen = set()
    for position, entry in enumerate(data, start=1):
        if not isinstance(entry, dict):
            raise ValueError(f"Некорректная запись №{position}.")
        number, prompt = entry.get("number"), entry.get("prompt")
        options, correct = entry.get("options"), entry.get("correct")
        if (
            type(number) is not int or number < 1 or number in seen
            or not isinstance(prompt, str) or not prompt.strip()
            or not isinstance(options, dict) or len(options) < 2
            or any(
                not key or key == RADIO_TRISTATE or not isinstance(text, str) or not text.strip()
                for key, text in options.items()
            )
            or not isinstance(correct, list) or not correct
            or any(not isinstance(key, str) or key not in options for key in correct)
        ):
            raise ValueError(f"Некорректный вопрос или ключ в записи №{position}.")
        seen.add(number)
        questions.append(Question(number, prompt, tuple(options.items()), frozenset(correct)))
    return questions


class QuizApp:
    def __init__(self, root, questions):
        self.root = root
        self.pool = questions
        self.canvas = None
        self.root.title("Компьютерные сети — тест")
        self.root.geometry("840x730")
        self.root.minsize(500, 400)
        self.root.configure(bg=BG)
        self.root.bind("<MouseWheel>", self.on_scroll)
        self.home()

    def show(self, title):
        self.canvas = None
        for child in self.root.winfo_children():
            child.destroy()
        tk.Label(self.root, text=title, bg=BG, fg=INK, font=("Segoe UI", 21, "bold")).pack(
            anchor="w", padx=24, pady=(18, 12)
        )

    def button(self, parent, text, command, **pack):
        button = ttk.Button(parent, text=text, command=command, padding=(16, 7))
        button.pack(**pack)
        return button

    def home(self):
        self.show("Компьютерные сети")
        self.button(
            self.root, f"Марафон — все {len(self.pool)} вопросов", self.start,
            anchor="w", padx=24, pady=(0, 8),
        ).focus_set()
        self.button(
            self.root, f"Вариант — {VARIANT_SIZE} случайных вопросов",
            lambda: self.start(random_variant=True), anchor="w", padx=24,
        )

    def scrollable_body(self):
        area = tk.Frame(self.root, bg=BG)
        area.pack(fill="both", expand=True, padx=(16, 10), pady=(0, 12))
        canvas = tk.Canvas(area, bg=BG, highlightthickness=0, yscrollincrement=24)
        scrollbar = ttk.Scrollbar(area, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        body = tk.Frame(canvas, bg=BG)
        window = canvas.create_window(0, 0, window=body, anchor="nw")
        self.canvas, self.body = canvas, body
        self.wrapped = []
        self.wrap_width = 690
        body.bind("<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox(window)))

        def resize(event):
            canvas.itemconfigure(window, width=event.width)
            width = max(260, event.width - 80)
            if width != self.wrap_width:
                self.wrap_width = width
                for widget in self.wrapped:
                    widget.configure(wraplength=width)

        canvas.bind("<Configure>", resize)

    def on_scroll(self, event):
        if self.canvas is not None and event.delta:
            self.canvas.yview_scroll(-int(event.delta / 120) or (-1 if event.delta > 0 else 1), "units")

    def card(self, question):
        card = tk.Frame(self.body, bg=WHITE, padx=16, pady=12)
        card.pack(fill="x", padx=(8, 10), pady=(0, 10))
        self.card_label(card, f"{self.positions[question.number]}. {question.prompt}", bold=True, pady=(0, 8))
        return card

    def card_label(self, frame, text, *, bold=False, color=INK, pady=0):
        label = tk.Label(
            frame, text=text, justify="left", bg=WHITE, fg=color, anchor="w",
            font=(*FONT, "bold") if bold else FONT, wraplength=self.wrap_width,
        )
        label.pack(fill="x", pady=pady)
        self.wrapped.append(label)

    def start(self, *, random_variant=False):
        self.questions = random.sample(self.pool, VARIANT_SIZE) if random_variant else self.pool
        self.positions = {q.number: position for position, q in enumerate(self.questions, start=1)}
        self.show("Вариант" if random_variant else "Марафон")
        footer = tk.Frame(self.root, bg=BG)
        footer.pack(side="bottom", fill="x", padx=24, pady=(0, 14))
        self.notice = tk.Label(footer, text="", bg=BG, fg="#b91c1c", font=FONT)
        self.notice.pack(side="left")
        self.button(footer, "Завершить тест", self.finish, side="right")
        self.scrollable_body()
        self.inputs = {}
        self.cards = {}
        for question in self.questions:
            card = self.card(question)
            multi = len(question.correct) > 1
            self.cards[question.number] = card
            if multi and "выберите несколько вариантов" not in question.prompt.lower():
                self.card_label(card, "Можно выбрать несколько вариантов", color=MUTED, pady=(0, 4))
            selected = {} if multi else tk.StringVar(self.root, value="")
            self.inputs[question.number] = selected
            for key, text in question.options:
                common = dict(
                    text=f"{key}) {text}", bg=WHITE, activebackground=WHITE, fg=INK,
                    selectcolor=WHITE, font=FONT, justify="left", anchor="w",
                    wraplength=self.wrap_width,
                )
                if multi:
                    selected[key] = tk.BooleanVar(self.root, value=False)
                    widget = tk.Checkbutton(card, variable=selected[key], **common)
                else:
                    # У Tk пустое значение по умолчанию означает третье состояние.
                    widget = tk.Radiobutton(
                        card, variable=selected, value=key, tristatevalue=RADIO_TRISTATE, **common,
                    )
                widget.pack(fill="x", padx=(8, 0), pady=1)
                self.wrapped.append(widget)

    def finish(self):
        self.answers = {}
        for number, selected in self.inputs.items():
            if isinstance(selected, dict):
                answer = {key for key, var in selected.items() if var.get()}
            else:
                answer = {selected.get()} - {""}
            if not answer:
                self.notice.configure(text=f"Ответьте на вопрос №{self.positions[number]}.")
                self.canvas.update_idletasks()
                self.canvas.yview_moveto(self.cards[number].winfo_y() / self.body.winfo_height())
                return
            self.answers[number] = answer
        self.errors = [q for q in self.questions if self.answers[q.number] != q.correct]
        self.results()

    def results(self):
        self.show("Результат")
        tk.Label(
            self.root, text=f"Правильных ответов: {len(self.questions) - len(self.errors)} из {len(self.questions)}",
            bg=BG, fg=INK, font=("Segoe UI", 15),
        ).pack(anchor="w", padx=24, pady=(0, 18))
        self.button(self.root, "Посмотреть ошибки", self.review, anchor="w", padx=24).focus_set()
        self.button(self.root, "В меню", self.home, anchor="w", padx=24, pady=(8, 0))

    def review(self):
        self.show("Ошибки")
        self.button(self.root, "К результату", self.results, side="bottom", anchor="w", padx=24, pady=(0, 14))
        if not self.errors:
            tk.Label(self.root, text="Ошибок нет.", bg=BG, fg=MUTED, font=FONT).pack(anchor="w", padx=24)
            return
        self.scrollable_body()
        for question in self.errors:
            card = self.card(question)
            self.card_label(card, "Ваш ответ", bold=True, pady=(2, 2))
            for key, text in question.options:
                if key in self.answers[question.number]:
                    color = INK if key in question.correct else "#b91c1c"
                    self.card_label(card, f"{key}) {text}", color=color)
            self.card_label(card, "Правильный ответ", bold=True, pady=(10, 2))
            for key, text in question.options:
                if key in question.correct:
                    self.card_label(card, f"{key}) {text}", color="#166534")


def main():
    root = tk.Tk()
    try:
        questions = load_questions(QUESTIONS_FILE)
    except (OSError, ValueError) as error:
        root.withdraw()
        messagebox.showerror("Не удалось открыть тест", f"Файл: {QUESTIONS_FILE}\n{error}", parent=root)
        root.destroy()
        return
    QuizApp(root, questions)
    root.mainloop()


if __name__ == "__main__":
    main()
