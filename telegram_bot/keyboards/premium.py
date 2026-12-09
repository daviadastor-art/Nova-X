"""Telegram Custom Emoji icons for buttons.

The IDs come from the supplied NewsEmoji/FinanceEmoji collections.  Telegram
renders these through ``icon_custom_emoji_id``; the wrapper falls back to a
regular button when running against an older aiogram release or an ineligible
bot account, so keyboard actions never break.
"""
from __future__ import annotations
import os
import re
from aiogram.types import InlineKeyboardButton
from telegram_bot.button_editor import (
    get_button_override,
    register_button,
    button_key,
    callback_has_dynamic_payload,
)

# Telegram only renders button custom icons for eligible bot accounts. Keep
# the familiar visible emoji by default; enable premium-only mode explicitly
# after confirming the bot owner/account eligibility.
CUSTOM_EMOJI_BUTTONS_ENABLED = os.getenv(
    "TELEGRAM_CUSTOM_EMOJI_BUTTONS", "true"
).strip().lower() in {"1", "true", "yes", "on"}

# Curated semantic choices. Finance IDs are preferred for money actions;
# NewsEmoji IDs are used for navigation/status/admin actions.
PREMIUM_EMOJI = {
    "brand": "5438496463044752972",       # ⭐
    "home": "5416041192905265756",        # 🏠
    "back": "5416117059207572332",        # ➡️
    "settings": "5341715473882955310",    # ⚙️
    "admin": "5341715473882955310",       # ⚙️
    "balance": "5287231198098117669",     # 💰 Finance
    "wallet": "5445221832074483553",      # 💼 Finance
    "deposit": "5949676517062613621",    # supplied charge emoji
    "withdraw": "5949580468708973688",   # supplied withdrawal emoji
    "payment": "5445353829304387411",    # 💳 Finance
    "success": "5206607081334906820",    # ✔️
    "cancel": "5260293700088511294",     # ⛔
    "error": "5210952531676504517",       # ❌
    "warning": "5447644880824181073",    # ⚠️
    "info": "5334544901428229844",       # ℹ️
    "gift": "5294167145079395967",       # 🛍 Finance
    "bonus": "5427168083074628963",      # 💎
    "game": "5361741454685256344",       # 🎮 legacy game icon
    "ichancy": "5949437596621872513",    # ⚡ iChancy
    "usdt": "5949309318833642148",       # USDT
    "syriatel": "5949764774345579077",   # Syriatel Cash
    "shamcash": "5949793056705224493",   # ShamCash
    "wish_money": "5427118703835625983", # User-supplied Wish Money icon
    "account": "5332724926216428039",    # 📇 Finance
    "referrals": "5271837459783638319",  # ↔️ Finance
    "leaderboard": "5440539497383087970",# 🥇
    "contest": "5461151367559141950",    # 🎉
    "support": "5443038326535759644",    # 💬
    "contact": "5253742260054409879",    # ✉️
    "guide": "5222444124698853913",      # 📖
    "website": "5447410659077661506",    # 🌐
    "download": "5406745015365943482",   # 🔽
    "confirm": "5206607081334906820",    # ✔️
    "loading": "5386367538735104399",    # 🕐
    "security": "5197288647275071607",   # 🔒 Finance
    "maintenance": "5341715473882955310",# ⚙️
    "search": "5231012545799666522",     # 🔍
    "document": "5444856076954520455",   # 🧾 Finance
    "prediction": "5310278924616356636", # 🎯 Finance
    "history": "5274055917766202507",    # 📅 Finance
    "wheel": "5859717477860122503",      # Nova-x Spin
}

# Prefixes are intentionally explicit. When Telegram accepts the premium
# icon, the matching legacy glyph is removed from the label to avoid doubles.
PREFIX_TO_ICON = {
    "✔": "success", "✅": "success", "⛔": "cancel", "❌": "error",
    "⚠": "warning", "❗": "warning", "ℹ": "info", "💰": "balance",
    "💵": "balance", "💲": "balance", "💳": "payment", "📤": "deposit",
    "📥": "withdraw", "📬": "withdraw", "🔽": "withdraw", "⬇": "withdraw", "🔼": "deposit",
    "⬆": "deposit", "🪙": "balance", "💼": "wallet", "🧧": "gift",
    "🎁": "gift", "💎": "bonus", "🎮": "game", "🕹": "game", "👾": "game",
    "👤": "account", "📇": "account", "🧭": "account", "🤝": "referrals",
    "🏆": "leaderboard", "🥇": "leaderboard", "🏅": "leaderboard",
    "🎉": "contest", "✨": "contest", "💬": "support", "📨": "contact",
    "✉": "contact", "📖": "guide", "📚": "guide", "🌐": "website",
    "🔗": "website", "📲": "download", "⚙": "settings", "🔧": "settings",
    "🔒": "security", "🔐": "security", "🛡": "security", "🔍": "search",
    "🧾": "document", "🎯": "prediction", "📅": "history", "🗓": "history",
    "🏠": "home", "🏡": "home", "↩": "back", "➡": "back", "🔄": "loading",
    "⏳": "loading", "🕒": "loading", "🕐": "loading", "🧪": "maintenance",
    "🎟": "gift", "🗂": "guide", "📌": "info", "🔻": "withdraw", "🔁": "loading",
    "🧑‍💼": "account", "🛠": "settings", "◈": "brand",
}

