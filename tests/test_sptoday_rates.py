import unittest
from datetime import timezone
from decimal import Decimal

from integrations.sptoday import SPtodayRateError, parse_rate_response


class SPtodayRateParserTests(unittest.TestCase):
    def test_parses_documented_usd_to_syp_rates_and_utc_timestamp(self):
        result = parse_rate_response(
            {
                "usd_to_syp": {"buy": 138.5, "sell": 139.0},
                "syp_to_usd": {"buy": 0.007194, "sell": 0.007220},
                "updated": "2026-11-07T12:00:00Z",
            }
        )

        self.assertEqual(result["buy"], Decimal("138.5"))
        self.assertEqual(result["sell"], Decimal("139.0"))
        self.assertEqual(result["updated_at"].utcoffset().total_seconds(), 0)
        self.assertEqual(result["updated_at"].tzinfo, timezone.utc)

    def test_rejects_non_positive_or_inverted_rates(self):
        with self.assertRaises(SPtodayRateError):
            parse_rate_response({"usd_to_syp": {"buy": 140, "sell": 139}})
        with self.assertRaises(SPtodayRateError):
            parse_rate_response({"usd_to_syp": {"buy": 0, "sell": 139}})

    def test_rejects_missing_rate_fields(self):
        with self.assertRaises(SPtodayRateError):
            parse_rate_response({"usd_to_syp": {"buy": 140}})


if __name__ == "__main__":
    unittest.main()
