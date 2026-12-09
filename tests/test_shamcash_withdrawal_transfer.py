import asyncio
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from integrations import syriatel_cash as api
from telegram_bot.handlers import admin
from telegram_bot.handlers import menu


class FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self.body = body

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def json(self, content_type=None):
        return self.body


class FakeSession:
    def __init__(self, response=None, post_error=None, **kwargs):
        self.response = response
        self.post_error = post_error
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def post(self, url, headers=None, data=None, allow_redirects=True):
        self.calls.append({
            "url": url,
            "headers": headers,
            "data": data,
            "allow_redirects": allow_redirects,
        })
        if self.post_error:
            raise self.post_error
        return self.response


class ShamCashTransferApiTests(unittest.TestCase):
    def setUp(self):
        self.old_token = getattr(api.settings, "SYRIATEL_API_TOKEN", None)
        self.old_source = getattr(api.settings, "SHAM_CASH_TRANSFER_SOURCE_ACCOUNT_ADDRESS", None)
        self.old_confirm = getattr(api.settings, "SHAM_CASH_TRANSFER_CONFIRM_CODE", None)
        api.settings.SYRIATEL_API_TOKEN = "test-api-key"
        api.settings.SHAM_CASH_TRANSFER_SOURCE_ACCOUNT_ADDRESS = "source-account"
        api.settings.SHAM_CASH_TRANSFER_CONFIRM_CODE = "0012"

    def tearDown(self):
        api.settings.SYRIATEL_API_TOKEN = self.old_token
        api.settings.SHAM_CASH_TRANSFER_SOURCE_ACCOUNT_ADDRESS = self.old_source
        api.settings.SHAM_CASH_TRANSFER_CONFIRM_CODE = self.old_confirm

    def test_documented_endpoint_and_form_fields_are_used(self):
        key = str(uuid.uuid4())
        response = FakeResponse(200, {
            "success": True,
            "data": {
                "recipient": {"address": "recipient-account"},
                "transfer": {"amount": "5.00", "currency": "USD"},
            },
        })
        session = FakeSession(response=response)
        with patch.object(api.aiohttp, "ClientSession", return_value=session):
            result = asyncio.run(api.transfer_shamcash(
                recipient="recipient-account",
                amount="5.00",
                currency="USD",
                idempotency_key=key,
                request_id=34,
            ))

        self.assertTrue(result["ok"])
        self.assertEqual(len(session.calls), 1)
        call = session.calls[0]
        self.assertEqual(call["url"], "https://apisyria.com/api/v1?resource=shamcash&action=transfer")
        self.assertEqual(call["headers"]["X-Api-Key"], "test-api-key")
        self.assertNotIn("test-api-key", call["url"])
        self.assertFalse(call["allow_redirects"])
        self.assertEqual(call["data"]["account_address"], "source-account")
        self.assertEqual(call["data"]["receive_key"], "recipient-account")
        self.assertEqual(call["data"]["currency"], "USD")
        self.assertEqual(call["data"]["idempotency_key"], key)
        self.assertEqual(call["data"]["confirm_code"], "0012")

    def test_nonmatching_success_payload_is_uncertain(self):
        response = FakeResponse(200, {
            "success": True,
            "data": {
                "recipient": {"address": "someone-else"},
                "transfer": {"amount": "10", "currency": "SYP"},
            },
        })
        session = FakeSession(response=response)
        with patch.object(api.aiohttp, "ClientSession", return_value=session):
            result = asyncio.run(api.transfer_shamcash(
                recipient="recipient-account",
                amount="10",
                currency="SYP",
                idempotency_key=str(uuid.uuid4()),
                request_id=35,
            ))
        self.assertFalse(result["ok"])
        self.assertTrue(result["uncertain"])
        self.assertEqual(result["reason"], "response_mismatch")

    def test_http_validation_failure_is_definitive_and_transport_error_is_uncertain(self):
        rejected = FakeSession(response=FakeResponse(422, {"success": False}))
        with patch.object(api.aiohttp, "ClientSession", return_value=rejected):
            result = asyncio.run(api.transfer_shamcash(
                recipient="recipient-account",
                amount="10",
                currency="SYP",
                idempotency_key=str(uuid.uuid4()),
                request_id=36,
            ))
        self.assertFalse(result["ok"])
        self.assertFalse(result["uncertain"])
        self.assertEqual(result["reason"], "provider_rejected")
        self.assertEqual(len(rejected.calls), 1)

        failed = FakeSession(post_error=api.aiohttp.ClientError("offline"))
        with patch.object(api.aiohttp, "ClientSession", return_value=failed):
            result = asyncio.run(api.transfer_shamcash(
                recipient="recipient-account",
                amount="10",
                currency="SYP",
                idempotency_key=str(uuid.uuid4()),
                request_id=37,
            ))
        self.assertTrue(result["uncertain"])
        self.assertEqual(result["reason"], "network_error")
        self.assertEqual(len(failed.calls), 1)

    def test_repeating_the_same_request_reuses_caller_supplied_idempotency_key(self):
        key = str(uuid.uuid4())
        sessions = []

        def make_session(**kwargs):
            session = FakeSession(response=FakeResponse(503, {"success": False}))
            sessions.append(session)
            return session

        with patch.object(api.aiohttp, "ClientSession", side_effect=make_session):
            for _ in range(2):
                asyncio.run(api.transfer_shamcash(
                    recipient="recipient-account",
                    amount="10",
                    currency="SYP",
                    idempotency_key=key,
                    request_id=38,
                ))

        self.assertEqual(len(sessions), 2)
        self.assertEqual(
            sessions[0].calls[0]["data"]["idempotency_key"],
            sessions[1].calls[0]["data"]["idempotency_key"],
        )
        self.assertEqual(len(sessions[0].calls), 1)
        self.assertEqual(len(sessions[1].calls), 1)

    def test_missing_source_account_does_not_call_api(self):
        api.settings.SHAM_CASH_TRANSFER_SOURCE_ACCOUNT_ADDRESS = ""
        with patch.object(api.aiohttp, "ClientSession") as client_session:
            result = asyncio.run(api.transfer_shamcash(
                recipient="recipient-account",
                amount="10",
                currency="SYP",
                idempotency_key=str(uuid.uuid4()),
                request_id=39,
            ))
        self.assertEqual(result["reason"], "not_configured")
        client_session.assert_not_called()


