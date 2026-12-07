"""نظام كابتشا بالصور للمستخدمين الجدد.

- كل مستخدم جديد يحصل على تحدٍّ عشوائي: إمّا كود يكتبه، أو معادلة حسابية يحلّها.
- التحدي يظهر كصورة أنيقة (انظر telegram_bot/captcha_image.py).
- يقبل الأحرف الصغيرة والأرقام العربية/الفارسية.
- 3 محاولات بالدقيقة فقط؛ عند تجاوزها يُقفل حتى نهاية الدقيقة.
- زر "صورة جديدة" يولّد تحدياً جديداً، والتحدي يبطل بعد 5 دقائق.
- الحالة محفوظة في ذاكرة البوت (لا قاعدة بيانات).
- الأدمن والمستخدمون القدامى (الذين وافقوا على الشروط) معفون.
"""

import logging
import random
import time

from telegram_bot import captcha_image

logger = logging.getLogger(__name__)

# ─── الثوابت ─────────────────────────────────────────────
CAPTCHA_CODE_TTL = 300          # التحدي يبطل بعد 5 دقائق
CAPTCHA_MAX_ATTEMPTS = 3        # 3 محاولات بالدقيقة
CAPTCHA_LOCK_WINDOW = 60        # مدة القفل بعد استنفاد المحاولات = دقيقة كاملة

# كاش الحالة: telegram_id -> dict
#   kind: 'code' | 'math'
#   code: الجواب الصحيح (نص)
#   question: ما يُرسم في الصورة
_captcha_state: dict = {}

ARABIC_DIGITS = {
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4',
    '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
    '۰': '0', '۱': '1', '۲': '2', '۳': '3', '۴': '4',
    '۵': '5', '۶': '6', '۷': '7', '۸': '8', '۹': '9',
}


def _normalize_code_input(raw: str) -> str:
    """يطبّع إدخال المستخدم: حروف كبيرة، أرقام عربية→إنكليزية، بلا مسافات."""
    if not raw:
        return ''
    s = str(raw).strip().translate(str.maketrans(ARABIC_DIGITS))
    return s.replace(' ', '').upper()


def get_captcha_state(telegram_id: str) -> dict | None:
    return _captcha_state.get(str(telegram_id))


def is_captcha_solved(telegram_id: str) -> bool:
    state = _captcha_state.get(str(telegram_id))
    return bool(state and state.get('solved'))


def is_captcha_locked(telegram_id: str) -> tuple[bool, int]:
    """هل المستخدم مقفل؟ يعيد (locked, remaining_seconds)."""
    state = _captcha_state.get(str(telegram_id))
    if not state:
        return False, 0
    locked_until = state.get('locked_until', 0)
    if locked_until and time.time() < locked_until:
        return True, int(locked_until - time.time())
    return False, 0


def start_captcha(telegram_id: str) -> dict:
    """يبدأ تحدياً جديداً (يلغي أي تحدٍّ سابق)."""
    tid = str(telegram_id)
    kind = random.choice(['code', 'math'])
    if kind == 'math':
        question, answer = captcha_image.generate_math()
    else:
        answer = captcha_image.generate_code()
        question = answer
    now = time.time()
    previous = _captcha_state.get(tid) or {}
    state = {
        'kind': kind,
        'code': answer,
        'question': question,
        'created_at': now,
        'expires_at': now + CAPTCHA_CODE_TTL,
        'attempts': 0,
        'window_start': now,
        # لا نمنح قفلاً مفتوحاً مجاناً: إذا كان القفل ساري نحتفظ به.
        'locked_until': previous.get('locked_until', 0.0) if previous.get('locked_until', 0.0) > now else 0.0,
        'solved': False,
    }
    _captcha_state[tid] = state
    # Never expose the verification secret in application logs.
    logger.info("🔐 Captcha (%s) started for %s", kind, tid)
    return state


def regenerate_captcha(telegram_id: str) -> dict:
    """زر 🔄 صورة جديدة."""
    return start_captcha(telegram_id)


def verify_captcha(telegram_id: str, user_input: str) -> dict:
    """يتحقق من إدخال المستخدم.

    {'ok': True} | {'ok': False, 'reason': 'locked', 'wait': N} |
    {'ok': False, 'reason': 'expired'} | {'ok': False, 'reason': 'wrong', 'attempts_left': N} |
    {'ok': False, 'reason': 'no_captcha'}
    """
    tid = str(telegram_id)
    state = _captcha_state.get(tid)
    if not state:
        return {'ok': False, 'reason': 'no_captcha'}

    now = time.time()

    locked_until = state.get('locked_until', 0)
    if locked_until and now < locked_until:
        return {'ok': False, 'reason': 'locked', 'wait': int(locked_until - now)}

    if now >= state.get('expires_at', 0):
        return {'ok': False, 'reason': 'expired'}

    if now - state.get('window_start', 0) >= CAPTCHA_LOCK_WINDOW:
        state['attempts'] = 0
        state['window_start'] = now

    if state['attempts'] >= CAPTCHA_MAX_ATTEMPTS:
        state['locked_until'] = state['window_start'] + CAPTCHA_LOCK_WINDOW
        return {'ok': False, 'reason': 'locked', 'wait': int(state['locked_until'] - now)}

    normalized = _normalize_code_input(user_input)
    if normalized and normalized == state['code']:
        state['solved'] = True
        logger.info("🔐 Captcha solved for %s", tid)
        return {'ok': True}

    state['attempts'] += 1
    attempts_left = CAPTCHA_MAX_ATTEMPTS - state['attempts']
    if attempts_left <= 0:
        state['locked_until'] = state['window_start'] + CAPTCHA_LOCK_WINDOW
        return {'ok': False, 'reason': 'locked', 'wait': int(state['locked_until'] - now)}
    return {'ok': False, 'reason': 'wrong', 'attempts_left': attempts_left}


def clear_captcha(telegram_id: str):
    _captcha_state.pop(str(telegram_id), None)


def captcha_needs_refresh(telegram_id: str) -> bool:
    """هل التحدي منتهٍ أو غير موميغا أو محلول (يحتاج توليد جديد)؟"""
    state = _captcha_state.get(str(telegram_id))
    if not state:
        return True
    if time.time() >= state.get('expires_at', 0):
        return True
    return bool(state.get('solved'))


def render_current_image(telegram_id: str) -> bytes | None:
    """يرسم صورة التحدي الحالي (عملية CPU؛ استدعِها عبر asyncio.to_thread)."""
    state = _captcha_state.get(str(telegram_id))
    if not state:
        return None
    return captcha_image.render_captcha(state['kind'], state['question'])
