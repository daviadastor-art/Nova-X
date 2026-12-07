"""Telegram contact-sharing helpers for one-time phone verification."""
from __future__ import annotations

import re

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def phone_request_keyboard() -> ReplyKeyboardMarkup:
    """Request the current user's own phone using Telegram's native contact button."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 مشاركة رقم هاتفي", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="اضغط الزر لمشاركة رقمك",
    )


def phone_request_text() -> str:
    return (
        "📱 <b>مشاركة رقم الهاتف مطلوبة للمتابعة</b>\n\n"
        "اضغط زر <b>مشاركة رقم هاتفي</b> بالأسفل. لازم تشارك رقم الحساب نفسه من زر تيليغرام الرسمي؛ "
        "ما منقبل رقم مكتوب يدوياً أو جهة اتصال لشخص آخر.\n\n"
        "🔒 رقمك محفوظ بملفك وما بيظهر للمستخدمين الآخرين. المشرفون المصرّح لهم فقط فيهم يشوفوه عند الحاجة، "
        "وما في خيار لتعديله أو حذفه من البوت."
    )


def normalize_contact_phone(phone_number: str | None) -> str | None:
    """Normalize harmless spacing while rejecting empty or malformed contact values."""
    value = str(phone_number or "").strip()
    if not value or len(value) > 32 or not re.fullmatch(r"\+?[0-9() .-]+", value):
        return None
    digits = re.sub(r"\D", "", value)
    if not 7 <= len(digits) <= 20:
        return None
    return value


def is_own_contact(contact, telegram_user_id) -> bool:
    """Only accept a Telegram contact explicitly tied to the sender's user ID."""
    try:
        return bool(
            contact
            and contact.user_id is not None
            and int(contact.user_id) == int(telegram_user_id)
            and normalize_contact_phone(contact.phone_number)
        )
    except (TypeError, ValueError, AttributeError):
        return False