class ShamCashTransferKeyboardTests(unittest.TestCase):
    def test_uncertain_result_does_not_offer_rejection_or_refund(self):
        keyboard = admin._shamcash_transfer_keyboard(42, uncertain=True)
        callback_data = [button.callback_data for row in keyboard.inline_keyboard for button in row]
        self.assertIn("transfer_withdraw_42", callback_data)
        self.assertIn("manual_confirm_withdraw_42", callback_data)
        self.assertNotIn("reject_withdraw_42", callback_data)

    def test_definite_failure_can_be_retried_or_rejected(self):
        keyboard = admin._shamcash_transfer_keyboard(43, uncertain=False)
        callback_data = [button.callback_data for row in keyboard.inline_keyboard for button in row]
        self.assertIn("transfer_withdraw_43", callback_data)
        self.assertIn("reject_withdraw_43", callback_data)
        self.assertNotIn("manual_confirm_withdraw_43", callback_data)


class FakeRepositoryCursor:
    def __init__(self, tx):
        self.tx = tx
        self.queries = []

    def execute(self, query, params=None):
        self.queries.append((query, params))

    def fetchone(self):
        if isinstance(self.tx, list):
            return self.tx.pop(0)
        return self.tx

    def close(self):
        pass


class FakeRepositoryConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.rolled_back = False
        self.committed = False

    def cursor(self):
        return self._cursor

    def rollback(self):
        self.rolled_back = True

    def commit(self):
        self.committed = True


class ShamCashWithdrawalRepositoryCreationTests(unittest.TestCase):
    def test_create_withdrawal_passes_idempotency_uuid_as_castable_text(self):
        from database import repository

        cursor = FakeRepositoryCursor([(5000,), None, (4500,), (71,)])
        connection = FakeRepositoryConnection(cursor)
        with patch.object(repository.DatabaseManager, "get_connection", return_value=connection), \
                patch.object(repository.DatabaseManager, "put_connection"):
            result = repository.create_withdraw_transaction_atomic(
                telegram_id="123",
                amount=500,
                payment_method="sham_syp",
                transfer_number="Code: NOVAX-W-TEST | Recipient: recipient-account",
                withdraw_recipient="recipient-account",
                withdraw_net_amount=450,
                withdraw_currency="SYP",
            )

        self.assertTrue(result["success"])
        self.assertTrue(connection.committed)
        insert_query, insert_params = cursor.queries[-1]
        self.assertIn("%s::uuid", insert_query)
        idempotency_key = insert_params[-2]
        self.assertIsInstance(idempotency_key, str)
        self.assertEqual(str(uuid.UUID(idempotency_key)), idempotency_key)


