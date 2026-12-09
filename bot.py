"""ربات تلگرام سماد (python-telegram-bot نسخه‌ی 20 به بالا).

دستورها:
  /profile                 اطلاعات پروفایل و اعتبار
  /week                    رزروها و برنامه‌ی هفته‌ی جاری و آینده
  /reserve <program_id>    رزرو (با تأیید «بله / خیر»)
  /cancel <reserve_id>     لغو رزرو (با تأیید «بله / خیر»)
فقط چتی که TELEGRAM_CHAT_ID است اجازه‌ی استفاده دارد.
"""
from __future__ import annotations

import logging
import os
from collections import defaultdict
from functools import wraps

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from samad_client import (
    Program,
    Reserve,
    SamadClient,
    SamadError,
    TokenExpiredError,
    WeekOverview,
)

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("bot")

ALLOWED_CHAT_ID = int(os.environ["TELEGRAM_CHAT_ID"])
TOKEN_EXPIRED_TEXT = "⚠️ توکن سماد منقضی شده، لطفاً آپدیتش کن."


# ------------------------------------------------------------ کمکی‌ها
def money(value: int | None) -> str:
    return f"{value:,}" if isinstance(value, int) else "؟"


def describe_error(exc: Exception) -> str:
    if isinstance(exc, TokenExpiredError):
        return TOKEN_EXPIRED_TEXT
    if isinstance(exc, SamadError):  # شامل خطای منطقی با messageFa و خطاهای پیش‌بررسی
        return f"❌ {exc}"
    if isinstance(exc, ValueError):
        return "❌ ورودی نامعتبر است."
    log.exception("خطای پیش‌بینی‌نشده", exc_info=exc)
    return "❌ خطای پیش‌بینی‌نشده؛ لاگ ربات را ببین."


def program_details(p: Program) -> str:
    return (
        f"📅 تاریخ: {p.date}\n"
        f"🕐 وعده: {p.meal_type_name}\n"
        f"🍲 غذا: {p.food_name} ({p.food_type_title})\n"
        f"💰 قیمت: {money(p.price)}\n"
        f"program_id: {p.program_id}"
    )


def week_text(ov: WeekOverview) -> str:
    by_day: dict[str, list[Program]] = defaultdict(list)
    for p in ov.programs:
        by_day[p.date].append(p)
    lines = [f"━━ هفته‌ی {ov.week_start} ━━"]
    if not by_day:
        lines.append("برنامه‌ای نیست.")
    for day in sorted(by_day):
        lines.append(f"\n📅 {day}")
        for p in by_day[day]:
            r = ov.reserve_for_program(p.program_id)
            if r:
                lock = " 🔒" if p.cancel_rule_violated else ""
                status = f"✅ رزرو شده (reserve_id={r.reserve_id}){lock}"
            elif p.reserve_rule_violated:
                status = "⛔ غیرقابل رزرو"
            else:
                status = "🟢 قابل رزرو"
            lines.append(
                f"• {p.meal_type_name} | {p.food_name} | {money(p.price)}\n"
                f"   {status} | program_id={p.program_id}"
            )
    return "\n".join(lines)


def split_message(text: str, limit: int = 3800) -> list[str]:
    chunks, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > limit and cur:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        chunks.append(cur)
    return chunks


def confirm_keyboard(action: str, item_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[
            InlineKeyboardButton("✅ بله", callback_data=f"{action}:y:{item_id}"),
            InlineKeyboardButton("❌ خیر", callback_data=f"{action}:n:{item_id}"),
        ]]
    )


def owner_only(handler):
    """فقط چت مجاز؛ کلاینت را تزریق می‌کند و خطاها را به پیام تبدیل می‌کند."""

    @wraps(handler)
    async def wrapper(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        chat = update.effective_chat
        if chat is None or chat.id != ALLOWED_CHAT_ID:
            return
        client: SamadClient = ctx.application.bot_data["samad"]
        try:
            await handler(update, ctx, client)
        except Exception as exc:  # noqa: BLE001
            await ctx.bot.send_message(chat.id, describe_error(exc))

    return wrapper


def parse_id_arg(ctx: ContextTypes.DEFAULT_TYPE) -> int:
    if len(ctx.args) != 1 or not ctx.args[0].isdigit():
        raise ValueError
    return int(ctx.args[0])


# ------------------------------------------------------------- دستورها
@owner_only
async def profile_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE, client: SamadClient):
    data = await client.get_profile()
    await update.message.reply_text(str(data)[:3500])


