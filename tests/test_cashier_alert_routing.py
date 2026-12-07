import unittest
from unittest.mock import AsyncMock, patch

from telegram_bot import main


class CashierAlertRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_low_cashier_balance_alert_is_sent_only_to_operations_group(self):
        bot = AsyncMock()
        with patch.object(
            main.repo,
            "get_bot_settings",
            return_value={"agent_balance": 0, "agent_balance_alert_threshold": 10},
        ), patch.object(main.settings, "GAME_LOG_GROUP_ID", "-100-test-group"), patch.object(
            main.settings, "ADMIN_IDS", "111,222", create=True
        ):
            await main.check_agent_balance_and_alert(bot)

        bot.send_message.assert_awaited_once()
        kwargs = bot.send_message.await_args.kwargs
        self.assertEqual(kwargs["chat_id"], "-100-test-group")
        self.assertIn("تنبيه: رصيد الكاشيرة منخفض", kwargs["text"])


if __name__ == "__main__":
    unittest.main()
