import os
import logging
import aiohttp
from datetime import datetime, timedelta
from collections import defaultdict
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

TOKEN = os.environ.get("TOKEN", "8348412858:AAGy9AqtiiQzmau7DJbX-phPUaCScmIU7JI")
GEMINI_KEY = os.environ.get("GEMINI_KEY", "AIzaSyBDMhZ4lvIAKhgi6eVppZ5KNIJnvx0m3Is")
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={GEMINI_KEY}"

logging.basicConfig(level=logging.WARNING)
scheduler = AsyncIOScheduler()

# ─── Промпты для мотивации ────────────────────────────────────────────────────
MOTIVATION_PROMPT = {
    "ru": {
        "morning": (
            "Напиши короткое вдохновляющее утреннее сообщение на русском языке. "
            "Оно должно заряжать энергией и мотивировать на продуктивный день. "
            "2-3 предложения максимум. Используй эмодзи. Каждый раз разное."
        ),
        "evening": (
            "Напиши короткое вечернее сообщение на русском языке. "
            "Оно должно помочь расслабиться, отрефлексировать день и настроиться на хороший сон. "
            "2-3 предложения максимум. Используй эмодзи. Каждый раз разное."
        ),
    },
    "en": {
        "morning": (
            "Write a short inspiring morning message in English. "
            "It should energize and motivate for a productive day. "
            "2-3 sentences max. Use emojis. Make it different each time."
        ),
        "evening": (
            "Write a short evening message in English. "
            "It should help relax, reflect on the day and prepare for a good sleep. "
            "2-3 sentences max. Use emojis. Make it different each time."
        ),
    },
}

# ─── Системный промпт для ИИ ──────────────────────────────────────────────────
AI_SYSTEM = {
    "ru": (
        "Ты дружелюбный помощник по здоровью и хорошим привычкам. "
        "Помогаешь советами о питье воды, растяжке, осанке, сне, дыхании и продуктивности. "
        "Отвечай чётко и структурированно, используй нумерацию или короткие пункты. "
        "Максимум 5-6 пунктов. Используй эмодзи."
    ),
    "en": (
        "You are a friendly health and habits assistant. "
        "You help with advice about drinking water, stretching, posture, sleep, breathing and productivity. "
        "Answer clearly and structured, use numbered points. "
        "Maximum 5-6 points. Use emojis."
    ),
}