# Longest-first avoids matching a short prefix inside a compound emoji.
_PREFIXES = sorted(PREFIX_TO_ICON, key=len, reverse=True)
def _icon_for_text(text: object) -> str | None:
    value = str(text or "")
    lowered = value.lower()
    # Supplied payment icons take priority over generic deposit/withdraw icons.
    if "usdt" in lowered:
        return PREMIUM_EMOJI["usdt"]
    if "syriatel" in lowered or "سيريتل" in value:
        return PREMIUM_EMOJI["syriatel"]
    if "sham cash" in lowered or "shamcash" in lowered or "شام كاش" in value:
        return PREMIUM_EMOJI["shamcash"]
    if "wish money" in lowered or "ويش موني" in value:
        return PREMIUM_EMOJI["wish_money"]
    # Provider-specific icons above take priority. Bot/game charge buttons use
    # the supplied iChancy lightning custom emoji instead of a text ⚡ glyph.
    if "شحن" in value or "إيداع" in value:
        if "البوت" in value or "اللعبة" in value or "ichancy" in lowered:
            return PREMIUM_EMOJI["ichancy"]
        return PREMIUM_EMOJI["deposit"]
    if "حساب ichancy" in lowered or "ألعاب ichancy" in lowered:
        return PREMIUM_EMOJI["ichancy"]
    # Arabic labels are commonly written with spelling variants; classify
    # actions by meaning before falling back to their visible leading glyph.
    if any(word in value for word in ("شحن", "إيداع", "ايداع", "إضافة رصيد", "اضافة رصيد")):
        return PREMIUM_EMOJI["deposit"]
    if any(word in value for word in ("سحب", "تحويل للخارج")):
        return PREMIUM_EMOJI["withdraw"]
    if any(word in value for word in ("إحالة", "احالة", "الإحالات", "الاحالات", "دعوة الأصدقاء")):
        return PREMIUM_EMOJI["referrals"]
    if any(word in value for word in ("سجل", "تاريخ", "العمليات السابقة")):
        return PREMIUM_EMOJI["history"]
    if any(word in value for word in ("دعم", "مساعدة", "مساعد")):
        return PREMIUM_EMOJI["support"]
    if any(word in value for word in ("تواصل", "رسالة", "اتصل بنا", "راسلنا")):
        return PREMIUM_EMOJI["contact"]
    if any(word in value for word in ("حذف", "إلغاء", "الغاء", "رفض", "إغلاق", "اغلاق")):
        return PREMIUM_EMOJI["cancel"]
    if any(word in value for word in ("تأكيد", "تاكيد", "موافق", "اعتماد", "إرسال", "ارسال", "إنشاء", "انشاء")):
        return PREMIUM_EMOJI["confirm"]
    if any(word in value for word in ("الرئيسية", "عودة", "رجوع", "تنقل", "القائمة")):
        return PREMIUM_EMOJI["home"]
    if any(word in value for word in ("الشروط", "شرح", "شروحات", "دليل", "تعليمات")):
        return PREMIUM_EMOJI["guide"]
    for prefix in _PREFIXES:
        if value.lstrip().startswith(prefix):
            return PREMIUM_EMOJI[PREFIX_TO_ICON[prefix]]
    if any(x in lowered for x in ("تأكيد", "تاكيد", "موافق", "اعتماد", "إرسال", "ارسال", "إنشاء", "انشاء")):
        return PREMIUM_EMOJI["confirm"]
    if any(x in value for x in ("إلغاء", "الغاء", "رفض", "إغلاق", "اغلاق", "حذف")):
        return PREMIUM_EMOJI["cancel"]
    return None

def _remove_icon_prefix(text: str) -> str:
    """Remove only the mapped leading glyph, including variation selectors."""
    value = text.lstrip()
    for prefix in _PREFIXES:
        if value.startswith(prefix):
            rest = value[len(prefix):].lstrip("\ufe0f\u200d\u20e3")
            return rest.lstrip()
    return text


def _is_ichancy_transfer_label(text: str) -> bool:
    value = str(text or "")
    lowered = value.lower()
    return (
        ("شحن" in value or "سحب" in value)
        and ("اللعبة" in value or "ichancy" in lowered)
    )

# Telegram (Bot API 9.4+) accepts only these three colors; "default" is not a
# valid value, so every button gets one of them and none stays uncolored.
VALID_BUTTON_STYLES = ("primary", "success", "danger")

