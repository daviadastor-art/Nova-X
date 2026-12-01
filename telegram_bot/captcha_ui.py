"""واجهة الكابتشا: الكابشن، الإرسال، التحديث، والانتقال للخطوة التالية.

موضوعة بملف مستقل لتفادي الاستيراد الدائري بين الميدلوير والـ handlers.
"""
from __future__ import annotations

import asyncio
import html
import logging

from aiogram.types import BufferedInputFile, InputMediaPhoto

from telegram_bot.middlewares import captcha as cap

logger = logging.getLogger(__name__)


def captcha_caption(telegram_id: str, note: str | None = None) -> str:
    state = cap.get_captcha_state(telegram_id) or {}
    if state.get('kind') == 'math':
        task = "🧮 <b>المطلوب:</b> احسب نتيجة المعادلة الظاهرة بالصورة، وأرسل الجواب كرقم."
        example = "مثال: إذا كانت المعادلة <code>3 + 4 = ?</code> أرسل <code>7</code>"
    else:
        task = "✍️ <b>المطلوب:</b> اكتب الرمز الظاهر بالصورة تماماً كما هو."
        example = "الأحرف الصغيرة مقبولة، والمسافات ما بتفرق."
    head = f"{note}\n\n" if note else ""
    return (
        f"{head}"
        "🛡️ <b>التحقق الأمني</b>\n"
        "خطوة سريعة نتأكد فيها إنك مستخدم حقيقي.\n\n"
        f"<blockquote>{task}\n{example}</blockquote>\n"
        "⏱️ الصلاحية: ٥ دقائق  •  ⚠️ ٣ محاولات بالدقيقة\n"
        "🔄 ما قدرت تقرأها؟ اضغط «صورة جديدة»."
    )


def get_captcha_prompt_text(telegram_id: str, note: str | None = None) -> str:
    """نص الكابتشا (للتوافق مع بقية الكود)."""
    return captcha_caption(telegram_id, note)


async def _render(telegram_id: str) -> bytes | None:
    return await asyncio.to_thread(cap.render_current_image, telegram_id)


async def send_captcha(bot, chat_id: int, telegram_id: str, note: str | None = None, fresh: bool = False):
    """يرسل صورة الكابتشا. fresh=True يولّد تحدياً جديداً دائماً."""
    from telegram_bot.keyboards.inline import get_captcha_keyboard

    if fresh or cap.captcha_needs_refresh(telegram_id):
        cap.start_captcha(telegram_id)
    png = await _render(telegram_id)
    if png is None:
        return None
    sent = await bot.send_photo(
        chat_id=chat_id,
        photo=BufferedInputFile(png, filename="verify.png"),
        caption=captcha_caption(telegram_id, note),
        reply_markup=get_captcha_keyboard(),
        parse_mode="HTML",
    )
    state = cap.get_captcha_state(telegram_id)
    if state is not None:
        state['chat_id'] = chat_id
        state['msg_id'] = sent.message_id
    return sent


async def refresh_captcha_message(message, telegram_id: str, note: str | None = None):
    """يستبدل صورة رسالة الكابتشا بتحدٍّ جديد (زر 🔄)."""
    from telegram_bot.keyboards.inline import get_captcha_keyboard

    cap.regenerate_captcha(telegram_id)
    png = await _render(telegram_id)
    try:
        await message.edit_media(
            media=InputMediaPhoto(
                media=BufferedInputFile(png, filename="verify.png"),
                caption=captcha_caption(telegram_id, note),
                parse_mode="HTML",
            ),
            reply_markup=get_captcha_keyboard(),
        )
        state = cap.get_captcha_state(telegram_id)
        if state is not None:
            state['chat_id'] = message.chat.id
            state['msg_id'] = message.message_id
    except Exception:
        # الرسالة قديمة أو ليست صورة (أزرار قديمة): أرسل صورة جديدة.
        await send_captcha(message.bot, message.chat.id, telegram_id, note=note)


async def delete_captcha_message(bot, telegram_id: str):
    state = cap.get_captcha_state(telegram_id) or {}
    chat_id, msg_id = state.get('chat_id'), state.get('msg_id')
    if chat_id and msg_id:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except Exception:
            pass
        state.pop('msg_id', None)


async def proceed_after_captcha(bot, chat_id: int, telegram_id: str):
    """بعد حل الكابتشا: الاشتراك الإجباري أولاً، ثم الشروط."""
    from telegram_bot.keyboards.inline import get_terms_keyboard
    from telegram_bot.middlewares.terms_check import (
        get_force_subscription_keyboard,
        get_force_subscription_text,
        get_terms_text,
        is_force_subscribed,
    )

    await delete_captcha_message(bot, telegram_id)
    done = "✅ <b>تم التحقق بنجاح</b> — أهلاً فيك! 🎉"
    if not await is_force_subscribed(bot, telegram_id):
        await bot.send_message(
            chat_id,
            f"{done}\n\n{get_force_subscription_text()}",
            reply_markup=get_force_subscription_keyboard(),
            parse_mode="HTML",
        )
        return
    await bot.send_message(
        chat_id,
        f"{done}\n\n{get_terms_text()}",
        reply_markup=get_terms_keyboard(),
        parse_mode="HTML",
    )


def format_wait(seconds) -> str:
    return html.escape(str(max(int(seconds), 1)))
