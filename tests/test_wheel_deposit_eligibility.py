import unittest
from unittest.mock import patch

from database import repository as repo


class FakeCursor:
    def __init__(self, total, insertion_succeeds=True):
        self.total = total
        self.insertion_succeeds = insertion_succeeds
        self.calls = []
        self._next = None

    def execute(self, query, params=None):
        self.calls.append((query, params))
        if 'SUM(amount)' in query:
            self._next = (self.total,)
        elif 'INSERT INTO wheel_deposit_rewards' in query:
            self._next = (1,) if self.insertion_succeeds else None
        else:
            self._next = None

    def fetchone(self):
        result, self._next = self._next, None
        return result


class WheelDepositEligibilityTests(unittest.TestCase):
    def test_exactly_500_is_not_eligible(self):
        cursor = FakeCursor(500)
        with patch.object(repo, 'get_syria_now') as now:
            eligible, total = repo._wheel_deposit_eligibility(cursor, 'u1')
        self.assertFalse(eligible)
        self.assertEqual(total, 500)
        self.assertEqual(len(cursor.calls), 1)
        now.assert_not_called()

    def test_total_above_500_grants_once_and_updates_wallet(self):
        cursor = FakeCursor(501)
        with patch.object(repo, 'get_syria_now', return_value=type('Now', (), {'date': lambda self: '2026-11-29'})()):
            added, total = repo._grant_daily_deposit_spin(cursor, 'u1', 42)
        self.assertTrue(added)
        self.assertEqual(total, 501)
        self.assertTrue(any('UPDATE wheel_wallets SET free_spins = free_spins + 1' in q for q, _ in cursor.calls))

    def test_daily_unique_conflict_does_not_add_another_spin(self):
        cursor = FakeCursor(900, insertion_succeeds=False)
        with patch.object(repo, 'get_syria_now', return_value=type('Now', (), {'date': lambda self: '2026-11-29'})()):
            added, total = repo._grant_daily_deposit_spin(cursor, 'u1', 43)
        self.assertFalse(added)
        self.assertEqual(total, 900)
        self.assertFalse(any('UPDATE wheel_wallets SET free_spins = free_spins + 1' in q for q, _ in cursor.calls))

    def test_approved_bot_deposits_only_are_counted(self):
        cursor = FakeCursor(650)
        repo._wheel_eligible_deposit_total(cursor, 'u1')
        query = cursor.calls[0][0]
        self.assertIn("type = 'deposit_bot'", query)
        self.assertIn("status = 'approved'", query)


if __name__ == '__main__':
    unittest.main()