@owner_only
async def week_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE, client: SamadClient):
    overviews = await client.get_overviews()  # هفته‌ی جاری و آینده
    for ov in overviews:
        for chunk in split_message(week_text(ov)):
            await update.message.reply_text(chunk)


@owner_only
async def reserve_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE, client: SamadClient):
    program_id = parse_id_arg(ctx)
    overview, program = await client.find_program(program_id)
    if program.reserve_rule_violated:
        await update.message.reply_text("⛔ رزرو این غذا مجاز نیست (reserveRuleViolated).\n\n" + program_details(program))
        return
    text = "🍽 رزرو این غذا انجام شود؟\n\n" + program_details(program)
    existing = overview.reserve_for_program(program_id)
    if existing:
        text += f"\n\n⚠️ قبلاً رزرو شده (reserve_id={existing.reserve_id})."
    await update.message.reply_text(text + "\n\nمطمئنی؟", reply_markup=confirm_keyboard("rsv", program_id))


@owner_only
async def cancel_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE, client: SamadClient):
    reserve_id = parse_id_arg(ctx)
    overview, reserve = await client.find_reserve(reserve_id)
    program = overview.program(reserve.program_id)
    if program is not None and program.cancel_rule_violated:
        await update.message.reply_text("⛔ لغو این رزرو مجاز نیست (cancelRuleViolated).\n\n" + program_details(program))
        return
    text = (
        "🗑 این رزرو لغو شود؟\n\n"
        f"📅 تاریخ: {reserve.program_date} ({reserve.program_date_fa})\n"
        f"🍲 غذا: {reserve.food_names}\n"
        f"💰 قیمت: {money(reserve.price)}\n"
        f"reserve_id: {reserve.reserve_id}"
    )
    await update.message.reply_text(text + "\n\nمطمئنی؟", reply_markup=confirm_keyboard("cnl", reserve_id))


@owner_only
async def confirm_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE, client: SamadClient):
    query = update.callback_query
    await query.answer()
    action, choice, raw_id = query.data.split(":")
    item_id = int(raw_id)

    if choice == "n":
        await query.edit_message_text("انصراف داده شد؛ هیچ تغییری انجام نشد.")
        return

    # ویرایش پیام، دکمه‌ها را برمی‌دارد و از دوبار کلیک جلوگیری می‌کند
    await query.edit_message_text("⏳ در حال انجام...")
    try:
        if action == "rsv":
            res = await client.reserve_food(item_id)  # قوانین دوباره با داده‌ی تازه بررسی می‌شود
            text = f"✅ {res.message_fa}\nreserve_id جدید: {res.reserve_id}"
        else:
            res = await client.cancel_reserve(item_id)
            text = f"✅ {res.message_fa}\nreserve_id لغوشده: {res.reserve_id}"
    except Exception as exc:  # noqa: BLE001
        text = describe_error(exc)
    await query.edit_message_text(text)


# --------------------------------------------------------------- اجرا
async def post_init(app: Application) -> None:
    app.bot_data["samad"] = SamadClient.from_env()


async def post_shutdown(app: Application) -> None:
    await app.bot_data["samad"].aclose()


def main() -> None:
    app = (
        Application.builder()
        .token(os.environ["TELEGRAM_BOT_TOKEN"])
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.add_handler(CommandHandler("profile", profile_cmd))
    app.add_handler(CommandHandler("week", week_cmd))
    app.add_handler(CommandHandler("reserve", reserve_cmd))
    app.add_handler(CommandHandler("cancel", cancel_cmd))
    app.add_handler(CallbackQueryHandler(confirm_cb, pattern=r"^(rsv|cnl):[yn]:\d+$"))
    app.run_polling()


if __name__ == "__main__":
    main()
