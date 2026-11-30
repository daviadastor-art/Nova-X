from telegram_bot.keyboards.premium import premium_button, PREMIUM_EMOJI
import asyncio
import html
import logging
import re
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, ReactionTypeEmoji
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import Command, CommandObject
from config import settings
from config.currency import format_new
import database.repository as repo
from telegram_bot.keyboards.inline import (
    get_main_menu_keyboard,
    get_terms_keyboard,
    get_captcha_keyboard,
    get_captcha_revealed_keyboard,
)
from telegram_bot.middlewares.terms_check import (
    get_terms_text,
    is_force_subscribed,
    invalidate_subscription_cache,
)
from telegram_bot.miniapp_shortcuts import resolve_miniapp_shortcut

router = Router()
logger = logging.getLogger(__name__)


class AIAssistantState(StatesGroup):
    waiting_for_question = State()


def get_ai_action_keyboard(question: str):
    """Offer one safe, relevant next step after the assistant's answer."""
    from telegram_bot.keyboards.premium import premium_button

    text = question.casefold()
    support_terms = ("الدعم", "دعم", "support")
    contact_terms = ("احكي", "اتواصل", "تواصل", "اتصل", "كلم", "احكيلي", "contact")
    if any(term in text for term in support_terms) and any(term in text for term in contact_terms):
        return InlineKeyboardMarkup(inline_keyboard=[
            [premium_button(text="📲 تواصل مع الدعم", url=settings.SUPPORT_LINK)],
            [premium_button(text="🏠 عرض القائمة الرئيسية", callback_data="back_to_main_menu")],
        ])
    actions = (
        (("شحن البوت", "شحن رصيد البوت", "رصيد البوت", "إيداع البوت", "اشحن البوت"),
         "deposit_bot", "⚡ شحن رصيد البوت"),
        (("شحن ichancy", "شحن حساب ichancy", "اشحن حساب ichancy", "شحن i chancy", "اشحن اللعبة", "شحن اللعبة", "إيداع اللعبة"),
         "deposit_game_acc", "🎮 شحن حساب iChancy"),
        (("سحب من البوت", "اسحب من البوت", "سحب رصيد البوت"),
         "withdraw_bot", "📤 سحب رصيد البوت"),
        (("سحب من ichancy", "سحب اللعبة", "اسحب من اللعبة"),
         "withdraw_game_acc", "📤 سحب من iChancy"),
        (("إنشاء حساب", "حساب جديد", "سجل حساب", "تسجيل حساب"),
         "create_ichancy_account", "🌟 إنشاء حساب iChancy"),
    )
    for phrases, callback_data, label in actions:
        if any(phrase in text for phrase in phrases):
            return InlineKeyboardMarkup(inline_keyboard=[[
                premium_button(text=label, callback_data=callback_data)
            ]])
    return None

# 🛠️ إصلاح: قائمة الأدمن مع التسامح مع عدم وجود ADMIN_IDS في الإعدادات
ADMIN_IDS = [item.strip() for item in str(getattr(settings, "ADMIN_IDS", settings.ADMIN_ID)).split(",") if item.strip()]


def is_admin_user(user_id) -> bool:
    return str(user_id) in ADMIN_IDS


def get_user_menu_keyboard(user_id):
    return get_main_menu_keyboard(is_admin=is_admin_user(user_id))


async def send_log_message(bot, text, parse_mode="HTML"):
    """إرسال رسالة سجل إلى قناة Log"""
    log_channel_id = getattr(settings, "LOG_CHANNEL_ID", None)
    if not log_channel_id:
        return False
    try:
        await bot.send_message(chat_id=log_channel_id, text=text, parse_mode=parse_mode)
        return True
    except Exception as e:
        logger.error(f"⛔ send_log_message failed: {e}")
        return False