_BACK_WORDS = ("الرئيسية", "عودة", "العودة", "رجوع", "الرجوع", "القائمة")
_CANCEL_WORDS = ("إلغاء", "الغاء", "رفض", "حذف", "إغلاق", "اغلاق", "إيقاف", "ايقاف", "حظر", "إنهاء", "انهاء")
_CONFIRM_WORDS = (
    "شحن", "إيداع", "ايداع", "تأكيد", "تاكيد", "موافق", "اعتماد", "إنشاء", "انشاء",
    "إهداء", "اهداء", "العروض", "مسابقات", "مسابقة", "تحميل", "إرسال", "ارسال",
    "تفعيل", "استخدام كود", "استرداد", "شراء", "ابدأ", "ابدا", "تسجيل", "حفظ", "Nova-x Spin",
    "المساعد الذكي", "سؤال جديد", "سؤال آخر", "فتح Nova-x Spin",
)
_WITHDRAW_WORDS = ("سحب", "تحويل للخارج")
# Callback hints are matched as whole tokens (split on non-alphanumerics) so that
# e.g. "gift_send" never matches "end" and "bank" never matches "ban".
_CANCEL_CALLBACK_TOKENS = frozenset({"cancel", "reject", "delete", "close", "ban", "stop"})
_CONFIRM_CALLBACK_TOKENS = frozenset({
    "deposit", "accept", "confirm", "create", "redeem", "offers", "offer", "submit",
    "wheel", "buy", "approve", "save", "start", "ai",
})


def _button_style(text: object, kwargs: dict) -> str:
    """Pick a Telegram-native color for every button by action family.

    green  (success): money-in, confirmation, creation, rewards, AI
    red    (danger):  withdrawals, cancel / reject / delete
    blue   (primary): navigation, information, links, menus (the default)
    """
    explicit = kwargs.get("style")
    if explicit in VALID_BUTTON_STYLES:
        return explicit
    value = str(text or "")
    callback = str(kwargs.get("callback_data") or "").lower()
    callback_tokens = set(re.split(r"[^a-z0-9]+", callback)) - {""}

    # Navigation always stays calm blue, even if the label mentions an action.
    if callback in {"back_to_main_menu", "main_menu"} or callback.startswith("back"):
        return "primary"
    if any(word in value for word in _BACK_WORDS) and not any(w in value for w in _WITHDRAW_WORDS):
        return "primary"

    if any(word in value for word in _CANCEL_WORDS) or (callback_tokens & _CANCEL_CALLBACK_TOKENS):
        return "danger"
    if any(word in value for word in _CONFIRM_WORDS):
        return "success"
    if any(word in value for word in _WITHDRAW_WORDS) or "withdraw" in callback:
        return "danger"
    if "gift_send" in callback or (callback_tokens & _CONFIRM_CALLBACK_TOKENS):
        return "success"
    return "primary"


def premium_button(*, text: str, **kwargs):
    """Build a button with a premium icon when Telegram/aiogram supports it."""
    base_key, callback = button_key(
        callback=kwargs.get("callback_data"),
        url=kwargs.get("url"),
        web_app=kwargs.get("web_app"),
    )
    base_text = str(text)
    base_style = _button_style(text, kwargs)
    base_icon_id = kwargs.get("icon_custom_emoji_id") or _icon_for_text(base_text)
    register_button(
        base_key,
        base_text,
        base_style,
        text_editable=not callback_has_dynamic_payload(callback),
        icon_custom_emoji_id=base_icon_id,
    )
    override = get_button_override(base_key)
    if "text" in override:
        text = override["text"]
        kwargs.pop("icon_custom_emoji_id", None)
    if "icon_custom_emoji_id" in override:
        kwargs.pop("icon_custom_emoji_id", None)
        requested_icon = override["icon_custom_emoji_id"] or _icon_for_text(text)
    else:
        requested_icon = kwargs.pop("icon_custom_emoji_id", None) or base_icon_id or _icon_for_text(text)
    icon_id = requested_icon if CUSTOM_EMOJI_BUTTONS_ENABLED else None
    kwargs["style"] = override.get("style", base_style)
    if icon_id:
        try:
            # Keep the old visible emoji on these two game actions; Telegram
            # adds the supplied lightning custom icon alongside it.
            button_text = str(text) if _is_ichancy_transfer_label(str(text)) else _remove_icon_prefix(str(text))
            return InlineKeyboardButton(
                text=button_text,
                icon_custom_emoji_id=icon_id,
                **kwargs,
            )
        except (TypeError, ValueError):
            # Older aiogram or an API model without Bot API 9.4 support.
            kwargs.pop("style", None)
            pass
    try:
        return InlineKeyboardButton(text=text, **kwargs)
    except (TypeError, ValueError):
        # Preserve action compatibility if style is unsupported by an older model.
        kwargs.pop("style", None)
        return InlineKeyboardButton(text=text, **kwargs)
