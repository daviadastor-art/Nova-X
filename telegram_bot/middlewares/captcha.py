"""نظام كابتشا بسيط واحترافي للمستخدمين الجدد.

المتطلبات:
- يظهر كود مخفي (3 أرقام + حرف إنكليزي كبير) قبل صفحة الشروط.
- المستخدم يلمس الكود فيظهر، ثم يكتبه للبوت.
- يقبل الحرف الصغير والأرقام العربية أيضاً.
- 3 محاولات بالدقيقة فقط؛ عند تجاوزها يُقفل حتى نهاية الدقيقة ثم يُولّد كود جديد.
- زر "🔄 كود جديد" يولّد كوداً جديداً.
- الكود يبطل بعد 5 دقائق.
- الحالة محفوظة في ذاكرة البوت (لا قاعدة بيانات).
- الأدمن والمستخدمون القدامى (الذين وافقوا على الشروط) معفون.
- الإحالة تُحسب ولا تضيع بسبب الكابتشا.
"""

import random
import string
import time
import logging
import html
from collections import defaultdict

logger = logging.getLogger(__name__)

# ─── الثوابت ─────────────────────────────────────────────
CAPTCHA_CODE_TTL = 300          # الكود يبطل بعد 5 دقائق
CAPTCHA_MAX_ATTEMPTS = 3        # 3 محاولات بالدقيقة
CAPTCHA_LOCK_WINDOW = 60        # مدة القفل بعد استنفاد المحاولات = دقيقة كاملة

# كاش الحالة في الذاكرة:  telegram_id -> dict
#   {
#     'code': '4K72',
#     'created_at': float,
#     'expires_at': float,
#     'attempts': int,           # محاولات الدقيقة الحالية
#     'window_start': float,     # بداية نافذة الدقيقة
#     'locked_until': float,     # مقفل حتى هذا الوقت
#     'solved': bool,
#     'revealed': bool,          # هل لمس الكود فظهر
#   }
_captcha_state: dict = {}

# أرقام عربية شائعة الاستخدام للمطابقة
ARABIC_DIGITS = {
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4',
    '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
    '۰': '0', '۱': '1', '۲': '2', '۳': '3', '۴': '4',
    '۵': '5', '۶': '6', '۷': '7', '۸': '8', '۹': '9',
}


def _normalize_code_input(raw: str) -> str:
    """يطبّع إدخال المستخدم: حروف صغيرة→كبيرة، أرقام عربية/فارسية→إنكليزية، يزيل المسافات."""
    if not raw:
        return ''
    s = str(raw).strip()
    s = s.translate(str.maketrans(ARABIC_DIGITS))
    s = s.replace(' ', '')
    return s.upper()


def generate_captcha_code() -> str:
    """يولّد كود: 3 أرقام + حرف إنكليزي كبير (مثل 4K72)."""
    digits = ''.join(random.choices(string.digits, k=3))
    letter = random.choice(string.ascii_uppercase)
    # خلط عشوائي لموضع الحرف بين الأرقام
    pos = random.randint(0, 3)
    return (digits[:pos] + letter + digits[pos:])


def get_captcha_state(telegram_id: str) -> dict | None:
    """يعيد حالة الكابتشا للمستخدم أو None."""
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
    """يبدأ كابتشا جديد للمستخدم (يلغي أي كود سابق)."""
    tid = str(telegram_id)
    code = generate_captcha_code()
    now = time.time()
    state = {
        'code': code,
        'created_at': now,
        'expires_at': now + CAPTCHA_CODE_TTL,
        'attempts': 0,
        'window_start': now,
        'locked_until': 0.0,
        'solved': False,
        'revealed': False,
    }
    _captcha_state[tid] = state
    # Never expose the verification secret in application logs.
    logger.info("🔐 Captcha started for %s", tid)
    return state


def regenerate_captcha(telegram_id: str) -> dict:
    """يولّد كود جديد لنفس المستخدم (زر 🔄 كود جديد)."""
    return start_captcha(telegram_id)


def verify_captcha(telegram_id: str, user_input: str) -> dict:
    """يتحقق من إدخال المستخدم.

    يعيد dict:
      {'ok': True}  عند النجاح
      {'ok': False, 'reason': 'locked', 'wait': N}  مقفل
      {'ok': False, 'reason': 'expired'}  انتهت صلاحية الكود
      {'ok': False, 'reason': 'wrong', 'attempts_left': N}  خطأ
    """
    tid = str(telegram_id)
    state = _captcha_state.get(tid)
    if not state:
        return {'ok': False, 'reason': 'no_captcha'}

    now = time.time()

    # فحص القفل
    locked_until = state.get('locked_until', 0)
    if locked_until and now < locked_until:
        return {'ok': False, 'reason': 'locked', 'wait': int(locked_until - now)}

    # انتهت صلاحية الكود
    if now >= state.get('expires_at', 0):
        return {'ok': False, 'reason': 'expired'}

    # إعادة تعيين نافذة المحاولات إذا انتهت الدقيقة
    if now - state.get('window_start', 0) >= CAPTCHA_LOCK_WINDOW:
        state['attempts'] = 0
        state['window_start'] = now

    # فحص المحاولات
    if state['attempts'] >= CAPTCHA_MAX_ATTEMPTS:
        state['locked_until'] = state['window_start'] + CAPTCHA_LOCK_WINDOW
        return {'ok': False, 'reason': 'locked', 'wait': int(state['locked_until'] - now)}

    normalized = _normalize_code_input(user_input)
    if normalized and normalized == state['code']:
        state['solved'] = True
        logger.info(f"🔐 Captcha solved for {tid}")
        return {'ok': True}

    # خطأ
    state['attempts'] += 1
    attempts_left = CAPTCHA_MAX_ATTEMPTS - state['attempts']
    if attempts_left <= 0:
        state['locked_until'] = state['window_start'] + CAPTCHA_LOCK_WINDOW
        return {'ok': False, 'reason': 'locked', 'wait': int(state['locked_until'] - now)}
    return {'ok': False, 'reason': 'wrong', 'attempts_left': attempts_left}


def reveal_captcha(telegram_id: str) -> bool:
    """عند لمس الكود: يظهر ويعيد True إن كان لا يزال صالحاً."""
    tid = str(telegram_id)
    state = _captcha_state.get(tid)
    if not state:
        return False
    if time.time() >= state.get('expires_at', 0):
        return False
    state['revealed'] = True
    return True


def clear_captcha(telegram_id: str):
    """يمسح حالة الكابتشا (عند الحذف أو بعد الحل النهائي)."""
    _captcha_state.pop(str(telegram_id), None)


def get_masked_display(telegram_id: str) -> str | None:
    """يعيد نص الكود للعرض: مخفي إذا لم يُلمس، ظاهر إذا لمس."""
    tid = str(telegram_id)
    state = _captcha_state.get(tid)
    if not state:
        return None
    if time.time() >= state.get('expires_at', 0):
        return None
    if state.get('revealed'):
        return f"<code>{state['code']}</code>"
    return '▰▰▰▰'


def captcha_needs_refresh(telegram_id: str) -> bool:
    """هل الكود منتهي ويحتاج توليد جديد؟"""
    tid = str(telegram_id)
    state = _captcha_state.get(tid)
    if not state:
        return True
    if time.time() >= state.get('expires_at', 0):
        return True
    if state.get('solved'):
        return True
    return False