# ================================================================
# 🔹 دالة موحّدة لعرض القائمة الرئيسية الكاملة (15 زراً)
# ================================================================
async def show_main_menu(message: Message, user_id, edit: bool = False, user_record=None):
    """تعرض بطاقة الحساب الحية والقائمة الرئيسية الكاملة."""
    if user_record is None:
        user, history_rows = await asyncio.gather(
            asyncio.to_thread(repo.get_user, str(user_id)),
            asyncio.to_thread(repo.get_user_transactions_history, str(user_id), 1),
        )
    else:
        user = user_record
        try:
            history_rows = await asyncio.to_thread(repo.get_user_transactions_history, str(user_id), 1)
        except Exception as exc:
            logger.warning("Could not load last operation for welcome card: %s", exc)
            history_rows = []
    bot_balance = int(user['bot_balance']) if user and user.get('bot_balance') is not None else 0
    # game_balance is already returned in the users row; avoid a second get_user query.
    game_balance = int(user.get('game_balance') or 0) if user else 0
    telegram_username = str((user or {}).get('telegram_username') or '').strip()
    ichancy_username = str((user or {}).get('ichancy_username') or '').strip()
    player_id = str((user or {}).get('player_id') or '').strip()
    last = history_rows[0] if history_rows else None

    type_labels = {
        'deposit_bot': 'شحن رصيد البوت',
        'withdraw_bot': 'سحب من رصيد البوت',
        'deposit_game': 'شحن حساب iChancy',
        'game_deposit': 'شحن حساب iChancy',
        'withdraw_game': 'سحب من حساب iChancy',
        'game_withdraw': 'سحب من حساب iChancy',
        'gift_send': 'إهداء رصيد',
        'gift_redeem': 'استرداد كود هدية',
    }
    status_labels = {'approved': 'مكتملة', 'pending': 'قيد المعالجة', 'rejected': 'مرفوضة', 'failed': 'فشلت'}
    if last:
        operation_name = type_labels.get(str(last.get('type') or ''), str(last.get('type') or 'عملية'))
        operation_status = status_labels.get(str(last.get('status') or '').lower(), str(last.get('status') or 'غير معروف'))
        operation_amount = last.get('converted_amount_syp') or last.get('amount') or 0
        operation_date = last.get('created_at')
        operation_date = operation_date.strftime('%Y-%m-%d %H:%M') if hasattr(operation_date, 'strftime') else ''
        last_operation = f"{operation_name} — {int(operation_amount):,} ل.س — {operation_status}"
        if operation_date:
            last_operation += f" — {operation_date}"
    else:
        last_operation = "لا توجد عمليات مسجلة حتى الآن"

    account_line = html.escape(f"@{telegram_username}" if telegram_username else "بدون اسم مستخدم")
    ichancy_line = html.escape(ichancy_username if ichancy_username else "غير مربوط")
    player_line = html.escape(player_id if player_id else "غير متوفر")

    # نستخدم إيموجيات Unicode واضحة دائماً كي لا تختفي البطاقة عند رفض Telegram
    # لوسوم الإيموجيات المخصصة.
    text = (
        "✨ <b>أهلاً بك في Jude Robert</b>\n"
        "\n"
        "حسابك وخدماتك في مكان واحد — اختر ما تحتاجه من القائمة أدناه.\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "💰 <b>الأرصدة</b>\n"
        "<blockquote>"
        f"💎 رصيد البوت: <code>{bot_balance:,} ل.س جديدة</code>\n"
        f"🎮 رصيد iChancy: <code>{game_balance:,} ل.س جديدة</code>"
        "</blockquote>\n"
        "👤 <b>الحساب</b>\n"
        "<blockquote>"
        f"🆔 Telegram ID: <code>{html.escape(str(user_id))}</code>\n"
        f"👤 حسابك: {account_line}\n"
        f"🔗 اسم حساب iChancy: <code>{ichancy_line}</code>\n"
        f"🪪 iChancy ID: <code>{player_line}</code>"
        "</blockquote>\n"
        "🕘 <b>آخر نشاط</b>\n"
        f"<blockquote>{html.escape(last_operation)}</blockquote>\n"
        "👇 <i>اختر الخدمة التي تريدها من الأزرار بالأسفل</i>\n"
        "━━━━━━━━━━━━━━━━━━"
    )

    keyboard = get_user_menu_keyboard(user_id)

    if edit:
        try:
            await message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
            return
        except Exception:
            # Keep the account card visible if Telegram rejects a custom entity.
            plain_text = re.sub(r'<tg-emoji[^>]*>.*?</tg-emoji>', '', text)
            try:
                await message.edit_text(plain_text, reply_markup=keyboard, parse_mode="HTML")
                return
            except Exception:
                pass
    try:
        await message.answer(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as exc:
        logger.warning("Premium welcome-card entities were rejected: %s", exc)
        # No ordinary-emoji fallback: preserve the text card without an orphaned banner.
        plain_text = re.sub(r'<tg-emoji[^>]*>.*?</tg-emoji>', '', text)
        try:
            await message.answer(plain_text, reply_markup=keyboard, parse_mode="HTML")
        except Exception as fallback_exc:
            logger.error("Welcome-card fallback failed: %s", fallback_exc)


async def open_miniapp_shortcut_flow(message: Message, user_id, state: FSMContext, action: str):
    """Route a whitelisted Mini App shortcut into the existing safe bot flow."""
    # Local import avoids coupling the router modules during application startup.
    from telegram_bot.handlers.menu import (
        start_deposit_flow,
        start_gift_flow,
        start_withdraw_flow,
    )

    openers = {
        'deposit': start_deposit_flow,
        'withdraw': start_withdraw_flow,
        'gift': start_gift_flow,
    }
    opener = openers.get(action)
    if not opener:
        return False
    await opener(message, user_id, state, edit=False)
    return True


# ================================================================
# ✔️ معالجات الموافقة على الشروط (كانت مفقودة بالكامل!)
# ================================================================

@router.callback_query(F.data == "accept_terms")
async def accept_terms_callback(callback: CallbackQuery):
    """→ الإصلاح الأهم: عند الضغط على 'موافق' يتم تسجيل القبول وعرض القائمة الرئيسية."""
    telegram_id = str(callback.from_user.id)
    user = await asyncio.to_thread(repo.get_user, telegram_id)
    if not user:
        await asyncio.to_thread(repo.create_user, telegram_id, callback.from_user.username)
    await asyncio.to_thread(repo.update_user_terms, telegram_id, accepted=True)

    try:
        await callback.message.delete()
    except Exception:
        pass

    await show_main_menu(callback.message, callback.from_user.id)
    await callback.answer("✔️ شكراً لموافقتك على الشروط!")


@router.callback_query(F.data == "reject_terms")
async def reject_terms_callback(callback: CallbackQuery):
    """عند رفض الشروط."""
    await callback.message.edit_text(
        "⛔ <b>ما وافقت على الشروط</b>\n\n"
        "ما فيك تستخدم البوت قبل الموافقة على الشروط.\n\n"
        "🔁 <b>بدك تعيد المحاولة؟</b> اضغط على /start.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            premium_button(text="🔁 المحاولة مجدداً", callback_data="show_terms_only")
        ]])
    )
    await callback.answer()