LANG = {
    "ru": {
        "welcome": (
            "👋 Привет! Я бот-напоминалка.\n\n"
            "Выбери нужные напоминания и нажми *▶️ Запустить*.\n"
            "Кнопки управления — на клавиатуре внизу 👇"
        ),
        "menu_title": "⚙️ Выбери напоминания:",
        "start_btn": "▶️ Запустить",
        "stop_btn": "⏹ Остановить",
        # Reply keyboard кнопки
        "kb_status": "📊 Статус",
        "kb_stats": "🏆 Статистика",
        "kb_tasks": "📝 Задания",
        "kb_motivation": "🌅 Мотивация",
        "kb_ai": "🤖 ИИ-советник",
        "kb_lang": "🌐 English",
        "ai_intro": (
            "🤖 *ИИ-советник*\n\n"
            "Задай любой вопрос про здоровье, воду, растяжку, сон или привычки — отвечу!\n\n"
            "_Просто напиши сообщение..._"
        ),
        "ai_thinking": "🤔 Думаю...",
        "ai_error": "⚠️ Не удалось получить ответ. Попробуй ещё раз.",
        "ai_exit": "← Выйти из чата с ИИ",
        "ai_exit_msg": "Вышел из режима ИИ 😊",
        "started": "✅ *Напоминания запущены!*\n",
        "first_at": "первое в",
        "stopped": "⏹ *Напоминания остановлены.*",
        "no_selected": "⚠️ Сначала выбери хотя бы одно напоминание!",
        "status_title": "📊 *Следующие уведомления:*\n",
        "not_running": "⏸ не запущено",
        "no_reminders": "Ни одно напоминание не выбрано.",
        "how_was_it": "_Как прошло?_",
        "done_btn": "✅ Сделал",
        "skip_btn": "❌ Пропустил",
        "done_msg": "✅ Отлично, так держать! Записано 🎉",
        "skip_msg": "❌ Ничего страшного! Записано.",
        "stats_today": "Сегодня",
        "stats_week": "Неделя",
        "stats_all": "Всё время",
        "stats_title": "🏆 *Статистика — {period}*\n",
        "stats_empty": "_Пока нет данных._\n_Запусти напоминания и отмечай выполнение!_",
        "stats_total": "*Итого: {pct}% выполнено* ({done} из {total})",
        "back": "← Назад",
        "every_min": "каждые {n} мин",
        "motivation_title": "🌅 *Мотивация*\n",
        "motivation_morning_time": "☀️ Утро: *{time}*",
        "motivation_evening_time": "🌙 Вечер: *{time}*",
        "motivation_status_on": "✅ включена",
        "motivation_status_off": "⏸ выключена",
        "motivation_set_morning": "☀️ Изменить время утра",
        "motivation_set_evening": "🌙 Изменить время вечера",
        "motivation_toggle": "⏹ Выключить мотивацию",
        "motivation_toggle_on": "▶️ Включить мотивацию",
        "motivation_enter_time": "Введи время в формате *ЧЧ:ММ* (например 07:30):",
        "motivation_saved": "✅ Время сохранено! Буду присылать в *{time}*.",
        "motivation_invalid": "⚠️ Неверный формат. Введи время как *07:30*",
        "motivation_enabled": "✅ Мотивация включена!",
        "motivation_disabled": "⏸ Мотивация выключена.",
        "my_tasks_title": "📝 *Мои задания*",
        "my_tasks_empty": "_Заданий пока нет._\nНажми ➕ чтобы добавить!",
        "add_task_btn": "➕ Добавить задание",
        "add_task_step1": "📝 *Новое задание*\n\nНапиши название:",
        "add_task_step2": "🕐 В какое время напомнить?\nФормат: *ЧЧ:ММ* (например 09:30)",
        "add_task_step3": "🔁 Как часто повторять?",
        "task_once": "Один раз",
        "task_daily": "Каждый день",
        "task_added": "✅ Задание *{name}* добавлено!\nНапомню в *{time}*.",
        "task_invalid_time": "⚠️ Неверный формат. Введи как *09:30*",
        "task_reminder": "📝 *Задание:* {name}\n\n_Как прошло?_",
        "task_done_msg": "✅ Выполнено! Записано 🎉",
        "task_skip_msg": "❌ Пропущено. Записано.",
        "task_deleted": "🗑 Задание удалено.",
        "task_list_item_once": "📌 *{name}* — в {time} (один раз)",
        "task_list_item_daily": "🔁 *{name}* — в {time} (каждый день)",
        "cancel_btn": "✖️ Отмена",
        "cancelled": "Отменено.",
        "reminders": {
            "water":   {"name": "Вода",      "text": "Время выпить стакан воды! 🫗"},
            "stretch": {"name": "Растяжка",  "text": "Сделай растяжку — потянись 2 минуты 🤸"},
            "eyes":    {"name": "Глаза",     "text": "Правило 20-20-20: посмотри вдаль 20 секунд 🌿"},
            "posture": {"name": "Осанка",    "text": "Проверь осанку — выпрями спину и расправь плечи! 💪"},
            "walk":    {"name": "Ходьба",    "text": "Встань и пройдись пару минут, разомни ноги! 👟"},
            "breath":  {"name": "Дыхание",   "text": "Сделай 5 медленных глубоких вдохов-выдохов 😮‍💨"},
            "sleep":   {"name": "Сон",       "text": "Начинай готовиться ко сну — выключай экраны 🌙"},
            "tasks":   {"name": "Задачи",    "text": "Просмотри список задач — всё ли идёт по плану? ✅"},
        },
    },
    "en": {
        "welcome": (
            "👋 Hi! I'm your reminder bot.\n\n"
            "Choose reminders and tap *▶️ Start*.\n"
            "Use the keyboard buttons below 👇"
        ),
        "menu_title": "⚙️ Choose reminders:",
        "start_btn": "▶️ Start",
        "stop_btn": "⏹ Stop",
        "kb_status": "📊 Status",
        "kb_stats": "🏆 Statistics",
        "kb_tasks": "📝 Tasks",
        "kb_motivation": "🌅 Motivation",
        "kb_ai": "🤖 AI Assistant",
        "kb_lang": "🌐 Русский",
        "ai_intro": (
            "🤖 *AI Assistant*\n\n"
            "Ask me anything about health, water, stretching, sleep or habits!\n\n"
            "_Just type your message..._"
        ),
        "ai_thinking": "🤔 Thinking...",
        "ai_error": "⚠️ Couldn't get a response. Please try again.",
        "ai_exit": "← Exit AI chat",
        "ai_exit_msg": "Exited AI mode 😊",
        "started": "✅ *Reminders started!*\n",
        "first_at": "first at",
        "stopped": "⏹ *Reminders stopped.*",
        "no_selected": "⚠️ Please select at least one reminder first!",
        "status_title": "📊 *Upcoming reminders:*\n",
        "not_running": "⏸ not running",
        "no_reminders": "No reminders selected.",
        "how_was_it": "_How did it go?_",
        "done_btn": "✅ Done",
        "skip_btn": "❌ Skipped",
        "done_msg": "✅ Great job! Saved 🎉",
        "skip_msg": "❌ No worries! Saved.",
        "stats_today": "Today",
        "stats_week": "Week",
        "stats_all": "All time",
        "stats_title": "🏆 *Statistics — {period}*\n",
        "stats_empty": "_No data yet._\n_Start reminders and track your progress!_",
        "stats_total": "*Total: {pct}% completed* ({done} of {total})",
        "back": "← Back",
        "every_min": "every {n} min",
        "motivation_title": "🌅 *Motivation*\n",
        "motivation_morning_time": "☀️ Morning: *{time}*",
        "motivation_evening_time": "🌙 Evening: *{time}*",
        "motivation_status_on": "✅ enabled",
        "motivation_status_off": "⏸ disabled",
        "motivation_set_morning": "☀️ Change morning time",
        "motivation_set_evening": "🌙 Change evening time",
        "motivation_toggle": "⏹ Disable motivation",
        "motivation_toggle_on": "▶️ Enable motivation",
        "motivation_enter_time": "Enter time in format *HH:MM* (e.g. 07:30):",
        "motivation_saved": "✅ Saved! I'll send it at *{time}*.",
        "motivation_invalid": "⚠️ Invalid format. Use *07:30*",
        "motivation_enabled": "✅ Motivation enabled!",
        "motivation_disabled": "⏸ Motivation disabled.",
        "my_tasks_title": "📝 *My Tasks*",
        "my_tasks_empty": "_No tasks yet._\nTap ➕ to add one!",
        "add_task_btn": "➕ Add task",
        "add_task_step1": "📝 *New task*\n\nEnter task name:",
        "add_task_step2": "🕐 When should I remind you?\nFormat: *HH:MM* (e.g. 09:30)",
        "add_task_step3": "🔁 How often?",
        "task_once": "Once",
        "task_daily": "Every day",
        "task_added": "✅ Task *{name}* added!\nReminder at *{time}*.",
        "task_invalid_time": "⚠️ Invalid format. Use *09:30*",
        "task_reminder": "📝 *Task:* {name}\n\n_How did it go?_",
        "task_done_msg": "✅ Done! Saved 🎉",
        "task_skip_msg": "❌ Skipped. Saved.",
        "task_deleted": "🗑 Task deleted.",
        "task_list_item_once": "📌 *{name}* — at {time} (once)",
        "task_list_item_daily": "🔁 *{name}* — at {time} (daily)",
        "cancel_btn": "✖️ Cancel",
        "cancelled": "Cancelled.",
        "reminders": {
            "water":   {"name": "Water",    "text": "Time to drink a glass of water! 🫗"},
            "stretch": {"name": "Stretch",  "text": "Do a 2-minute stretch, relax your body 🤸"},
            "eyes":    {"name": "Eyes",     "text": "20-20-20 rule: look into the distance for 20 seconds 🌿"},
            "posture": {"name": "Posture",  "text": "Check your posture — sit up straight! 💪"},
            "walk":    {"name": "Walk",     "text": "Stand up and walk around for a few minutes! 👟"},
            "breath":  {"name": "Breathe",  "text": "Take 5 slow deep breaths 😮‍💨"},
            "sleep":   {"name": "Sleep",    "text": "Start winding down — turn off your screens 🌙"},
            "tasks":   {"name": "Tasks",    "text": "Review your task list — is everything on track? ✅"},
        },
    },
}

