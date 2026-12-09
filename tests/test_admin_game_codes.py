import unittest
from unittest.mock import patch

from database import repository


class FakeCursor:
    def __init__(self, fetch_results=(), fail_on_execute=None):
        self.fetch_results = list(fetch_results)
        self.executed = []
        self.fail_on_execute = fail_on_execute

    def execute(self, query, params=None):
        normalized = " ".join(query.split())
        self.executed.append((normalized, params))
        if self.fail_on_execute and self.fail_on_execute in normalized:
            raise RuntimeError("simulated database error")

    def fetchone(self):
        if not self.fetch_results:
            raise AssertionError("unexpected fetchone")
        return self.fetch_results.pop(0)

    def close(self):
        pass


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class AdminGameCodeTests(unittest.TestCase):
    def _db_patches(self, connection):
        return (
            patch.object(repository.DatabaseManager, "get_connection", return_value=connection),
            patch.object(repository.DatabaseManager, "put_connection"),
        )

    def test_batch_creation_is_unique_and_committed_as_one_transaction(self):
        cursor = FakeCursor([(41,)])
        connection = FakeConnection(cursor)
        get_connection, put_connection = self._db_patches(connection)
        with get_connection, put_connection, patch.object(repository.secrets, "token_hex", side_effect=["AAA111", "BBB222"]):
            result = repository.create_admin_game_code_batch(7, 2, 5000, 3)

        self.assertTrue(result["ok"])
        self.assertEqual(result["codes"], ["NOVAX-PLAY-C41-AAA111", "NOVAX-PLAY-C41-BBB222"])
        self.assertEqual(result["total_uses"], 6)
        self.assertEqual(result["total_budget"], 30_000)
        inserts = [entry for entry in cursor.executed if "INSERT INTO gift_campaign_codes" in entry[0]]
        self.assertEqual(len(inserts), 2)
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)

    def test_batch_creation_accepts_value_of_34(self):
        cursor = FakeCursor([(43,)])
        connection = FakeConnection(cursor)
        get_connection, put_connection = self._db_patches(connection)
        with get_connection, put_connection, patch.object(repository.secrets, "token_hex", return_value="ABC123"):
            result = repository.create_admin_game_code_batch(7, 1, 34, 1)

        self.assertTrue(result["ok"])
        self.assertEqual(result["amount"], 34)
        self.assertEqual(result["total_budget"], 34)
        self.assertTrue(connection.committed)

    def test_batch_creation_rolls_back_if_a_code_insert_fails(self):
        cursor = FakeCursor([(42,)], fail_on_execute="INSERT INTO gift_campaign_codes")
        connection = FakeConnection(cursor)
        get_connection, put_connection = self._db_patches(connection)
        with get_connection, put_connection:
            result = repository.create_admin_game_code_batch(7, 1, 5000, 1)

        self.assertFalse(result["ok"])
        self.assertTrue(connection.rolled_back)
        self.assertFalse(connection.committed)

    def test_daily_limit_is_checked_after_locking_user_by_telegram_id(self):
        cursor = FakeCursor([
            (91, 41, 1, 0, True, "game batch", "bonus", 5000, 5, False, "active", None, None),
            (0, "player-1"),
            (123,),
        ])
        connection = FakeConnection(cursor)
        get_connection, put_connection = self._db_patches(connection)
        with get_connection, put_connection:
            result = repository.redeem_campaign_code("NOVAX-PLAY-C41-AAA111", 123456)

        self.assertEqual(result["reason"], "daily_limit")
        lock_queries = [sql for sql, params in cursor.executed if "FROM users WHERE telegram_id=%s FOR UPDATE" in sql]
        self.assertTrue(lock_queries)
        daily_query = next((sql, params) for sql, params in cursor.executed if "gift_campaign_redemptions r" in sql)
        self.assertEqual(daily_query[1], ("123456",))
        self.assertTrue(connection.rolled_back)
        self.assertFalse(connection.committed)
        self.assertFalse(any("UPDATE users SET promo_pending_balance" in sql for sql, _ in cursor.executed))

    def test_successful_code_redemption_credits_only_restricted_promo_balance(self):
        cursor = FakeCursor([
            (91, 41, 1, 0, True, "game batch", "bonus", 5000, 5, False, "active", None, None),
            (0, "player-1"),
            None,  # no prior qualifying promo code in the previous 24 hours
            None,  # no legacy admin bonus gift in the previous 24 hours
            None,  # no prior redemption in this campaign
            (0,),  # campaign-wide usage count
            (5000,),  # resulting restricted balance
        ])
        connection = FakeConnection(cursor)
        get_connection, put_connection = self._db_patches(connection)
        with get_connection, put_connection:
            result = repository.redeem_campaign_code("NOVAX-PLAY-C41-AAA111", "123456")

        self.assertTrue(result["ok"])
        self.assertEqual(result["amount"], 5000)
        self.assertEqual(result["reward_type"], "bonus")
        self.assertTrue(connection.committed)
        self.assertTrue(any("UPDATE users SET promo_pending_balance" in sql for sql, _ in cursor.executed))
        self.assertFalse(any("UPDATE users SET bot_balance" in sql for sql, _ in cursor.executed))

    def test_game_deposit_reserves_and_failure_refund_preserves_restricted_balance(self):
        reserve_cursor = FakeCursor([(10_000, 0, 0, 2500), (5000,), (77,)])
        reserve_connection = FakeConnection(reserve_cursor)
        get_connection, put_connection = self._db_patches(reserve_connection)
        with get_connection, put_connection, patch.object(repository, "calculate_game_bonus_for_deposit", return_value=0):
            reserved = repository.reserve_game_deposit_atomic("123456", 5000, "player-1")

        self.assertTrue(reserved["success"])
        self.assertEqual(reserved["promo_amount"], 2500)
        self.assertEqual(reserved["total_to_game"], 7500)
        self.assertTrue(reserve_connection.committed)
        reserve_update = next(sql for sql, _ in reserve_cursor.executed if "UPDATE users" in sql)
        self.assertIn("promo_pending_balance = 0", reserve_update)
        transaction_insert = next((sql, params) for sql, params in reserve_cursor.executed if "INSERT INTO transactions" in sql)
        self.assertIn("promo_amount_syp", transaction_insert[0])
        self.assertEqual(transaction_insert[1][-1], 2500)

        refund_cursor = FakeCursor([("123456", "deposit_to_game", 7500, "pending", 5000, 0, "", 0, 0, 2500)])
        refund_connection = FakeConnection(refund_cursor)
        get_connection, put_connection = self._db_patches(refund_connection)
        with get_connection, put_connection:
            refunded = repository.revert_game_transaction(77)

        self.assertTrue(refunded)
        refund_update = next((sql, params) for sql, params in refund_cursor.executed if "UPDATE users SET bot_balance" in sql)
        self.assertIn("promo_pending_balance = COALESCE(promo_pending_balance, 0) + %s", refund_update[0])
        self.assertEqual(refund_update[1], (5000, 0, 0, 2500, "123456"))
        self.assertTrue(refund_connection.committed)


if __name__ == "__main__":
    unittest.main()