@router.callback_query(F.data == "show_terms_only")
async def show_terms_only_callback(callback: CallbackQuery):
    """عرض نص الشروط مع زر الموافقة."""
    terms_text = get_terms_text()
    await callback.message.edit_text(terms_text, reply_markup=get_terms_keyboard(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "force_sub_check")
async def force_subscription_check_callback(callback: CallbackQuery):
    """التحقق من الاشتراك ثم عرض الشروط أو القائمة الرئيسية."""
    telegram_id = str(callback.from_user.id)
    invalidate_subscription_cache(telegram_id)
    if not await is_force_subscribed(callback.bot, telegram_id):
        await callback.answer("⚠️ ما تأكد اشتراكك بعد. اشترك بالقناة وحاول من جديد.", show_alert=True)
        return

    user = await asyncio.to_thread(repo.get_user, telegram_id)
    if user and user.get('terms_accepted'):
        await show_main_menu(callback.message, telegram_id, edit=True, user_record=user)
    else:
        await callback.message.edit_text(
            get_terms_text(),
            reply_markup=get_terms_keyboard(),
            parse_mode='HTML',
        )
    await callback.answer("✅ تم التأكد من اشتراكك بنجاح.")


# ================================================================
# ✔️ أمر /start — يعرض القائمة الرئيسية دائماً
# ================================================================
@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext, command: CommandObject, terms_user=None):
    """معالج أمر البدء — يعرض القائمة الرئيسية دائماً."""
    await state.clear()
    try:
        await message.bot.set_message_reaction(
            chat_id=message.chat.id,
            message_id=message.message_id,
            reaction=[ReactionTypeEmoji(emoji="❤️")],
        )
    except Exception as exc:
        # Failure to apply an optional reaction must never interrupt /start.
        logger.debug("Could not react to /start message: %s", exc)
    user_id = message.from_user.id
    telegram_id = str(user_id)

    args = (command.args or '').strip()
    shortcut_action = resolve_miniapp_shortcut(args)

    # معالجة الإحالة: /start ref_123456
    if args.startswith("ref_"):
        referrer_id = args[4:].strip()
        existing = await asyncio.to_thread(repo.get_user, telegram_id)
        if not existing:
            await asyncio.to_thread(repo.create_user, telegram_id, message.from_user.username)
        if referrer_id and referrer_id != telegram_id:
            await asyncio.to_thread(repo.add_referral, referrer_id, telegram_id)

    # Reuse the middleware record when available to avoid a duplicate query.
    user = terms_user or await asyncio.to_thread(repo.get_user, telegram_id)
    if not user:
        await asyncio.to_thread(repo.create_user, telegram_id, message.from_user.username)
        user = await asyncio.to_thread(repo.get_user, telegram_id)

    # المستخدم العادي لا يرى القائمة الرئيسية قبل قبول الشروط
    if not is_admin_user(user_id) and user and not user.get('terms_accepted'):
        # ─── فحص الكابتشا قبل الشروط للمستخدم الجديد ───
        from telegram_bot.middlewares.captcha import (
            is_captcha_solved as _captcha_solved,
            captcha_needs_refresh as _captcha_needs_refresh,
            start_captcha as _start_captcha,
            is_captcha_locked as _is_captcha_locked,
            get_masked_display as _get_masked_display,
        )
        if not _captcha_solved(telegram_id):
            if _captcha_needs_refresh(telegram_id):
                _start_captcha(telegram_id)
            locked, wait = _is_captcha_locked(telegram_id)
            if locked:
                await message.answer(
                    f"⏳ <b>محاولات التحقق خلصت</b>\n\n"
                    f"وصلت للحد المتاح من المحاولات.\n"
                    f"• انتظر <code>{html.escape(str(wait))}</code> ثانية\n\n"
                    "🔄 بعد الانتظار، اضغط «إنشاء رمز جديد» للمتابعة.",
                    reply_markup=get_captcha_revealed_keyboard(),
                    parse_mode="HTML"
                )
                return
            from telegram_bot.middlewares.terms_check import get_captcha_prompt_text
            captcha_text = get_captcha_prompt_text(telegram_id)
            await message.answer(captcha_text, reply_markup=get_captcha_keyboard(), parse_mode="HTML")
            return
        # الكابتشا محلول → اعرض الشروط
        await message.answer(get_terms_text(), reply_markup=get_terms_keyboard(), parse_mode="HTML")
        return

    # اختصارات Mini App لا تنفذ أي حركة مالية؛ تفتح فقط أول شاشة
    # من مسار البوت الحالي بعد التحقق من المستخدم والشروط.
    if shortcut_action:
        await open_miniapp_shortcut_flow(message, user_id, state, shortcut_action)
        return

    await show_main_menu(message, user_id, user_record=user)