REMINDER_SETTINGS = {
    "water":   {"emoji": "💧", "interval": 60},
    "stretch": {"emoji": "🧘", "interval": 90},
    "eyes":    {"emoji": "👀", "interval": 20},
    "posture": {"emoji": "🪑", "interval": 45},
    "walk":    {"emoji": "🚶", "interval": 120},
    "breath":  {"emoji": "🌬️", "interval": 60},
    "sleep":   {"emoji": "😴", "interval": 30},
    "tasks":   {"emoji": "📋", "interval": 120},
}

user_data: dict[int, dict] = {}


def get_user(chat_id: int) -> dict:
    if chat_id not in user_data:
        user_data[chat_id] = {
            "selected": set(),
            "lang": "ru",
            "ai_mode": False,
            "input_state": None,
            "input_data": {},
            "custom_tasks": {},
            "motivation": {"enabled": False, "morning": "08:00", "evening": "21:00"},
            "stats": defaultdict(lambda: {"done": 0, "skip": 0, "history": []})
        }
    return user_data[chat_id]


def t(chat_id: int, key: str, **kwargs) -> str:
    lang = get_user(chat_id).get("lang", "ru")
    text = LANG[lang][key]
    return text.format(**kwargs) if kwargs else text


# ─── Reply Keyboard (нижняя клавиатура) ──────────────────────────────────────
def build_reply_keyboard(chat_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup([
        [KeyboardButton(t(chat_id, "kb_status")),     KeyboardButton(t(chat_id, "kb_stats"))],
        [KeyboardButton(t(chat_id, "kb_tasks")),      KeyboardButton(t(chat_id, "kb_motivation"))],
        [KeyboardButton(t(chat_id, "kb_ai")),         KeyboardButton(t(chat_id, "kb_lang"))],
    ], resize_keyboard=True)


# ─── Инлайн клавиатура — только список напоминаний + старт/стоп ──────────────
def build_main_inline(chat_id: int) -> InlineKeyboardMarkup:
    ud = get_user(chat_id)
    selected = ud["selected"]
    lang = ud["lang"]
    rows = []
    for key, settings in REMINDER_SETTINGS.items():
        mark = "✅" if key in selected else "◻️"
        name = LANG[lang]["reminders"][key]["name"]
        every = t(chat_id, "every_min", n=settings["interval"])
        rows.append([InlineKeyboardButton(
            f"{mark} {settings['emoji']} {name} — {every}",
            callback_data=f"toggle_{key}"
        )])
    rows.append([
        InlineKeyboardButton(t(chat_id, "start_btn"), callback_data="start_reminders"),
        InlineKeyboardButton(t(chat_id, "stop_btn"),  callback_data="stop_reminders"),
    ])
    return InlineKeyboardMarkup(rows)


def build_action_keyboard(chat_id: int, key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(t(chat_id, "done_btn"), callback_data=f"done_{key}"),
        InlineKeyboardButton(t(chat_id, "skip_btn"), callback_data=f"skip_{key}"),
    ]])


