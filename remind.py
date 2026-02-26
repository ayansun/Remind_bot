import logging
from datetime import datetime, timedelta
from collections import defaultdict
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler,
    ContextTypes
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

TOKEN = "8348412858:AAGy9AqtiiQzmau7DJbX-phPUaCScmIU7JI"

logging.basicConfig(level=logging.WARNING)
scheduler = AsyncIOScheduler()

# ─── Все доступные напоминания ────────────────────────────────────────────────
ALL_REMINDERS = {
    "water":   {"emoji": "💧", "name": "Вода",      "text": "Время выпить стакан воды! 🫗",                              "interval": 60},
    "stretch": {"emoji": "🧘", "name": "Растяжка",  "text": "Сделай растяжку — потянись 2 минуты 🤸",                   "interval": 90},
    "eyes":    {"emoji": "👀", "name": "Глаза",     "text": "Правило 20-20-20: посмотри вдаль 20 секунд 🌿",            "interval": 20},
    "posture": {"emoji": "🪑", "name": "Осанка",    "text": "Проверь осанку — выпрями спину и расправь плечи! 💪",      "interval": 45},
    "walk":    {"emoji": "🚶", "name": "Ходьба",    "text": "Встань и пройдись пару минут, разомни ноги! 👟",           "interval": 120},
    "breath":  {"emoji": "🌬️", "name": "Дыхание",  "text": "Сделай 5 медленных глубоких вдохов-выдохов 😮‍💨",           "interval": 60},
    "sleep":   {"emoji": "😴", "name": "Сон",       "text": "Начинай готовиться ко сну — выключай экраны 🌙",           "interval": 30},
    "tasks":   {"emoji": "📋", "name": "Задачи",    "text": "Просмотри список задач — всё ли идёт по плану? ✅",        "interval": 120},
}

# ─── Хранилище данных пользователей ──────────────────────────────────────────
# user_data[chat_id] = {
#   "selected": set of keys,
#   "stats": { key: {"done": int, "skip": int, "history": [(dt, "done"|"skip"), ...]} }
# }
user_data: dict[int, dict] = {}


def get_user(chat_id: int) -> dict:
    if chat_id not in user_data:
        user_data[chat_id] = {
            "selected": set(),
            "stats": defaultdict(lambda: {"done": 0, "skip": 0, "history": []})
        }
    return user_data[chat_id]


# ─── Клавиатура главного меню ─────────────────────────────────────────────────
def build_main_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    selected = get_user(chat_id)["selected"]
    rows = []
    for key, info in ALL_REMINDERS.items():
        mark = "✅" if key in selected else "◻️"
        rows.append([InlineKeyboardButton(
            f"{mark} {info['emoji']} {info['name']} — каждые {info['interval']} мин",
            callback_data=f"toggle_{key}"
        )])
    rows.append([
        InlineKeyboardButton("▶️ Запустить", callback_data="start_reminders"),
        InlineKeyboardButton("⏹ Остановить", callback_data="stop_reminders"),
    ])
    rows.append([
        InlineKeyboardButton("📊 Статус",     callback_data="status"),
        InlineKeyboardButton("🏆 Статистика", callback_data="stats_today"),
    ])
    return InlineKeyboardMarkup(rows)


# ─── Клавиатура "сделал / пропустил" в уведомлении ───────────────────────────
def build_action_keyboard(key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Сделал",    callback_data=f"done_{key}"),
        InlineKeyboardButton("❌ Пропустил", callback_data=f"skip_{key}"),
    ]])


# ─── Клавиатура статистики (переключение периодов) ───────────────────────────
def build_stats_keyboard(period: str) -> InlineKeyboardMarkup:
    periods = [("Сегодня", "today"), ("Неделя", "week"), ("Всё время", "all")]
    buttons = []
    for label, p in periods:
        mark = "▸ " if p == period else ""
        buttons.append(InlineKeyboardButton(f"{mark}{label}", callback_data=f"stats_{p}"))
    return InlineKeyboardMarkup([buttons, [InlineKeyboardButton("← Назад", callback_data="back_menu")]])


# ─── /start ───────────────────────────────────────────────────────────────────
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    get_user(chat_id)
    await update.message.reply_text(
        "👋 Привет! Я бот-напоминалка.\n\n"
        "Выбери нужные напоминания ниже, затем нажми *▶️ Запустить*.\n"
        "Когда придёт уведомление — отметь, выполнил ли ты его.\n"
        "Всю статистику смотри в 🏆 *Статистика*.",
        parse_mode="Markdown",
        reply_markup=build_main_keyboard(chat_id)
    )


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    get_user(chat_id)
    await update.message.reply_text("⚙️ Меню:", reply_markup=build_main_keyboard(chat_id))


# ─── Отправка напоминания ─────────────────────────────────────────────────────
async def send_reminder(app, chat_id: int, key: str):
    info = ALL_REMINDERS[key]
    text = (
        f"{info['emoji']} *{info['name']}*\n\n"
        f"{info['text']}\n\n"
        f"_Как прошло?_"
    )
    await app.bot.send_message(
        chat_id=chat_id,
        text=text,
        parse_mode="Markdown",
        reply_markup=build_action_keyboard(key)
    )


# ─── Остановка задач пользователя ────────────────────────────────────────────
def _stop_jobs(chat_id: int):
    for key in ALL_REMINDERS:
        job = scheduler.get_job(f"{chat_id}_{key}")
        if job:
            scheduler.remove_job(f"{chat_id}_{key}")


