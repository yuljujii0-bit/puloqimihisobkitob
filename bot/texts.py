"""Bot interfeysidagi barcha matnlar, tugmalar va kategoriyalar (o‘zbek, lotin)."""

# --- Start ---

# --- Umumiy ---
BTN_CANCEL = "❌ Bekor qilish"
BTN_BACK = "⬅️ Orqaga"
BTN_SKIP = "Izohsiz"

# --- Rahbar menyusi ---
BTN_INCOME = "Kirim qo‘shish"
BTN_EXPENSE = "Chiqim qo‘shish"
BTN_DEBTS = "Qarzlarim"
BTN_BALANCE = "Balans"
BTN_REPORT = "Hisobot"

# --- Qarzlar ---
BTN_DEBT_TAKE = "Qarz oldim"
BTN_DEBT_GIVE = "Qarz berdim"
BTN_DEBT_PAY = "Qarz to‘lash"
BTN_DEBT_LIST = "Qarzlar ro‘yxati"

# --- Hisobot ---
BTN_REPORT_VIEW = "Hisobotni ko‘rish"
BTN_EXPORT_OWN = "Hisobotni yuklash"

# --- Rahbar chiqim kategoriyalari ---
ADMIN_EXPENSE_CATEGORIES: dict[str, str] = {
    "gas": "Gaz",
    "electricity": "Svet / elektr",
    "water": "Suv",
    "food": "Oziq-ovqat",
    "car": "Mashina",
    "self": "O‘zimga",
    "wife": "Xotinimga",
    "mother": "Onamga",
    "kids_edu": "Bolalarim o‘qishiga",
    "charity": "Ehsonga",
    "other": "Boshqa",
}

# --- Operatsiya turlari ---
OP_TYPES: dict[str, str] = {
    "income": "Kirim",
    "expense": "Chiqim",
    "debt_taken": "Qarz olindi",
    "debt_given": "Qarz berildi",
    "debt_repay": "Qarz to‘landi",
    "debt_return": "Qarz qaytdi",
}

DEBT_STATUS: dict[str, str] = {
    "open": "Ochiq",
    "partial": "Qisman to‘langan",
    "closed": "To‘langan / Yopilgan",
}


# Olib tashlangan kategoriyalar: eski yozuvlar tarix va hisobotlarda shu nom bilan ko‘rinadi
LEGACY_EXPENSE_CATEGORIES: dict[str, str] = {
    "rent": "Arenda",
}


def admin_category_label(category: str | None) -> str:
    if not category:
        return ""
    return ADMIN_EXPENSE_CATEGORIES.get(category) or LEGACY_EXPENSE_CATEGORIES.get(category, category)