def build_task_action_keyboard(chat_id: int, task_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(t(chat_id, "done_btn"), callback_data=f"tdone_{task_id}"),
        InlineKeyboardButton(t(chat_id, "skip_btn"), callback_data=f"tskip_{task_id}"),
    ]])


def build_stats_keyboard(chat_id: int, period: str) -> InlineKeyboardMarkup:
    periods = [
        (t(chat_id, "stats_today"), "today"),
        (t(chat_id, "stats_week"),  "week"),
        (t(chat_id, "stats_all"),   "all"),
    ]
    buttons = [
        InlineKeyboardButton(f"{'▸ ' if p == period else ''}{label}", callback_data=f"stats_{p}")
        for label, p in periods
    ]
    return InlineKeyboardMarkup([buttons])


def build_ai_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(t(chat_id, "ai_exit"), callback_data="exit_ai")
    ]])


def build_tasks_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    ud = get_user(chat_id)
    rows = []
    for task_id, task in ud["custom_tasks"].items():
        rows.append([
            InlineKeyboardButton(f"📌 {task['name']} — {task['time']}", callback_data=f"task_info_{task_id}"),
            InlineKeyboardButton("🗑", callback_data=f"task_del_{task_id}"),
        ])
    rows.append([InlineKeyboardButton(t(chat_id, "add_task_btn"), callback_data="task_add")])
    return InlineKeyboardMarkup(rows)


def build_repeat_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(t(chat_id, "task_once"),  callback_data="task_repeat_once"),
        InlineKeyboardButton(t(chat_id, "task_daily"), callback_data="task_repeat_daily"),
    ], [InlineKeyboardButton(t(chat_id, "cancel_btn"), callback_data="task_cancel")]])


def build_motivation_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    ud = get_user(chat_id)
    mot = ud["motivation"]
    toggle_label = t(chat_id, "motivation_toggle") if mot["enabled"] else t(chat_id, "motivation_toggle_on")
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(t(chat_id, "motivation_set_morning"), callback_data="mot_set_morning")],
        [InlineKeyboardButton(t(chat_id, "motivation_set_evening"), callback_data="mot_set_evening")],
        [InlineKeyboardButton(toggle_label, callback_data="mot_toggle")],
    ])


