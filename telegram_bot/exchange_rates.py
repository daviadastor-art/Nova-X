"""Application-level SP Today rate refresh and persistence helpers."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from integrations.sptoday import SPtodayRateError, fetch_usd_syp_rates
import database.repository as repo


async def refresh_usd_rates_from_sptoday(require_auto=False):
    """Fetch and atomically apply the provider's validated USD/SYP buy/sell rates."""
    api_key = await asyncio.to_thread(repo.get_integration_api_key, "sptoday")
    if not api_key:
        raise SPtodayRateError("أدخل مفتاح SP Today أولاً من لوحة الإدارة.")

    attempted_at = datetime.now(timezone.utc)
    await asyncio.to_thread(repo.update_usd_rate_auto_state, last_attempt_at=attempted_at)
    rates = await fetch_usd_syp_rates(api_key)
    updated_at = datetime.now(timezone.utc)
    source_updated_at = rates.get("updated_at")
    if source_updated_at and source_updated_at.tzinfo is None:
        source_updated_at = source_updated_at.replace(tzinfo=timezone.utc)

    applied = await asyncio.to_thread(
        repo.update_usd_exchange_rates,
        rates["buy"],
        rates["sell"],
        updated_at,
        source_updated_at,
        require_auto,
    )
    return {
        "buy": rates["buy"],
        "sell": rates["sell"],
        "updated_at": updated_at,
        "source_updated_at": source_updated_at,
        "applied": applied,
    }