class ShamCashWithdrawalRefundGuardTests(unittest.TestCase):
    def test_rejection_never_refunds_when_payout_may_have_landed(self):
        from database import repository

        for transfer_state in ("processing", "uncertain", "succeeded", "manual_confirmed"):
            with self.subTest(transfer_state=transfer_state):
                cursor = FakeRepositoryCursor({
                    "type": "withdraw_bot",
                    "status": "pending",
                    "withdraw_transfer_state": transfer_state,
                })
                connection = FakeRepositoryConnection(cursor)
                with patch.object(repository.DatabaseManager, "get_connection", return_value=connection), \
                        patch.object(repository.DatabaseManager, "put_connection"):
                    result = repository.reject_withdraw_transaction_atomic(51, 99, "test")

                self.assertFalse(result["success"])
                self.assertEqual(result["reason"], "transfer_may_have_landed")
                self.assertTrue(connection.rolled_back)
                self.assertEqual(len(cursor.queries), 1)


class ShamCashManualApprovalTests(unittest.TestCase):
    def test_admin_manual_approval_marks_pending_shamcash_as_paid(self):
        from database import repository

        original = {
            "type": "withdraw_bot",
            "payment_method": "sham_syp",
            "status": "pending",
            "withdraw_transfer_state": "ready",
        }
        approved = {**original, "status": "approved", "withdraw_transfer_state": "manual_confirmed"}
        cursor = FakeRepositoryCursor([original, approved])
        connection = FakeRepositoryConnection(cursor)
        with patch.object(repository.DatabaseManager, "get_connection", return_value=connection), \
                patch.object(repository.DatabaseManager, "put_connection"):
            result = repository.manually_approve_shamcash_withdraw_atomic(71, 99)

        self.assertTrue(result["success"])
        self.assertEqual(result["transaction"]["status"], "approved")
        self.assertEqual(result["transaction"]["withdraw_transfer_state"], "manual_confirmed")
        self.assertTrue(connection.committed)
        self.assertEqual(len(cursor.queries), 2)

    def test_manual_approval_is_blocked_during_or_after_ambiguous_api_transfer(self):
        from database import repository

        for transfer_state in ("processing", "uncertain", "succeeded", "manual_confirmed"):
            with self.subTest(transfer_state=transfer_state):
                cursor = FakeRepositoryCursor({
                    "type": "withdraw_bot",
                    "payment_method": "sham_usd",
                    "status": "pending",
                    "withdraw_transfer_state": transfer_state,
                })
                connection = FakeRepositoryConnection(cursor)
                with patch.object(repository.DatabaseManager, "get_connection", return_value=connection), \
                        patch.object(repository.DatabaseManager, "put_connection"):
                    result = repository.manually_approve_shamcash_withdraw_atomic(72, 99)

                self.assertFalse(result["success"])
                self.assertEqual(result["reason"], "transfer_state_blocks_manual_approval")
                self.assertTrue(connection.rolled_back)
                self.assertEqual(len(cursor.queries), 1)


class ShamCashManualApprovalCallbackTests(unittest.TestCase):
    def test_manual_approval_callback_never_calls_provider_api(self):
        tx = {
            "type": "withdraw_bot",
            "payment_method": "sham_syp",
            "status": "approved",
            "withdraw_transfer_state": "manual_confirmed",
            "withdraw_recipient": "recipient-account",
            "withdraw_net_amount": 450,
            "withdraw_currency": "SYP",
            "user_telegram_id": "123",
            "transfer_number": "Code: NOVAX-W-TEST | Recipient: recipient-account",
        }
        callback = SimpleNamespace(
            data="manual_approve_withdraw_71",
            from_user=SimpleNamespace(id=99),
            message=SimpleNamespace(text="Original request", html_text="Original request"),
            bot=object(),
        )

        with patch.object(admin, "ensure_admin_callback", new_callable=AsyncMock, return_value=True), \
                patch.object(admin.repo, "manually_approve_shamcash_withdraw_atomic", return_value={
                    "success": True,
                    "transaction": tx,
                }), \
                patch.object(admin, "safe_edit_status_message", new_callable=AsyncMock) as edit_status, \
                patch.object(admin, "notify_user_about_transaction", new_callable=AsyncMock), \
                patch.object(admin, "send_log_message", new_callable=AsyncMock), \
                patch.object(admin, "safe_answer_callback", new_callable=AsyncMock), \
                patch.object(admin, "transfer_shamcash") as transfer_api:
            asyncio.run(admin.manual_approve_shamcash_withdraw_callback(callback))

        transfer_api.assert_not_called()
        self.assertIn("التحويل اليدوي", edit_status.await_args.args[1])