def motivation_menu_text(chat_id: int) -> str:
    ud = get_user(chat_id)
    mot = ud["motivation"]
    status = t(chat_id, "motivation_status_on") if mot["enabled"] else t(chat_id, "motivation_status_off")
    lang = ud["lang"]
    status_label = "Статус" if lang == "ru" else "Status"
    return "\n".join([
        t(chat_id, "motivation_title"),
        f"{status_label}: {status}\n",
        t(chat_id, "motivation_morning_time", time=mot["morning"]),
        t(chat_id, "motivation_evening_time", time=mot["evening"]),
    ])


# ─── Gemini API ───────────────────────────────────────────────────────────────
async def ask_gemini(prompt: str) -> str:
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 1000},
    }
    try:
        connector = aiohttp.TCPConnector(ssl=False)
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.post(GEMINI_URL, json=payload) as resp:
                data = await resp.json()
                return data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        print("Gemini error:", e)
        return None


async def send_motivation(app, chat_id: int, period: str):
    ud = get_user(chat_id)
    if not ud["motivation"]["enabled"]:
        return
    lang = ud["lang"]
    text = await ask_gemini(MOTIVATION_PROMPT[lang][period])
    if text:
        prefix = "☀️" if period == "morning" else "🌙"
        await app.bot.send_message(chat_id=chat_id, text=f"{prefix} {text}")


def schedule_motivation(app, chat_id: int):
    ud = get_user(chat_id)
    mot = ud["motivation"]
    for period in ["morning", "evening"]:
        job_id = f"mot_{chat_id}_{period}"
        if scheduler.get_job(job_id):
            scheduler.remove_job(job_id)
    if not mot["enabled"]:
        return
    for period in ["morning", "evening"]:
        h, m = map(int, mot[period].split(":"))
        scheduler.add_job(
            send_motivation, "cron", hour=h, minute=m,
            args=[app, chat_id, period],
            id=f"mot_{chat_id}_{period}", replace_existing=True,
        )


# ─── Команды ──────────────────────────────────────────────────────────────────
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    get_user(chat_id)
    await update.message.reply_text(
        t(chat_id, "welcome"), parse_mode="Markdown",
        reply_markup=build_reply_keyboard(chat_id)
    )
    await update.message.reply_text(
        t(chat_id, "menu_title"),
        reply_markup=build_main_inline(chat_id)
    )


