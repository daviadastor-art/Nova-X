import unittest
from unittest.mock import patch
from aiogram.types import Contact

from telegram_bot import captcha_image
from telegram_bot.middlewares import captcha as cap
from telegram_bot.handlers import onboarding
from telegram_bot.phone_verification import is_own_contact, normalize_contact_phone


class CaptchaImageTests(unittest.TestCase):
    def test_code_and_math_images_are_valid_png(self):
        for kind, display in (("code", captcha_image.generate_code()), ("math", "7 + 5 = ?")):
            png = captcha_image.render_captcha(kind, display)
            self.assertTrue(png.startswith(b"\x89PNG"))
            self.assertGreater(len(png), 5000)

    def test_math_answers_are_correct_and_non_negative(self):
        for _ in range(300):
            question, answer = captcha_image.generate_math()
            left, op, right = question.replace(" = ?", "").split(" ")
            a, b = int(left), int(right)
            expected = a + b if op == "+" else a - b if op == "-" else a * b
            self.assertEqual(str(expected), answer)
            self.assertGreaterEqual(expected, 0)

    def test_code_uses_unambiguous_characters(self):
        for _ in range(200):
            code = captcha_image.generate_code()
            self.assertEqual(len(code), captcha_image.CODE_LENGTH)
            self.assertTrue(set(code) <= set(captcha_image.CODE_ALPHABET))


class CaptchaStateTests(unittest.TestCase):
    def test_solving_with_lowercase_and_arabic_digits(self):
        state = cap.start_captcha("t-solve")
        state["kind"], state["code"] = "math", "14"
        self.assertTrue(cap.verify_captcha("t-solve", "١٤")["ok"])
        self.assertTrue(cap.is_captcha_solved("t-solve"))
        state = cap.start_captcha("t-solve-2")
        state["kind"], state["code"] = "code", "K7M4P"
        self.assertTrue(cap.verify_captcha("t-solve-2", " k7m4p ")["ok"])

    def test_three_wrong_attempts_lock_for_the_minute(self):
        cap.start_captcha("t-lock")
        self.assertEqual(cap.verify_captcha("t-lock", "wrong")["attempts_left"], 2)
        self.assertEqual(cap.verify_captcha("t-lock", "wrong")["attempts_left"], 1)
        self.assertEqual(cap.verify_captcha("t-lock", "wrong")["reason"], "locked")
        self.assertTrue(cap.is_captcha_locked("t-lock")[0])
        # الصورة الجديدة لا تفتح القفل
        cap.regenerate_captcha("t-lock")
        self.assertTrue(cap.is_captcha_locked("t-lock")[0])

    def test_expired_challenge_is_reported(self):
        state = cap.start_captcha("t-exp")
        state["expires_at"] = 0
        self.assertEqual(cap.verify_captcha("t-exp", "x")["reason"], "expired")


class OnboardingCredentialTests(unittest.TestCase):
    def test_username_keeps_telegram_name_with_small_suffix(self):
        for _ in range(50):
            name = onboarding.generate_username("Ahmad_Ali")
            self.assertTrue(name.startswith("ahmadali"))
            self.assertIsNotNone(onboarding.validate_username(name))

    def test_username_random_when_telegram_username_missing_or_short(self):
        for source in (None, "", "ab", "__"):
            name = onboarding.generate_username(source)
            self.assertIsNotNone(onboarding.validate_username(name))

    def test_password_is_strong_and_valid(self):
        for _ in range(100):
            pw = onboarding.generate_password()
            self.assertEqual(len(pw), 10)
            self.assertTrue(any(c.isupper() for c in pw))
            self.assertTrue(any(c.islower() for c in pw))
            self.assertTrue(any(c.isdigit() for c in pw))
            self.assertIsNotNone(onboarding.validate_password(pw))

    def test_custom_input_validation(self):
        self.assertEqual(onboarding.validate_username(" Nova-x99 "), "novax99")
        self.assertIsNone(onboarding.validate_username("ab"))
        self.assertIsNone(onboarding.validate_username("has space"))
        self.assertIsNone(onboarding.validate_username("أحمد123"))
        self.assertIsNone(onboarding.validate_password("short"))
        self.assertIsNone(onboarding.validate_password("has space 1"))
        self.assertEqual(onboarding.validate_password("Str0ng!pass"), "Str0ng!pass")

    def test_username_suffix_refresh_stays_valid(self):
        self.assertIsNotNone(onboarding.validate_username(onboarding.refresh_username_suffix("ahmad482")))


class PhoneVerificationTests(unittest.TestCase):
    def test_normalizes_whitespace_but_preserves_international_number(self):
        self.assertEqual(normalize_contact_phone("  +963 944-123-456  "), "+963 944-123-456")

    def test_rejects_empty_malformed_and_unreasonable_numbers(self):
        for value in (None, "", "abc12345", "+123", "1" * 21):
            with self.subTest(value=value):
                self.assertIsNone(normalize_contact_phone(value))

    def test_contact_must_belong_to_sending_telegram_user(self):
        own = Contact(phone_number="+963944123456", first_name="Test", user_id=12345)
        someone_elses = Contact(phone_number="+963944123456", first_name="Test", user_id=67890)
        manually_entered = Contact(phone_number="+963944123456", first_name="Test")
        self.assertTrue(is_own_contact(own, 12345))
        self.assertFalse(is_own_contact(someone_elses, 12345))
        self.assertFalse(is_own_contact(manually_entered, 12345))


if __name__ == "__main__":
    unittest.main()
