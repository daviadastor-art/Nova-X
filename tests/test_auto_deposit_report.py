import unittest
from datetime import datetime, timezone

from telegram_bot.handlers.menu import _format_auto_deposit_report


class AutoDepositReportTests(unittest.TestCase):
    def test_report_includes_provider_user_financial_and_wheel_details(self):
        report = _format_auto_deposit_report(
            tx_id=70,
            tx={
                "user_telegram_id": "8946257573",
                "amount": 800,
                "original_amount": 800,
                "original_currency": "SYP",
                "payment_destination": "fallback-receive-code",
                "created_at": datetime.now(timezone.utc),
            },
            user={
                "player_id": "633040984",
                "ichancy_username": "user562764",
                "bonus_balance": 0,
                "bonus_balance_before": 0,
            },
            profile={"deposit_count": 7, "total_deposits": 5196, "total_withdrawals": 0},
            provider_label="ShamCash",
            external_ref="648451032",
            provider_transaction={"from": "sender-hash", "to": "receive-hash"},
            display_name="امير امير",
            approval_result={
                "new_balance": 800,
                "new_bonus_balance": 0,
                "bonus_added": 0,
                "daily_spin_added": True,
            },
            bonus_amount=0,
            public_bonus_amount=0,
            vip_deposit_bonus=0,
            vip_upgrade_reward=0,
            vip_deposit_pct=0,
            bonus_rule=None,
        )

        for expected in (
            "إيداع مُتحقَّق منه تلقائياً — شام كاش • سوري",
            "طلب <code>#70</code>",
            "امير امير",
            "633040984",
            "8946257573",
            "user562764",
            "800 SYP",
            "648451032",
            "sender-hash",
            "receive-hash",
            "إيداعات مقبولة: <code>7</code>",
            "إجمالي إيداعاته: <code>5,196 ل.س</code>",
            "إجمالي سحوباته: <code>0 ل.س</code>",
            "رصيده في البوت الآن: <code>800 ل.س</code>",
            "فُعّلت 1 لفة مجانية للاعب",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, report)

        self.assertIn("لا يصفّر البونص القديم تلقائياً", report)


if __name__ == "__main__":
    unittest.main()