# ─── Обработка текстовых сообщений (reply keyboard + ИИ + ввод) ──────────────
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    ud = get_user(chat_id)
    text = update.message.text

    # ── Ввод времени мотивации ──
    if ud.get("input_state") in ("mot_morning", "mot_evening"):
        try:
            datetime.strptime(text.strip(), "%H:%M")
        except ValueError:
            await update.message.reply_text(t(chat_id, "motivation_invalid"), parse_mode="Markdown")
            return
        period_key = "morning" if ud["input_state"] == "mot_morning" else "evening"
        ud["motivation"][period_key] = text.strip()
        ud["input_state"] = None
        schedule_motivation(context.application, chat_id)
        await update.message.reply_text(
            t(chat_id, "motivation_saved", time=text.strip()), parse_mode="Markdown",
            reply_markup=build_motivation_keyboard(chat_id)
        )
        return

    # ── Ввод названия задания ──
    if ud.get("input_state") == "task_name":
        ud["input_data"]["name"] = text
        ud["input_state"] = "task_time"
        await update.message.reply_text(
            t(chat_id, "add_task_step2"), parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(t(chat_id, "cancel_btn"), callback_data="task_cancel")]])
        )
        return

    # ── Ввод времени задания ──
    if ud.get("input_state") == "task_time":
        try:
            datetime.strptime(text.strip(), "%H:%M")
        except ValueError:
            await update.message.reply_text(t(chat_id, "task_invalid_time"), parse_mode="Markdown")
            return
        ud["input_data"]["time"] = text.strip()
        ud["input_state"] = "task_repeat"
        await update.message.reply_text(
            t(chat_id, "add_task_step3"), parse_mode="Markdown",
            reply_markup=build_repeat_keyboard(chat_id)
        )
        return

    # ── Reply keyboard кнопки ──
    lang = ud["lang"]

    if text == t(chat_id, "kb_status"):
        selected = ud["selected"]
        if not selected:
            await update.message.reply_text(t(chat_id, "no_reminders"))
            return
        lines = [t(chat_id, "status_title")]
        for key in selected:
            settings = REMINDER_SETTINGS[key]
            name = LANG[lang]["reminders"][key]["name"]
            job = scheduler.get_job(f"{chat_id}_{key}")
            if job and job.next_run_time:
                lines.append(f"{settings['emoji']} {name} — *{job.next_run_time.strftime('%H:%M')}*")
            else:
                lines.append(f"{settings['emoji']} {name} — {t(chat_id, 'not_running')}")
        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    elif text == t(chat_id, "kb_stats"):
        await update.message.reply_text(
            build_stats_text(chat_id, "today"), parse_mode="Markdown",
            reply_markup=build_stats_keyboard(chat_id, "today")
        )

    elif text == t(chat_id, "kb_tasks"):
        ud_tasks = ud["custom_tasks"]
        if ud_tasks:
            lines = [t(chat_id, "my_tasks_title") + "\n"]
            for task in ud_tasks.values():
                key = "task_list_item_daily" if task["repeat"] == "daily" else "task_list_item_once"
                lines.append(t(chat_id, key, name=task["name"], time=task["time"]))
            msg = "\n".join(lines)
        else:
            msg = t(chat_id, "my_tasks_title") + "\n\n" + t(chat_id, "my_tasks_empty")
        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=build_tasks_keyboard(chat_id))

    elif text == t(chat_id, "kb_motivation"):
        await update.message.reply_text(
            motivation_menu_text(chat_id), parse_mode="Markdown",
            reply_markup=build_motivation_keyboard(chat_id)
        )

    elif text == t(chat_id, "kb_ai"):
        ud["ai_mode"] = True
        await update.message.reply_text(
            t(chat_id, "ai_intro"), parse_mode="Markdown",
            reply_markup=build_ai_keyboard(chat_id)
        )

    elif text in (t(chat_id, "kb_lang"), "🌐 English", "🌐 Русский"):
        ud["lang"] = "en" if ud["lang"] == "ru" else "ru"
        await update.message.reply_text(
            t(chat_id, "welcome"), parse_mode="Markdown",
            reply_markup=build_reply_keyboard(chat_id)
        )
        await update.message.reply_text(
            t(chat_id, "menu_title"),
            reply_markup=build_main_inline(chat_id)
        )

    # ── Режим ИИ ──
    elif ud.get("ai_mode"):
        thinking = await update.message.reply_text(t(chat_id, "ai_thinking"))
        answer = await ask_gemini(f"{AI_SYSTEM[lang]}\n\nВопрос: {text}")
        await thinking.delete()
        if answer:
            await update.message.reply_text(f"🤖 {answer}", reply_markup=build_ai_keyboard(chat_id))
        else:
            await update.message.reply_text(t(chat_id, "ai_error"), reply_markup=build_ai_keyboard(chat_id))


# ─── Планировщик кастомных задач ─────────────────────────────────────────────
async def send_custom_task(app, chat_id: int, task_id: str):
    ud = get_user(chat_id)
    task = ud["custom_tasks"].get(task_id)
    if not task:
        return
    await app.bot.send_message(
        chat_id=chat_id,
        text=t(chat_id, "task_reminder", name=task["name"]),
        parse_mode="Markdown",
        reply_markup=build_task_action_keyboard(chat_id, task_id)
    )
    if task["repeat"] == "once":
        del ud["custom_tasks"][task_id]
        job = scheduler.get_job(f"ctask_{chat_id}_{task_id}")
        if job:
            scheduler.remove_job(f"ctask_{chat_id}_{task_id}")


def schedule_custom_task(app, chat_id: int, task_id: str, task: dict):
    hour, minute = map(int, task["time"].split(":"))
    job_id = f"ctask_{chat_id}_{task_id}"
    if task["repeat"] == "daily":
        scheduler.add_job(
            send_custom_task, "cron", hour=hour, minute=minute,
            args=[app, chat_id, task_id], id=job_id, replace_existing=True,
        )
    else:
        now = datetime.now()
        run_time = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if run_time <= now:
            run_time += timedelta(days=1)
        scheduler.add_job(
            send_custom_task, "date", run_date=run_time,
            args=[app, chat_id, task_id], id=job_id, replace_existing=True,
        )


async def send_reminder(app, chat_id: int, key: str):
    ud = get_user(chat_id)
    lang = ud["lang"]
    settings = REMINDER_SETTINGS[key]
    name = LANG[lang]["reminders"][key]["name"]
    reminder_text = LANG[lang]["reminders"][key]["text"]
    text = f"{settings['emoji']} *{name}*\n\n{reminder_text}\n\n{t(chat_id, 'how_was_it')}"
    await app.bot.send_message(
        chat_id=chat_id, text=text, parse_mode="Markdown",
        reply_markup=build_action_keyboard(chat_id, key)
    )