# ================================================================
# ✔️ معالجات الأوامر المنشورة في قائمة الأوامر (كانت بلا معالجات)
# ================================================================

@router.message(Command("home"))
async def cmd_home(message: Message, state: FSMContext):
    """العودة إلى القائمة الرئيسية."""
    await state.clear()
    await show_main_menu(message, message.from_user.id)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    """إلغاء أي عملية جارية والعودة للقائمة الرئيسية."""
    await state.clear()
    await show_main_menu(message, message.from_user.id)


@router.message(Command("delete"))
async def cmd_delete(message: Message):
    """حذف الحساب مع تأكيد."""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        premium_button(text="🧹 نعم، احذف حسابي نهائياً", callback_data="delete_confirm"),
        premium_button(text="⛔ إلغاء", callback_data="delete_cancel"),
    ]])
    await message.answer(
        "⚠️ <b>تأكيد حذف الحساب</b>\n\n"
        "حذف الحساب إجراء نهائي وما في إمكانية للتراجع.\n"
        "• رح تنحذف كل بياناتك وأرصدتك ومعاملاتك.\n\n"
        "👇 اختار إذا بدك تكمل أو تلغي:",
        reply_markup=keyboard,
        parse_mode="HTML"
    )


@router.callback_query(F.data == "delete_confirm")
async def delete_confirm_callback(callback: CallbackQuery):
    telegram_id = str(callback.from_user.id)
    await asyncio.to_thread(repo.delete_user_completely, telegram_id)
    # 🌟 (Update 20 / Perf) إبطال كاش قبول الشروط فوراً حتى لا يمر حساب محذوف من الميدلوير
    from telegram_bot.middlewares.terms_check import invalidate_terms_cache
    invalidate_terms_cache(telegram_id)
    await callback.message.edit_text(
        "✅ <b>تم حذف حسابك</b>\n\n"
        "انحذفت بيانات الحساب وأرصدته ومعاملاته.\n\n"
        "🌱 إذا بدك تبدأ من جديد، اضغط على /start.",
        parse_mode="HTML"
    )
    await callback.answer("✅ تم حذف الحساب.")


