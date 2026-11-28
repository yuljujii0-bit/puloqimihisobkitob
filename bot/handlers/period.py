"""Umumiy davr tanlash (kunlik, oylik, oy o‘rtasi, sana oralig‘i).

Hisobot/eksport bo‘limlari `ask_period(...)` ni chaqiradi; davr aniqlangach ro‘yxatdan
o‘tgan `purpose` handler'i ishga tushadi. Har bir purpose uchun rol tekshiriladi.
"""
from __future__ import annotations

from datetime import date
from typing import Awaitable, Callable

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot import keyboards as kb
from bot.config import Config
from bot.formatting import InputError, fmt_date, parse_date, parse_month
from bot.handlers.utils import FREE_TEXT, main_menu_kb, today
from bot.services import periods
from bot.services.auth import User
from bot.services.periods import Period
from bot.states import PeriodPick

router = Router(name="period")

PeriodHandler = Callable[..., Awaitable[None]]
_HANDLERS: dict[str, tuple[str, PeriodHandler]] = {}


def period_handler(purpose: str, role: str):
    def deco(func: PeriodHandler) -> PeriodHandler:
        _HANDLERS[purpose] = (role, func)
        return func
    return deco


async def ask_period(message: Message, state: FSMContext, purpose: str, ctx: dict | None = None,
                     prompt: str = "🗓 Davrni tanlang:") -> None:
    await state.set_state(PeriodPick.choose)
    await state.update_data(period_purpose=purpose, period_ctx=ctx or {})
    await message.answer(prompt, reply_markup=kb.period_kb())


async def _finish(message: Message, state: FSMContext, user: User | None, period: Period,
                  **data) -> None:
    st = await state.get_data()
    purpose = st.get("period_purpose")
    ctx = st.get("period_ctx", {})
    await state.clear()
    entry = _HANDLERS.get(purpose)
    if entry is None or user is None or user.role != entry[0]:
        await message.answer("⛔ Ruxsat yo‘q yoki sessiya eskirgan.", reply_markup=main_menu_kb(user))
        return
    await message.answer(f"🗓 Tanlangan davr: {period.label}")
    await entry[1](message=message, user=user, period=period, ctx=ctx, **data)


@router.callback_query(PeriodPick.choose, F.data.startswith("per:"))
@router.callback_query(PeriodPick.month, F.data.startswith("per:"))
async def period_choice(callback: CallbackQuery, state: FSMContext, user: User | None,
                        config: Config, **data) -> None:
    choice = callback.data.split(":", 1)[1]
    t = today(config)
    msg = callback.message
    await callback.answer()
    period: Period | None = None
    if choice == "today":
        period = periods.day(t)
    elif choice == "mtd":
        period = periods.month_to_date(t)
    elif choice == "half":
        period = periods.first_half(t)
    elif choice == "curmonth":
        period = periods.full_month(t.year, t.month)
    elif choice == "prevmonth":
        period = periods.previous_month(t)
    elif choice == "day":
        await state.set_state(PeriodPick.day)
        await msg.answer("Sanani kiriting (KK.OO.YYYY), masalan: " + fmt_date(t),
                         reply_markup=kb.cancel_kb())
        return
    elif choice == "month":
        await state.set_state(PeriodPick.month)
        await msg.answer("Oyni tanlang yoki OO.YYYY formatida yozing (masalan: "
                         f"{t.month:02d}.{t.year}):", reply_markup=kb.month_kb())
        return
    elif choice == "range":
        await state.set_state(PeriodPick.start)
        await msg.answer("Boshlang‘ich sanani kiriting (KK.OO.YYYY):", reply_markup=kb.cancel_kb())
        return
    if period is None:
        return
    await _finish(msg, state, user, period, config=config, **_pass(data))


def _pass(data: dict) -> dict:
    """Handler'larga db ni uzatamiz."""
    return {"db": data["db"]}


@router.message(PeriodPick.day, FREE_TEXT)
async def period_day(message: Message, state: FSMContext, user: User | None, config: Config,
                     **data) -> None:
    try:
        d = parse_date(message.text)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    await _finish(message, state, user, periods.day(d), config=config, **_pass(data))


@router.message(PeriodPick.month, FREE_TEXT)
async def period_month(message: Message, state: FSMContext, user: User | None, config: Config,
                       **data) -> None:
    try:
        year, month = parse_month(message.text)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    await _finish(message, state, user, periods.full_month(year, month), config=config, **_pass(data))


@router.message(PeriodPick.start, FREE_TEXT)
async def period_start(message: Message, state: FSMContext) -> None:
    try:
        d = parse_date(message.text)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    await state.update_data(range_start=d.isoformat())
    await state.set_state(PeriodPick.end)
    await message.answer("Oxirgi sanani kiriting (KK.OO.YYYY):")


@router.message(PeriodPick.end, FREE_TEXT)
async def period_end(message: Message, state: FSMContext, user: User | None, config: Config,
                     **data) -> None:
    try:
        end = parse_date(message.text)
        start = date.fromisoformat((await state.get_data())["range_start"])
        period = periods.custom(start, end)
    except InputError as e:
        await message.answer(f"❗ {e}")
        return
    await _finish(message, state, user, period, config=config, **_pass(data))
