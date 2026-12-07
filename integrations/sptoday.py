"""SP Today Syrian pound exchange-rate API client."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation

import aiohttp

API_RATE_URL = "https://sptoday.duckdns.org/api/v1/rate"


class SPtodayRateError(Exception):
    """Safe, user-facing error raised for SP Today API failures."""


def _as_rate(value, name):
    try:
        rate = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise SPtodayRateError(f"قيمة سعر {name} من المنصة غير صالحة.")
    if not rate.is_finite() or rate <= 0:
        raise SPtodayRateError(f"قيمة سعر {name} من المنصة غير صالحة.")
    return rate


def parse_rate_response(payload):
    if not isinstance(payload, dict):
        raise SPtodayRateError("رد منصة SP Today غير مفهوم.")
    quotes = payload.get("usd_to_syp")
    if not isinstance(quotes, dict):
        raise SPtodayRateError("المنصة لم ترسل أسعار الدولار المطلوبة.")
    buy = _as_rate(quotes.get("buy"), "شراء الدولار")
    sell = _as_rate(quotes.get("sell"), "بيع الدولار")
    if buy >= sell:
        raise SPtodayRateError("سعر المنصة لا يحقق فرقاً آمناً بين سعر الإيداع والسحب؛ لم يتم تغيير الأسعار.")

    updated_at = None
    raw_updated_at = payload.get("updated")
    if raw_updated_at:
        try:
            updated_at = datetime.fromisoformat(str(raw_updated_at).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            updated_at = None
    return {"buy": buy, "sell": sell, "updated_at": updated_at}


async def fetch_usd_syp_rates(api_key: str):
    key = str(api_key or "").strip()
    if not key:
        raise SPtodayRateError("مفتاح SP Today غير مضبوط.")
    timeout = aiohttp.ClientTimeout(total=15)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(API_RATE_URL, headers={"X-API-Key": key}) as response:
                try:
                    payload = await response.json(content_type=None)
                except Exception:
                    payload = {}
                if response.status == 401:
                    raise SPtodayRateError("رفضت SP Today المفتاح؛ تأكد أنه فعّال من حسابك.")
                if response.status == 429:
                    raise SPtodayRateError("وصلت طلبات SP Today إلى الحد اليومي؛ سنحاول لاحقاً.")
                if response.status == 503:
                    raise SPtodayRateError("سعر الصرف غير متاح مؤقتاً من SP Today.")
                if response.status >= 400:
                    raise SPtodayRateError(f"تعذر جلب السعر من SP Today (HTTP {response.status}).")
                return parse_rate_response(payload)
    except SPtodayRateError:
        raise
    except (aiohttp.ClientError, TimeoutError) as exc:
        raise SPtodayRateError("تعذر الاتصال بمنصة SP Today حالياً.") from exc