@router.callback_query(F.data == "delete_cancel")
async def delete_cancel_callback(callback: CallbackQuery):
    await show_main_menu(callback.message, callback.from_user.id, edit=True)
    await callback.answer("↩️ تم الإلغاء.")


# ================================================================
# ✔️ بيانات Mini App (web_app_data) — زر "العودة للقائمة الرئيسية"
# ================================================================
# عندما يضغط المستخدم زر "🏡 العودة للقائمة الرئيسية" داخل Mini App
# الشروحات، يرسل الـ Mini App البيانات '/start' عبر WebApp.sendData()،
# فيستقبلها البوت هنا كرسالة من نوع web_app_data ويعرض القائمة مباشرة.

@router.message(F.web_app_data)
async def handle_web_app_data(message: Message):
    data = ""
    try:
        data = (message.web_app_data.data or "").strip()
    except Exception:
        pass
    telegram_id = str(message.from_user.id)
    user = await asyncio.to_thread(repo.get_user, telegram_id)
    if data in ("/start", "main_menu"):
        if user and user.get("terms_accepted"):
            await show_main_menu(message, telegram_id, edit=False)
        else:
            await message.answer(get_terms_text(), reply_markup=get_terms_keyboard(), parse_mode="HTML")


# ================================================================
# ✔️ كابتشا — إظهار الكود، كود جديد، والتحقق من إدخال المستخدم
# ================================================================

@router.callback_query(F.data == "captcha_reveal")
async def captcha_reveal_callback(callback: CallbackQuery):
    """عند لمس زر إظهار الكود: يظهر الكود للمستخدم."""
    telegram_id = str(callback.from_user.id)
    from telegram_bot.middlewares.captcha import reveal_captcha, get_masked_display
    from telegram_bot.middlewares.terms_check import get_captcha_prompt_text

    ok = reveal_captcha(telegram_id)
    if not ok:
        # الكود منتهي أو غير موجود → ولّد كود جديد
        from telegram_bot.middlewares.captcha import start_captcha
        start_captcha(telegram_id)

    prompt = get_captcha_prompt_text(telegram_id)
    try:
        await callback.message.edit_text(prompt, reply_markup=get_captcha_revealed_keyboard(), parse_mode="HTML")
    except Exception:
        pass
    await callback.answer("👁️ ظهر الرمز؛ ابعته هون متل ما هو.")


@router.callback_query(F.data == "captcha_refresh")
async def captcha_refresh_callback(callback: CallbackQuery):
    """زر 🔄 كود جديد: يولّد كود جديد."""
    telegram_id = str(callback.from_user.id)
    from telegram_bot.middlewares.captcha import regenerate_captcha
    from telegram_bot.middlewares.terms_check import get_captcha_prompt_text

    regenerate_captcha(telegram_id)
    prompt = get_captcha_prompt_text(telegram_id)
    try:
        await callback.message.edit_text(prompt, reply_markup=get_captcha_keyboard(), parse_mode="HTML")
    except Exception:
        pass
    await callback.answer("🔄 صار عندك رمز تحقق جديد.")


