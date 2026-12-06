import unittest
from unittest.mock import patch

import database.repository as repo


class _Cursor:
    def __init__(self):
        self.fetchone_results = [(True,), (1,), (0, 20, 0), (501,)]
        self.fetchall_results = [[(7, 'nothing', 0, 1, 'حظ أوفر', 'nothing_41')], []]
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchone(self):
        return self.fetchone_results.pop(0)

    def fetchall(self):
        return self.fetchall_results.pop(0)

    def close(self):
        pass


class _Connection:
    def __init__(self):
        self.db_cursor = _Cursor()
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return self.db_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class ExistingWheelSpinEligibilityTests(unittest.TestCase):
    def test_existing_spins_can_be_used_without_deposit_eligibility_check(self):
        connection = _Connection()
        with (
            patch.object(repo.DatabaseManager, 'get_connection', return_value=connection),
            patch.object(repo.DatabaseManager, 'put_connection'),
            patch.object(repo.random, 'choices', side_effect=lambda population, weights, k: [population[0]]),
            patch.object(repo, '_wheel_deposit_eligibility', side_effect=AssertionError('must not gate a stored spin')) as eligibility,
        ):
            result = repo.spin_wheel_wallet_atomic('12345')

        eligibility.assert_not_called()
        self.assertTrue(result['ok'])
        self.assertEqual(result['current_spins'], 19)
        self.assertEqual(result['source'], 'free')
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)


if __name__ == '__main__':
    unittest.main()
