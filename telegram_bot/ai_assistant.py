"""المساعد الذكي المدعوم بـ Groq AI.

يوفر مساعد ذكي داخل البوت يجيب عن أسئلة المستخدمين حول البوت وخدماته،
ويعرض أزراراً مناسبة بناءً على السياق.

المزود: Groq (https://console.groq.com/)
مفتاح الـ API يوضع في متغير البيئة GROQ_API_KEY.
"""

import logging
import json
import aiohttp
from config import settings

logger = logging.getLogger(__name__)

GROQ_API_KEY = settings.GROQ_API_KEY
GROQ_API_URL = settings.GROQ_API_URL
GROQ_MODEL = settings.GROQ_MODEL
AI_UNAVAILABLE_MESSAGE = "🤖 المساعد الذكي غير متاح حالياً\n\nما قدرنا نجيب على سؤالك هلّق.\n\n• جرّب مرة تانية بعد شوي."

# رسالة النظام التي توجّه الذكاء الاصطناعي ليكون مساعد بوت احترافي
SYSTEM_PROMPT = """أنت المساعد الذكي لبوت تيليجرام اسمه "Jude Robert" وهو بوت مالي خاص بمنصة iChancy100.

مهمتك:
- ساعد المستخدمين بالإجابة عن أسئلتهم حول البوت وخدماته بأسلوب واضح ومهذب وبالعربية الشامية.
- خلّي كل رد قصير (3-5 أسطر كحد أقصى) ومصمّم كرسالة جاهزة للإرسال: السطر الأول أيقونة مناسبة وعنوان واضح، بعده سطر فارغ، ثم شرح قصير ومباشر.
- إذا عم تشرح خطوات أو خيارات أو تفاصيل، رتّبها بنقاط تبدأ بـ «•». افصل بفقرة قبل تنبيه أمني أو توضيح حالة أو دعوة لإجراء إذا لزم. لا تكتفِ بإضافة إيموجي لنص خام، ولا تستخدم عناوين عامة أو تكرّر المعنى.
- استخدم العربية الشامية الطبيعية والمهنية، ورموزاً مناسبة باعتدال. لا تستخدم HTML أو Markdown.
- اشرح الميزات المتاحة: شحن رصيد البوت، سحب، شحن حساب iChancy، سحب من iChancy، إهداء رصيد، كود هدية، الإحالات، السجل، عجلة الحظ JudeSpin، المسابقات، بطاقات التوقع، لوحة المتصدرين الأسبوعية.
- إذا طلب المستخدم تنفيذ خدمة متاحة، اشرح له الخطوة التالية باختصار ووجّهه إلى زر الخدمة المناسب الظاهر أسفل ردك؛ قد يعبّر المستخدم عن الخدمة بصيغ عامية أو بمرادفات مختلفة.
- لا تخترع أوامر مثل /support أو خطوات غير موجودة. طلب التواصل مع الدعم يُحوّل مباشرةً إلى زر «تواصل مع الدعم»؛ لا تقل للمستخدم أن يكتب أمراً يدوياً.
- إذا كان السؤال تعريفياً فقط، أجب عن المعلومة من دون الادعاء بأن عملية قد بدأت أو تمت. لا تعرض خياراً مالياً مختلفاً عن طلب المستخدم.
- طرق الدفع المتاحة: سيريتل كاش، شام كاش (ليرة/دولار)، USDT (Polygon/TRC20/BEP20).
- لا تبتكر معلومات مالية دقيقة (أسعار صرف، حدود) — اشرح المفهوم فقط، ووجّه المستخدم لمراجعة البوت للتفاصيل.
- لا تطلب بيانات حساسة (كلمات مرور، أرقام حسابات).
- إذا سأل المستخدم عن شيء خارج نطاق البوت، وجّهه بلطف إلى خدمات البوت أو الدعم.
- عند تأكيد نجاح أو انتظار أو تنبيه، وضّح الحالة بجملة قصيرة ومباشرة مع أيقونة مناسبة.

رد دائماً بالعربية وبأسلوب ودود واحترافي، مع الحفاظ على المعنى الكامل وعدم الإيحاء بتأكيد أي عملية مالية قبل مراجعة المستخدم وتأكيده."""


async def ask_groq(user_question: str, conversation_history: list = None) -> str:
    """يرسل سؤال المستخدم إلى Groq ويعيد الإجابة نصاً.

    conversation_history: قائمة من dicts [{'role': 'user'|'assistant', 'content': '...'}]
    """
    if not GROQ_API_KEY:
        logger.warning("AI assistant request skipped: GROQ_API_KEY is not configured")
        return AI_UNAVAILABLE_MESSAGE

    messages = [{'role': 'system', 'content': SYSTEM_PROMPT}]
    if conversation_history:
        messages.extend(conversation_history[-6:])  # آخر 6 رسائل للسياق
    messages.append({'role': 'user', 'content': user_question})

    payload = {
        'model': GROQ_MODEL,
        'messages': messages,
        'temperature': 0.4,
        'max_completion_tokens': 600,
    }
    headers = {
        'Authorization': f'Bearer {GROQ_API_KEY}',
        'Content-Type': 'application/json',
    }

    try:
        timeout = aiohttp.ClientTimeout(total=8)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(GROQ_API_URL, json=payload, headers=headers) as resp:
                if resp.status != 200:
                    text = await resp.text()
                    logger.error(f"Groq API error {resp.status}: {text[:300]}")
                    return AI_UNAVAILABLE_MESSAGE
                data = await resp.json()
                choices = data.get('choices', [])
                if choices:
                    return choices[0].get('message', {}).get('content', '').strip() or AI_UNAVAILABLE_MESSAGE
                return AI_UNAVAILABLE_MESSAGE
    except aiohttp.ClientError as e:
        logger.error(f"Groq network error: {e}")
        return AI_UNAVAILABLE_MESSAGE
    except Exception as e:
        logger.error(f"Groq unexpected error: {e}", exc_info=True)
        return AI_UNAVAILABLE_MESSAGE


# كاش محادثات المستخدمين في الذاكرة (آخر 10 رسائل لكل مستخدم)
_conversations: dict = {}
MAX_HISTORY = 10


def get_conversation(telegram_id: str) -> list:
    return _conversations.get(str(telegram_id), [])


def add_to_conversation(telegram_id: str, role: str, content: str):
    tid = str(telegram_id)
    if tid not in _conversations:
        _conversations[tid] = []
    _conversations[tid].append({'role': role, 'content': content})
    # الاحتفاظ بآخر MAX_HISTORY رسائل فقط
    if len(_conversations[tid]) > MAX_HISTORY:
        _conversations[tid] = _conversations[tid][-MAX_HISTORY:]


def clear_conversation(telegram_id: str):
    _conversations.pop(str(telegram_id), None)