# ================================================================
# ✔️ المساعد الذكي — المدعوب بـ Groq AI
# ================================================================

@router.callback_query(F.data == "ai_assistant_open")
async def ai_assistant_open_callback(callback: CallbackQuery, state: FSMContext):
    """فتح واجهة المساعد الذكي."""
    telegram_id = str(callback.from_user.id)
    from telegram_bot.ai_assistant import clear_conversation

    # مسح أي محادثة سابقة عند فتح المساعد من جديد
    clear_conversation(telegram_id)

    await state.set_state(AIAssistantState.waiting_for_question)

    text = (
        "🤖 <b>أهلاً فيك بالمساعد الذكي!</b>\n\n"
        "اكتب طلبك بأسلوبك، والمساعد بيساعدك بهالخدمات:\n"
        "• إيداع أو سحب رصيد\n"
        "• شحن حساب iChancy\n"
        "• إنشاء حساب جديد أو الإجابة عن أسئلتك\n\n"
        "🔒 <b>لأمان حسابك:</b> ما رح يتنفّذ أي إجراء مالي قبل ما تراجعه "
        "وتضغط بنفسك على زر التأكيد.\n\n"
        "💬 اكتب سؤالك أو طلبك هون للمتابعة."
    )
    try:
        await callback.message.edit_text(
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[]),
            parse_mode="HTML",
        )
    except Exception:
        try:
            await callback.message.edit_reply_markup(
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[])
            )
        except Exception:
            pass
        await callback.message.answer(text, parse_mode="HTML")
    await callback.answer("🤖 المساعد جاهز، اكتب سؤالك!")


@router.message(AIAssistantState.waiting_for_question)
async def ai_assistant_answer_handler(message: Message, state: FSMContext):
    """استقبال سؤال المستخدم وإرساله إلى Groq AI."""
    telegram_id = str(message.from_user.id)
    question = (message.text or '').strip()

    if not question:
        return

    if question.startswith('/'):
        # أمر → الخروج من وضع المساعد
        await state.clear()
        return

    from telegram_bot.ai_assistant import (
        AI_UNAVAILABLE_MESSAGE,
        GROQ_API_KEY,
        ask_groq,
        get_conversation,
    )
    # Support routing is a deterministic bot action, not an AI-generated instruction.
    support_keyboard = get_ai_action_keyboard(question)
    if support_keyboard and support_keyboard.inline_keyboard[0][0].url:
        await state.clear()
        await message.answer(
            "🔔 <b>فريق الدعم جاهز لمساعدتك!</b>",
            reply_markup=support_keyboard,
            parse_mode="HTML",
        )
        return
    if not GROQ_API_KEY:
        await state.clear()
        await message.answer(
            html.escape(AI_UNAVAILABLE_MESSAGE),
            parse_mode="HTML",
        )
        return

    # A failed typing indicator must never prevent the actual answer.
    try:
        await message.answer_chat_action(action="typing")
    except Exception:
        logger.debug("Could not send AI typing indicator", exc_info=True)

    # Send the question to Groq; fail closed with a user-facing message.
    try:
        history = get_conversation(telegram_id)
        answer = await ask_groq(question, conversation_history=history)
    except Exception:
        logger.exception("AI assistant request failed")
        answer = AI_UNAVAILABLE_MESSAGE

    # Answer exactly one question per opening; show only an intent-matched action.
    await state.clear()
    action_keyboard = (
        get_ai_action_keyboard(question)
        if answer != AI_UNAVAILABLE_MESSAGE else None
    )
    try:
        await message.answer(
            f"🤖 <b>ردّ المساعد الذكي</b>\n\n"
            f"هاي الإجابة على طلبك:\n\n{html.escape(answer)}",
            reply_markup=action_keyboard,
            parse_mode="HTML"
        )
    except Exception:
        await message.answer(
            f"🤖 ردّ المساعد الذكي\n\nهاي الإجابة على طلبك:\n\n{answer}",
            reply_markup=action_keyboard
        )
