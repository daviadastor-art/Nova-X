import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from telegram_bot import ai_assistant
from telegram_bot.handlers.start import ai_assistant_answer_handler, get_ai_action_intent, get_ai_action_keyboard
from telegram_bot.middlewares.captcha import start_captcha
from telegram_bot.middlewares.terms_check import get_captcha_prompt_text


class AIAssistantExperienceTests(unittest.TestCase):
    def test_bot_top_up_question_gets_only_the_matching_action(self):
        keyboard = get_ai_action_keyboard("بدي اشحن البوت")
        self.assertIsNotNone(keyboard)
        self.assertEqual(len(keyboard.inline_keyboard), 1)
        self.assertEqual(keyboard.inline_keyboard[0][0].callback_data, "deposit_bot")

    def test_ichancy_top_up_question_gets_game_action(self):
        keyboard = get_ai_action_keyboard("بدي اشحن حساب iChancy")
        self.assertEqual(keyboard.inline_keyboard[0][0].callback_data, "deposit_game_acc")

    def test_ichancy_registration_question_gets_registration_action(self):
        keyboard = get_ai_action_keyboard("بدي إنشاء حساب iChancy")
        self.assertEqual(keyboard.inline_keyboard[0][0].callback_data, "create_ichancy_account")

    def test_general_question_gets_no_action_button(self):
        self.assertIsNone(get_ai_action_keyboard("شو هي عجلة الحظ؟"))

    def test_support_contact_question_gets_support_and_home_buttons(self):
        keyboard = get_ai_action_keyboard("بدي احكي مع الدعم")
        self.assertIsNotNone(keyboard)
        self.assertEqual(len(keyboard.inline_keyboard), 2)
        self.assertEqual(keyboard.inline_keyboard[0][0].text, "تواصل مع الدعم")
        self.assertEqual(keyboard.inline_keyboard[0][0].url, "https://t.me/jooooood")
        self.assertEqual(keyboard.inline_keyboard[1][0].text, "عرض القائمة الرئيسية")
        self.assertEqual(keyboard.inline_keyboard[1][0].callback_data, "back_to_main_menu")

    def test_service_synonyms_map_to_their_matching_actions(self):
        cases = (
            ("بدي عبّي رصيد البوت", "deposit_bot", "deposit_bot"),
            ("بدي اشحن حساب جديد", "deposit_bot", "deposit_bot"),
            ("كيف بسحب مصاري من البوت؟", "withdraw_bot", "withdraw_bot"),
            ("بدي اشحن حساب ايشانسي", "deposit_game", "deposit_game_acc"),
            ("بدي اسحب من اللعبة", "withdraw_game", "withdraw_game_acc"),
            ("كيف بعمل حساب جديد؟", "create_account", "create_ichancy_account"),
            ("بدي ابعت رصيد لصاحبي", "gift_send", "gift_send"),
            ("عندي كود هدية", "gift_redeem", "gift_redeem"),
            ("وين رابط الدعوة؟", "referrals", "referral_menu"),
            ("فرجيني سجل المعاملات", "history", "history_menu"),
            ("بدي لفة مجانية بعجلة الحظ", "wheel", "wheel_menu"),
            ("شو في مسابقات؟", "contests", "contests_menu"),
            ("في عروض أو بونص؟", "offers", "offers_menu"),
            ("مين المتصدرين هالأسبوع؟", "leaderboard", "weekly_leaderboard_menu"),
            ("وين بطاقات التوقع؟", "predictions", "prediction_cards_menu"),
            ("بدي شوف شروط الاستخدام", "terms", "show_terms_only"),
            ("بدي افتح حساب ايشانسي", "ichancy_menu", "ichancy_menu"),
        )
        for question, intent, callback_data in cases:
            with self.subTest(question=question):
                self.assertEqual(get_ai_action_intent(question), intent)
                keyboard = get_ai_action_keyboard(question)
                self.assertEqual(keyboard.inline_keyboard[0][0].callback_data, callback_data)

    def test_link_and_guide_requests_are_classified(self):
        cases = (
            ("افتح ألعاب iChancy", "games"),
            ("بدي فوت على الموقع الرسمي", "website"),
            ("وين رابط تحميل التطبيق؟", "app"),
            ("صفحة البوت على فيسبوك", "facebook"),
            ("علمني طريقة استخدام البوت", "guides"),
        )
        for question, intent in cases:
            with self.subTest(question=question):
                self.assertEqual(get_ai_action_intent(question), intent)

    def test_external_and_guide_intents_build_valid_buttons(self):
        from telegram_bot.handlers import start as start_handler

        with patch.object(start_handler.repo, "get_button_link", return_value="https://example.com"):
            website_button = get_ai_action_keyboard("افتح الموقع الرسمي").inline_keyboard[0][0]
            games_button = get_ai_action_keyboard("افتح ألعاب iChancy").inline_keyboard[0][0]
            facebook_button = get_ai_action_keyboard("صفحة البوت على فيسبوك").inline_keyboard[0][0]
            app_button = get_ai_action_keyboard("تحميل التطبيق").inline_keyboard[0][0]
        self.assertEqual(website_button.url, "https://example.com")
        self.assertEqual(games_button.url, "https://example.com")
        self.assertEqual(facebook_button.url, "https://example.com")
        self.assertEqual(app_button.url, "https://example.com")
        guides_button = get_ai_action_keyboard("شرح البوت").inline_keyboard[0][0]
        self.assertIsNotNone(guides_button.web_app)

    def test_captcha_prompt_has_clear_security_instructions(self):
        start_captcha("test-captcha-prompt")
        prompt = get_captcha_prompt_text("test-captcha-prompt")
        self.assertIn("خطوة أمان لحماية حسابك", prompt)
        self.assertIn("إظهار رمز التحقق", prompt)
        self.assertNotIn("<code><code>", prompt)

    def test_captcha_secret_is_not_written_to_logs(self):
        with self.assertLogs("telegram_bot.middlewares.captcha", level="INFO") as captured:
            captcha = start_captcha("test-captcha-log")
        self.assertNotIn(captcha["code"], "\n".join(captured.output))


class AIAssistantAvailabilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_message_handler_replies_immediately_when_key_is_missing(self):
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=123),
            text="بدي اشحن",
            answer=AsyncMock(),
            answer_chat_action=AsyncMock(),
        )
        state = SimpleNamespace(clear=AsyncMock())
        with patch.object(ai_assistant, "GROQ_API_KEY", ""):
            await ai_assistant_answer_handler(message, state)
        state.clear.assert_awaited_once()
        message.answer.assert_awaited_once()
        self.assertIn("غير متاح حالياً", message.answer.await_args.args[0])
        message.answer_chat_action.assert_not_awaited()

    async def test_support_request_routes_directly_even_when_ai_key_is_missing(self):
        message = SimpleNamespace(
            from_user=SimpleNamespace(id=123),
            text="بدي احكي مع الدعم",
            answer=AsyncMock(),
            answer_chat_action=AsyncMock(),
        )
        state = SimpleNamespace(clear=AsyncMock())
        with patch.object(ai_assistant, "GROQ_API_KEY", ""), \
                patch.object(ai_assistant, "ask_groq", new_callable=AsyncMock) as ask_groq:
            await ai_assistant_answer_handler(message, state)
        state.clear.assert_awaited_once()
        message.answer.assert_awaited_once()
        self.assertIn("فريق الدعم جاهز لمساعدتك", message.answer.await_args.args[0])
        self.assertEqual(len(message.answer.await_args.kwargs["reply_markup"].inline_keyboard), 2)
        ask_groq.assert_not_awaited()
        message.answer_chat_action.assert_not_awaited()

    async def test_missing_api_key_returns_unavailable_message(self):
        with patch.object(ai_assistant, "GROQ_API_KEY", ""):
            answer = await ai_assistant.ask_groq("مرحبا")
        self.assertEqual(answer, ai_assistant.AI_UNAVAILABLE_MESSAGE)

    async def test_groq_request_uses_current_model_and_completion_limit(self):
        class FakeResponse:
            status = 200

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def json(self):
                return {"choices": [{"message": {"content": "أهلاً"}}]}

        class FakeSession:
            def __init__(self, **kwargs):
                self.request = None

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            def post(self, url, *, json, headers):
                self.request = {"url": url, "json": json, "headers": headers}
                return FakeResponse()

        session = FakeSession()
        with patch.object(ai_assistant, "GROQ_API_KEY", "test-key"), \
                patch.object(ai_assistant, "GROQ_MODEL", "openai/gpt-oss-120b"), \
                patch.object(ai_assistant.aiohttp, "ClientSession", return_value=session):
            answer = await ai_assistant.ask_groq("مرحبا")

        self.assertEqual(answer, "أهلاً")
        self.assertEqual(session.request["json"]["model"], "openai/gpt-oss-120b")
        self.assertEqual(session.request["json"]["max_completion_tokens"], 600)
        self.assertNotIn("max_tokens", session.request["json"])

    async def test_network_failure_returns_unavailable_message(self):
        with patch.object(ai_assistant, "GROQ_API_KEY", "test-key"), \
                patch.object(ai_assistant.aiohttp, "ClientSession", side_effect=ai_assistant.aiohttp.ClientError("offline")):
            answer = await ai_assistant.ask_groq("مرحبا")
        self.assertEqual(answer, ai_assistant.AI_UNAVAILABLE_MESSAGE)


if __name__ == "__main__":
    unittest.main()