class ShamCashWithdrawalConfirmationTests(unittest.TestCase):
    def test_confirmation_reads_and_persists_net_amount_and_currency(self):
        state_data = {
            "entered_syp": 1000,
            "withdraw_gateway": "sham_syp",
            "withdraw_recipient": "recipient-account",
            "gross_label": "1,000 SYP",
            "commission_label": "100 SYP",
            "net_label": "900 SYP",
            "net_value": 900.0,
            "currency_label": "SYP",
            "wheel_commission_percent": 0,
        }
        state = SimpleNamespace(
            get_data=AsyncMock(return_value=state_data),
            clear=AsyncMock(),
        )
        user = SimpleNamespace(id=123, username="tester", first_name="Tester")
        callback_message = SimpleNamespace(answer=AsyncMock())
        callback = SimpleNamespace(
            from_user=user,
            message=callback_message,
            bot=object(),
        )
        create_withdraw = Mock(return_value={
            "success": True,
            "tx_id": 7,
            "old_balance": 5000,
        })
        notify_admins = AsyncMock()

        with patch.object(menu.repo, "service_gate_status", return_value=(True, "")), \
                patch.object(menu.repo, "get_user", return_value={"player_id": None, "ichancy_username": None}), \
                patch.object(menu.repo, "create_withdraw_transaction_atomic", create_withdraw), \
                patch.object(menu, "safe_delete_message", new_callable=AsyncMock), \
                patch.object(menu, "safe_answer_callback", new_callable=AsyncMock), \
                patch.object(menu, "send_log_message", new_callable=AsyncMock), \
                patch.object(menu, "notify_admins", new=notify_admins), \
                patch.object(menu, "format_withdraw_admin_message", return_value="withdrawal"), \
                patch.object(menu, "_fmt_syp_dual", side_effect=lambda amount: str(amount)), \
                patch.object(menu, "get_user_menu_keyboard", return_value=None), \
                patch.object(menu.settings, "WITHDRAWAL_GROUP_ID", None):
            asyncio.run(menu.confirm_withdraw_callback(callback, state))

        create_withdraw.assert_called_once()
        self.assertEqual(create_withdraw.call_args.kwargs["withdraw_net_amount"], 900.0)
        self.assertEqual(create_withdraw.call_args.kwargs["withdraw_currency"], "SYP")
        keyboard = notify_admins.call_args.kwargs["reply_markup"]
        callback_data = [button.callback_data for row in keyboard.inline_keyboard for button in row]
        self.assertIn("transfer_withdraw_7", callback_data)
        self.assertIn("manual_approve_withdraw_7", callback_data)
        self.assertIn("reject_withdraw_7", callback_data)

    def test_confirmation_rejects_missing_shamcash_payout_data(self):
        state_data = {
            "entered_syp": 1000,
            "withdraw_gateway": "sham_usd",
            "withdraw_recipient": "recipient-account",
            "gross_label": "10 USD",
            "commission_label": "1 USD",
            "net_label": "9 USD",
        }
        state = SimpleNamespace(
            get_data=AsyncMock(return_value=state_data),
            clear=AsyncMock(),
        )
        user = SimpleNamespace(id=123, username="tester", first_name="Tester")
        callback = SimpleNamespace(
            from_user=user,
            message=SimpleNamespace(answer=AsyncMock()),
            bot=object(),
        )

        with patch.object(menu.repo, "service_gate_status", return_value=(True, "")), \
                patch.object(menu.repo, "get_user", return_value={"player_id": None}), \
                patch.object(menu.repo, "create_withdraw_transaction_atomic") as create_withdraw, \
                patch.object(menu, "safe_answer_callback", new_callable=AsyncMock), \
                patch.object(menu, "get_user_menu_keyboard", return_value=None):
            asyncio.run(menu.confirm_withdraw_callback(callback, state))

        create_withdraw.assert_not_called()
        state.clear.assert_awaited_once()
        callback.message.answer.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
