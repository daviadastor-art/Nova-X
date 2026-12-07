import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from telegram_bot.handlers import menu


class WheelMenuDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_wheel_banner_falls_back_to_text_without_deleting_menu(self):
        message = SimpleNamespace(
            photo=None,
            answer_photo=AsyncMock(side_effect=FileNotFoundError("wheel banner missing")),
            answer=AsyncMock(),
            edit_text=AsyncMock(),
            delete=AsyncMock(),
        )
        callback = SimpleNamespace(
            from_user=SimpleNamespace(id=12345),
            message=message,
        )
        state = {
            "current_spins": 0,
            "free_spins": 0,
            "paid_spins": 0,
            "used_spins": 0,
        }
        with patch.object(menu.asyncio, "to_thread", new=AsyncMock(return_value=state)), patch.object(
            menu, "safe_answer_callback", new=AsyncMock()
        ):
            await menu.wheel_menu_callback(callback)

        message.answer_photo.assert_awaited_once()
        message.answer.assert_awaited_once()
        self.assertIn("عجلة الحظ", message.answer.await_args.args[0])
        self.assertIsNotNone(message.answer.await_args.kwargs["reply_markup"])
        message.delete.assert_not_awaited()
        message.edit_text.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
