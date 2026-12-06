import unittest
from unittest.mock import patch

from database import repository


class PaymentQrCodeTests(unittest.TestCase):
    def test_profile_qr_overrides_global_qr(self):
        with patch.object(repository.DatabaseManager, "execute_query", return_value=("profile-qr-id",)) as query:
            value = repository.get_payment_qr_file_id("sham_syp", cashier_profile_id=12)

        self.assertEqual(value, "profile-qr-id")
        self.assertEqual(query.call_count, 1)
        self.assertEqual(query.call_args.args[1], (12, "sham_syp"))

    def test_missing_profile_qr_falls_back_to_global_qr(self):
        with patch.object(
            repository.DatabaseManager,
            "execute_query",
            side_effect=[None, ("global-qr-id",)],
        ) as query:
            value = repository.get_payment_qr_file_id("syriatel", cashier_profile_id=4)

        self.assertEqual(value, "global-qr-id")
        self.assertEqual(query.call_count, 2)

    def test_profile_upload_is_upserted_for_the_selected_provider(self):
        with patch.object(repository.DatabaseManager, "execute_query") as query:
            saved = repository.set_payment_qr_file_id("sham_usd", "telegram-photo-file", 99, 7)

        self.assertTrue(saved)
        sql, params = query.call_args.args
        self.assertIn("INSERT INTO cashier_profile_payment_qr", sql)
        self.assertIn("ON CONFLICT (profile_id, payment_method)", sql)
        self.assertEqual(params, (7, "sham_usd", "telegram-photo-file", "99"))

    def test_global_upload_is_upserted_and_unknown_methods_are_rejected(self):
        with patch.object(repository.DatabaseManager, "execute_query") as query:
            saved = repository.set_payment_qr_file_id("syriatel", "telegram-photo-file", 99)
            invalid = repository.set_payment_qr_file_id("usdt_trc", "telegram-photo-file", 99)

        self.assertTrue(saved)
        self.assertFalse(invalid)
        self.assertEqual(query.call_count, 1)
        self.assertIn("INSERT INTO payment_qr_settings", query.call_args.args[0])

    def test_delete_targets_only_the_selected_profile_or_global_provider(self):
        with patch.object(repository.DatabaseManager, "execute_query") as query:
            self.assertTrue(repository.delete_payment_qr_file_id("sham_syp", 10))
            self.assertTrue(repository.delete_payment_qr_file_id("sham_syp"))

        self.assertEqual(query.call_count, 2)
        self.assertIn("cashier_profile_payment_qr", query.call_args_list[0].args[0])
        self.assertEqual(query.call_args_list[0].args[1], (10, "sham_syp"))
        self.assertIn("payment_qr_settings", query.call_args_list[1].args[0])
        self.assertEqual(query.call_args_list[1].args[1], ("sham_syp",))


if __name__ == "__main__":
    unittest.main()
