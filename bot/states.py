from aiogram.fsm.state import State, StatesGroup


class Income(StatesGroup):
    amount = State()
    comment = State()


class Expense(StatesGroup):
    category = State()
    amount = State()
    comment = State()


class DebtTake(StatesGroup):
    amount = State()
    party = State()
    comment = State()


class DebtGive(StatesGroup):
    amount = State()
    party = State()
    comment = State()


class DebtPay(StatesGroup):
    choose = State()
    amount = State()


class PeriodPick(StatesGroup):
    choose = State()
    day = State()
    month = State()
    start = State()
    end = State()


class ExportFlow(StatesGroup):
    fmt = State()
