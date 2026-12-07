import unittest
from unittest.mock import patch

from telegram_bot import game_logs
from telegram_bot.handlers import menu


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)
        return kwargs


class GameLogRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_game_events_are_sent_only_to_game_group(self):
        bot = FakeBot()
        with patch.object(game_logs.settings, "GAME_LOG_GROUP_ID", "-100-game"):
            sent = await game_logs.send_game_log_message(bot, "Game balance transfer")

        self.assertTrue(sent)
        self.assertEqual(len(bot.sent), 1)
        self.assertEqual(bot.sent[0]["chat_id"], "-100-game")
        self.assertEqual(bot.sent[0]["text"], "Game balance transfer")

    async def test_legacy_generic_logs_do_not_fall_through_to_game_group(self):
        bot = FakeBot()
        with patch.object(menu.settings, "MISC_LOG_GROUP_ID", None), patch.object(
            menu.settings, "LOG_GROUP_ID", "-100-game"
        ):
            sent = await menu.send_log_message(bot, "Cash deposit event")

        self.assertFalse(sent)
        self.assertEqual(bot.sent, [])

    def test_daily_game_report_excludes_cash_deposit_and_withdrawal_summaries(self):
        report = game_logs.format_game_daily_report(
            {
                "new_players": 3,
                "active_players": 2,
                "accounts_created_today": 1,
                "accounts_total": 15,
                "game_load_count": 4,
                "game_load_amount": 125000,
                "game_withdraw_count": 2,
                "game_withdraw_amount": 40000,
                "large_game_operations": 1,
                "pending_game_load_count": 1,
                "pending_game_load_amount": 5000,
                "player_wallet_balance": 250000,
                "game_wallet_balance": 78000,
                "agent_balance": 900000,
            },
            "2026-12-07",
        )

        self.assertIn("2026-12-07", report)
        self.assertIn("شحن الحسابات", report)
        self.assertIn("السحب من الحسابات", report)
        self.assertIn("حسابات iChancy الجديدة اليوم", report)
        self.assertNotIn("الإيداعات المالية", report)
        self.assertNotIn("السحوبات المدفوعة", report)
        self.assertNotIn("25 USD", report)

    def test_daily_game_report_does_not_invent_unavailable_agent_balance(self):
        report = game_logs.format_game_daily_report({"agent_balance": None}, "2026-12-07")

        self.assertIn("غير متاح", report)


if __name__ == "__main__":
    unittest.main()