# ─── Формирование текста статистики ──────────────────────────────────────────
def build_stats_text(chat_id: int, period: str) -> str:
    stats = get_user(chat_id)["stats"]
    now = datetime.now()

    if period == "today":
        since = now.replace(hour=0, minute=0, second=0, microsecond=0)
        period_label = "Сегодня"
    elif period == "week":
        since = now - timedelta(days=7)
        period_label = "За последние 7 дней"
    else:
        since = datetime.min
        period_label = "За всё время"

    lines = [f"🏆 *Статистика — {period_label}*\n"]
    total_done = total_skip = 0

    for key, info in ALL_REMINDERS.items():
        history = stats[key]["history"]
        done = sum(1 for dt, action in history if action == "done" and dt >= since)
        skip = sum(1 for dt, action in history if action == "skip" and dt >= since)
        total = done + skip
        total_done += done
        total_skip += skip

        if total == 0:
            continue

        pct = int(done / total * 100)
        bar_filled = pct // 10
        bar = "█" * bar_filled + "░" * (10 - bar_filled)

        lines.append(
            f"{info['emoji']} *{info['name']}*\n"
            f"  `{bar}` {pct}%\n"
            f"  ✅ {done}   ❌ {skip}   всего: {total}\n"
        )

    if total_done + total_skip == 0:
        lines.append("_Пока нет данных._\n_Запусти напоминания и отмечай выполнение!_")
    else:
        grand_total = total_done + total_skip
        grand_pct = int(total_done / grand_total * 100)
        lines.append(f"─────────────────\n*Итого: {grand_pct}% выполнено* ({total_done} из {grand_total})")

    return "\n".join(lines)


# ─── Обработка всех нажатий ───────────────────────────────────────────────────
async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    data = query.data
    ud = get_user(chat_id)

    # ── Включить/выключить категорию ──
    if data.startswith("toggle_"):
        key = data[7:]
        if key in ud["selected"]:
            ud["selected"].discard(key)
        else:
            ud["selected"].add(key)
        await query.edit_message_reply_markup(reply_markup=build_main_keyboard(chat_id))

    # ── Запустить ──
    elif data == "start_reminders":
        if not ud["selected"]:
            await query.answer("⚠️ Сначала выбери хотя бы одно напоминание!", show_alert=True)
            return
        _stop_jobs(chat_id)
        lines = ["✅ *Напоминания запущены!*\n"]
        for key in ud["selected"]:
            info = ALL_REMINDERS[key]
            scheduler.add_job(
                send_reminder, "interval",
                minutes=info["interval"],
                args=[context.application, chat_id, key],
                id=f"{chat_id}_{key}",
                replace_existing=True,
            )
            next_dt = datetime.now() + timedelta(minutes=info["interval"])
            lines.append(f"{info['emoji']} {info['name']} — первое в *{next_dt.strftime('%H:%M')}*")
        await query.edit_message_text(
            "\n".join(lines), parse_mode="Markdown",
            reply_markup=build_main_keyboard(chat_id)
        )

    # ── Остановить ──
    elif data == "stop_reminders":
        _stop_jobs(chat_id)
        await query.edit_message_text(
            "⏹ *Напоминания остановлены.*\n\nНажми ▶️ Запустить чтобы включить снова.",
            parse_mode="Markdown",
            reply_markup=build_main_keyboard(chat_id)
        )

    # ── Статус ──
    elif data == "status":
        selected = ud["selected"]
        if not selected:
            await query.answer("Ни одно напоминание не выбрано.", show_alert=True)
            return
        lines = ["📊 *Следующие уведомления:*\n"]
        for key in selected:
            info = ALL_REMINDERS[key]
            job = scheduler.get_job(f"{chat_id}_{key}")
            if job and job.next_run_time:
                t = job.next_run_time.strftime("%H:%M")
                lines.append(f"{info['emoji']} {info['name']} — в *{t}*")
            else:
                lines.append(f"{info['emoji']} {info['name']} — ⏸ не запущено")
        await query.edit_message_text(
            "\n".join(lines), parse_mode="Markdown",
            reply_markup=build_main_keyboard(chat_id)
        )

    # ── Статистика ──
    elif data.startswith("stats_"):
        period = data[6:]
        text = build_stats_text(chat_id, period)
        try:
            await query.edit_message_text(
                text, parse_mode="Markdown",
                reply_markup=build_stats_keyboard(period)
            )
        except Exception:
            pass

    # ── Назад в меню ──
    elif data == "back_menu":
        await query.edit_message_text(
            "⚙️ Меню:", reply_markup=build_main_keyboard(chat_id)
        )

    # ── Отметить "Сделал" ──
    elif data.startswith("done_"):
        key = data[5:]
        info = ALL_REMINDERS[key]
        ud["stats"][key]["done"] += 1
        ud["stats"][key]["history"].append((datetime.now(), "done"))
        await query.edit_message_text(
            f"{info['emoji']} *{info['name']}*\n\n"
            f"✅ Отлично, так держать! Записано в статистику 🎉",
            parse_mode="Markdown"
        )

    # ── Отметить "Пропустил" ──
    elif data.startswith("skip_"):
        key = data[5:]
        info = ALL_REMINDERS[key]
        ud["stats"][key]["skip"] += 1
        ud["stats"][key]["history"].append((datetime.now(), "skip"))
        await query.edit_message_text(
            f"{info['emoji']} *{info['name']}*\n\n"
            f"❌ Ничего страшного, в следующий раз получится! Записано в статистику.",
            parse_mode="Markdown"
        )


# ─── post_init ────────────────────────────────────────────────────────────────
async def post_init(application):
    scheduler.start()


# ─── main ─────────────────────────────────────────────────────────────────────
def main():
    app = ApplicationBuilder().token(TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CallbackQueryHandler(handle_callback))
    print("✅ Бот запущен! Напиши /start в Telegram.")
    app.run_polling()


if __name__ == "__main__":
    main()