def _stop_jobs(chat_id: int):
    for key in REMINDER_SETTINGS:
        if scheduler.get_job(f"{chat_id}_{key}"):
            scheduler.remove_job(f"{chat_id}_{key}")


def build_stats_text(chat_id: int, period: str) -> str:
    ud = get_user(chat_id)
    lang = ud["lang"]
    stats = ud["stats"]
    now = datetime.now()
    if period == "today":
        since = now.replace(hour=0, minute=0, second=0, microsecond=0)
        period_label = t(chat_id, "stats_today")
    elif period == "week":
        since = now - timedelta(days=7)
        period_label = t(chat_id, "stats_week")
    else:
        since = datetime.min
        period_label = t(chat_id, "stats_all")
    lines = [t(chat_id, "stats_title", period=period_label)]
    total_done = total_skip = 0
    for key, settings in REMINDER_SETTINGS.items():
        history = stats[key]["history"]
        done = sum(1 for dt, action in history if action == "done" and dt >= since)
        skip = sum(1 for dt, action in history if action == "skip" and dt >= since)
        total = done + skip
        total_done += done
        total_skip += skip
        if total == 0:
            continue
        pct = int(done / total * 100)
        bar = "█" * (pct // 10) + "░" * (10 - pct // 10)
        name = LANG[lang]["reminders"][key]["name"]
        lines.append(f"{settings['emoji']} *{name}*\n  `{bar}` {pct}%\n  ✅ {done}   ❌ {skip}   {total}\n")
    if total_done + total_skip == 0:
        lines.append(t(chat_id, "stats_empty"))
    else:
        grand_total = total_done + total_skip
        grand_pct = int(total_done / grand_total * 100)
        lines.append("─────────────────\n" + t(chat_id, "stats_total", pct=grand_pct, done=total_done, total=grand_total))
    return "\n".join(lines)


# ─── Обработка инлайн кнопок ──────────────────────────────────────────────────
async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    data = query.data
    ud = get_user(chat_id)

    if data.startswith("toggle_"):
        key = data[7:]
        ud["selected"].discard(key) if key in ud["selected"] else ud["selected"].add(key)
        await query.edit_message_reply_markup(reply_markup=build_main_inline(chat_id))

    elif data == "start_reminders":
        if not ud["selected"]:
            await query.answer(t(chat_id, "no_selected"), show_alert=True)
            return
        _stop_jobs(chat_id)
        lines = [t(chat_id, "started")]
        for key in ud["selected"]:
            settings = REMINDER_SETTINGS[key]
            scheduler.add_job(
                send_reminder, "interval", minutes=settings["interval"],
                args=[context.application, chat_id, key],
                id=f"{chat_id}_{key}", replace_existing=True,
            )
            next_dt = datetime.now() + timedelta(minutes=settings["interval"])
            name = LANG[ud["lang"]]["reminders"][key]["name"]
            lines.append(f"{settings['emoji']} {name} — {t(chat_id, 'first_at')} *{next_dt.strftime('%H:%M')}*")
        await query.edit_message_text("\n".join(lines), parse_mode="Markdown", reply_markup=build_main_inline(chat_id))

    elif data == "stop_reminders":
        _stop_jobs(chat_id)
        await query.edit_message_text(t(chat_id, "stopped"), parse_mode="Markdown", reply_markup=build_main_inline(chat_id))

    elif data == "exit_ai":
        ud["ai_mode"] = False
        await query.edit_message_text(t(chat_id, "ai_exit_msg"))

    elif data.startswith("stats_"):
        period = data[6:]
        try:
            await query.edit_message_text(
                build_stats_text(chat_id, period), parse_mode="Markdown",
                reply_markup=build_stats_keyboard(chat_id, period)
            )
        except Exception:
            pass

    elif data == "mot_toggle":
        ud["motivation"]["enabled"] = not ud["motivation"]["enabled"]
        schedule_motivation(context.application, chat_id)
        msg = t(chat_id, "motivation_enabled") if ud["motivation"]["enabled"] else t(chat_id, "motivation_disabled")
        await query.edit_message_text(
            msg + "\n\n" + motivation_menu_text(chat_id), parse_mode="Markdown",
            reply_markup=build_motivation_keyboard(chat_id)
        )

    elif data == "mot_set_morning":
        ud["input_state"] = "mot_morning"
        await query.edit_message_text(
            f"☀️ {t(chat_id, 'motivation_enter_time')}", parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(t(chat_id, "cancel_btn"), callback_data="mot_cancel")]])
        )

    elif data == "mot_set_evening":
        ud["input_state"] = "mot_evening"
        await query.edit_message_text(
            f"🌙 {t(chat_id, 'motivation_enter_time')}", parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(t(chat_id, "cancel_btn"), callback_data="mot_cancel")]])
        )

    elif data == "mot_cancel":
        ud["input_state"] = None
        await query.edit_message_text(motivation_menu_text(chat_id), parse_mode="Markdown", reply_markup=build_motivation_keyboard(chat_id))

    elif data == "task_add":
        ud["input_state"] = "task_name"
        ud["input_data"] = {}
        await query.edit_message_text(
            t(chat_id, "add_task_step1"), parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(t(chat_id, "cancel_btn"), callback_data="task_cancel")]])
        )

    elif data == "task_cancel":
        ud["input_state"] = None
        ud["input_data"] = {}
        await query.edit_message_text(t(chat_id, "cancelled"))

    elif data.startswith("task_repeat_"):
        repeat = data[len("task_repeat_"):]
        name = ud["input_data"].get("name", "")
        time_str = ud["input_data"].get("time", "")
        ud["input_state"] = None
        task_id = str(int(datetime.now().timestamp()))
        task = {"name": name, "time": time_str, "repeat": repeat, "done": 0, "skip": 0}
        ud["custom_tasks"][task_id] = task
        schedule_custom_task(context.application, chat_id, task_id, task)
        await query.edit_message_text(
            t(chat_id, "task_added", name=name, time=time_str), parse_mode="Markdown",
            reply_markup=build_tasks_keyboard(chat_id)
        )

    elif data.startswith("task_del_"):
        task_id = data[len("task_del_"):]
        if task_id in ud["custom_tasks"]:
            del ud["custom_tasks"][task_id]
            job = scheduler.get_job(f"ctask_{chat_id}_{task_id}")
            if job:
                scheduler.remove_job(f"ctask_{chat_id}_{task_id}")
        ud_tasks = ud["custom_tasks"]
        text = (t(chat_id, "my_tasks_title") + "\n\n" + t(chat_id, "my_tasks_empty")) if not ud_tasks else \
               "\n".join([t(chat_id, "my_tasks_title") + "\n"] + [
                   t(chat_id, "task_list_item_daily" if task["repeat"] == "daily" else "task_list_item_once",
                     name=task["name"], time=task["time"]) for task in ud_tasks.values()])
        await query.edit_message_text(
            t(chat_id, "task_deleted") + "\n\n" + text, parse_mode="Markdown",
            reply_markup=build_tasks_keyboard(chat_id)
        )

    elif data.startswith("tdone_"):
        task_id = data[6:]
        task = ud["custom_tasks"].get(task_id)
        if task:
            task["done"] = task.get("done", 0) + 1
        await query.edit_message_text(t(chat_id, "task_done_msg"), parse_mode="Markdown")

    elif data.startswith("tskip_"):
        task_id = data[6:]
        task = ud["custom_tasks"].get(task_id)
        if task:
            task["skip"] = task.get("skip", 0) + 1
        await query.edit_message_text(t(chat_id, "task_skip_msg"), parse_mode="Markdown")

    elif data.startswith("done_"):
        key = data[5:]
        settings = REMINDER_SETTINGS[key]
        name = LANG[ud["lang"]]["reminders"][key]["name"]
        ud["stats"][key]["done"] += 1
        ud["stats"][key]["history"].append((datetime.now(), "done"))
        await query.edit_message_text(f"{settings['emoji']} *{name}*\n\n{t(chat_id, 'done_msg')}", parse_mode="Markdown")

    elif data.startswith("skip_"):
        key = data[5:]
        settings = REMINDER_SETTINGS[key]
        name = LANG[ud["lang"]]["reminders"][key]["name"]
        ud["stats"][key]["skip"] += 1
        ud["stats"][key]["history"].append((datetime.now(), "skip"))
        await query.edit_message_text(f"{settings['emoji']} *{name}*\n\n{t(chat_id, 'skip_msg')}", parse_mode="Markdown")


async def post_init(application):
    scheduler.start()


def main():
    app = ApplicationBuilder().token(TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("✅ Bot started! Send /start in Telegram.")
    app.run_polling()


if __name__ == "__main__":
    main()