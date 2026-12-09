import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import database.repository as repo
from integrations.syriatel_cash import friendly_verification_reason
from telegram_bot.button_editor import button_key
from telegram_bot.handlers import admin, menu


class WheelPrizeOddsTests(unittest.TestCase):
    def test_admin_probability_is_normalized_over_active_prize_weights(self):
        prizes = [
            {'id': 1, 'weight': 15, 'is_active': True},
            {'id': 2, 'weight': 35, 'is_active': True},
            {'id': 3, 'weight': 50, 'is_active': False},
        ]

        self.assertAlmostEqual(admin._wheel_prize_actual_percent(prizes[0], prizes), 30.0)
        self.assertAlmostEqual(admin._wheel_prize_actual_percent(prizes[1], prizes), 70.0)
        self.assertEqual(admin._wheel_prize_actual_percent(prizes[2], prizes), 0.0)


class DepositReviewDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_deposit_review_user_record_is_awaited_before_use(self):
        expected = {'bot_balance': 123, 'player_id': '77', 'ichancy_username': 'player'}
        with patch.object(menu.repo, 'get_user', return_value=expected) as get_user:
            result = await menu._get_deposit_review_user_record('12345')

        get_user.assert_called_once_with('12345')
        self.assertEqual(result, expected)

    def test_provider_errors_are_explained_without_exposing_http_codes(self):
        not_found = friendly_verification_reason({'reason': 'api_http_error', 'http_status': 404})
        already_done = friendly_verification_reason({'reason': 'api_http_error', 'http_status': 409})
        invalid_ref = friendly_verification_reason({'reason': 'invalid_transaction_number'})
        api_failure = friendly_verification_reason({'reason': 'api_http_error', 'http_status': 503})

        self.assertIn('لم يتم العثور على المعاملة', not_found)
        self.assertIn('منفذة أو مسجلة سابقاً', already_done)
        self.assertIn('رقم المعاملة غير صحيح', invalid_ref)
        self.assertIn('خلل مؤقت في خدمة API Syria', api_failure)
        self.assertNotIn('404', not_found)
        self.assertNotIn('503', api_failure)

    def test_user_notice_omits_admin_recheck_button_explanation(self):
        text = menu._user_auto_verification_note({'reason': 'api_http_error', 'http_status': 404})

        self.assertIn('لم يتم العثور على المعاملة', text)
        self.assertIn('طلبك قيد المراجعة اليدوية', text)
        self.assertNotIn('إعادة التحقق', text)
        self.assertNotIn('404', text)

    def test_shamcash_environment_group_overrides_stale_database_channel(self):
        with (
            patch.object(menu.repo, 'get_bot_settings', return_value={
                'shamcash_auto_mode': 'auto_approve',
                'shamcash_auto_channel_id': '-100old-channel',
            }),
            patch.object(menu.settings, 'SHAM_CASH_REVIEW_GROUP_ID', '-100new-shamcash-group'),
        ):
            mode, target = menu.get_shamcash_auto_config()

        self.assertEqual(mode, 'auto_approve')
        self.assertEqual(target, '-100new-shamcash-group')

    async def test_channel_send_failure_falls_back_to_admin_private_message(self):
        bot = SimpleNamespace(send_message=AsyncMock(side_effect=[RuntimeError('bot is not an administrator'), None]))
        keyboard = object()

        with patch.object(menu, 'get_admin_target_chat_ids', return_value=['8312300160']):
            await menu._send_deposit_review_alert(bot, '-1001234567890', 'review text', keyboard)

        self.assertEqual(bot.send_message.await_count, 2)
        first_call, fallback_call = bot.send_message.await_args_list
        self.assertEqual(first_call.kwargs['chat_id'], '-1001234567890')
        self.assertEqual(fallback_call.kwargs['chat_id'], '8312300160')
        self.assertEqual(fallback_call.kwargs['text'], 'review text')
        self.assertIs(fallback_call.kwargs['reply_markup'], keyboard)

    async def test_user_details_button_posts_details_into_regular_group(self):
        details = {
            'telegram_id': '12345', 'telegram_username': 'customer', 'ichancy_username': 'player',
            'player_id': '77', 'bot_balance': 100, 'game_balance': 200, 'terms_accepted': True,
            'tx_count': 3, 'pending_count': 1, 'approved_count': 1, 'rejected_count': 1, 'ref_count': 2,
        }
        callback = SimpleNamespace(
            data='user_details_12345',
            from_user=SimpleNamespace(id=8312300160),
            message=SimpleNamespace(chat=SimpleNamespace(type='group', id=-1001234567890)),
            bot=SimpleNamespace(send_message=AsyncMock()),
        )
        with (
            patch.object(admin, 'ensure_admin_callback', new=AsyncMock(return_value=True)),
            patch.object(admin.repo, 'get_user_details', return_value=details),
            patch.object(admin, 'safe_answer_callback', new=AsyncMock()),
        ):
            await admin.user_details_callback(callback)

        callback.bot.send_message.assert_awaited_once()
        self.assertEqual(callback.bot.send_message.await_args.kwargs['chat_id'], -1001234567890)
        self.assertIn('تفاصيل المستخدم', callback.bot.send_message.await_args.kwargs['text'])


class ManualDepositRecheckTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tx = {
            'id': 41,
            'status': 'pending',
            'payment_method': 'syriatel',
            'amount': 25000,
            'transfer_number': 'Code: 123ABC | Info: 987654321',
            'created_at': None,
            'external_ref': None,
        }

    def callback(self):
        message = SimpleNamespace(answer=AsyncMock())
        return SimpleNamespace(
            data='recheck_dep_41',
            from_user=SimpleNamespace(id=8312300160),
            answer=AsyncMock(),
            message=message,
        )

    async def invoke(self, callback, result, *, duplicate=False, status='pending'):
        tx = dict(self.tx)
        tx['status'] = status
        with (
            patch.object(admin, 'ensure_admin_callback', new=AsyncMock(return_value=True)),
            patch.object(admin.repo, 'get_transaction_by_id', return_value=tx),
            patch.object(admin, 'verify_incoming_deposit', new=AsyncMock(return_value=result)) as verify,
            patch.object(admin.repo, 'is_external_ref_used', return_value=duplicate),
            patch.object(admin.repo, 'set_transaction_external_ref') as set_ref,
        ):
            await admin.recheck_deposit_callback(callback)
        return verify, set_ref

    async def test_api_http_error_keeps_request_pending_and_does_not_save_reference(self):
        callback = self.callback()
        verify, set_ref = await self.invoke(
            callback, {'ok': False, 'reason': 'api_http_error', 'http_status': 503}
        )
        verify.assert_awaited_once()
        set_ref.assert_not_called()
        rendered = callback.message.answer.await_args.args[0]
        self.assertIn('خلل مؤقت في خدمة API Syria', rendered)
        self.assertNotIn('HTTP 503', rendered)
        self.assertIn('بقي الطلب معلّقاً', rendered)

    async def test_successful_recheck_saves_external_reference_but_does_not_approve(self):
        callback = self.callback()
        verify, set_ref = await self.invoke(
            callback, {'ok': True, 'external_ref': 'provider-987654321'}
        )
        verify.assert_awaited_once()
        set_ref.assert_called_once_with(41, 'provider-987654321')
        self.assertIn('لم تتم إضافة أي رصيد', callback.message.answer.await_args.args[0])

    async def test_no_match_leaves_request_pending_without_external_reference(self):
        callback = self.callback()
        _, set_ref = await self.invoke(callback, {'ok': False, 'reason': 'not_found'})
        set_ref.assert_not_called()
        self.assertIn('لم يتم العثور على المعاملة', callback.message.answer.await_args.args[0])

    async def test_duplicate_external_reference_is_saved_and_flagged(self):
        callback = self.callback()
        _, set_ref = await self.invoke(
            callback, {'ok': True, 'external_ref': 'already-used'}, duplicate=True
        )
        set_ref.assert_called_once_with(41, 'already-used')
        rendered = callback.message.answer.await_args.args[0]
        self.assertIn('مستخدم في إيداع مقبول سابقاً', rendered)
        self.assertIn('لم يُضف رصيد', rendered)

    async def test_already_reviewed_request_does_not_call_provider(self):
        callback = self.callback()
        with (
            patch.object(admin, 'ensure_admin_callback', new=AsyncMock(return_value=True)),
            patch.object(admin.repo, 'get_transaction_by_id', return_value={**self.tx, 'status': 'approved'}),
            patch.object(admin, 'verify_incoming_deposit', new=AsyncMock()) as verify,
        ):
            await admin.recheck_deposit_callback(callback)
        verify.assert_not_awaited()
        callback.answer.assert_awaited_once()


class AtomicDepositDuplicateReferenceTests(unittest.TestCase):
    def test_recheck_actions_are_not_exposed_to_button_editor(self):
        self.assertEqual(button_key(callback='recheck_dep_41'), (None, 'recheck_dep_41'))
        self.assertEqual(button_key(callback='recheck_oxapay_52'), (None, 'recheck_oxapay_52'))

    def test_approved_reference_is_rejected_before_any_balance_update(self):
        class Cursor:
            def __init__(self):
                self.queries = []
                self.fetchone_calls = 0

            def execute(self, query, params=None):
                self.queries.append(query)

            def fetchone(self):
                self.fetchone_calls += 1
                if self.fetchone_calls == 1:
                    return ('pending', 'same-provider-ref', None)
                return (99,)

            def close(self):
                pass

        class Connection:
            def __init__(self):
                self.db_cursor = Cursor()
                self.rolled_back = False

            def cursor(self):
                return self.db_cursor

            def rollback(self):
                self.rolled_back = True

        connection = Connection()
        with (
            patch.object(repo.DatabaseManager, 'get_connection', return_value=connection),
            patch.object(repo.DatabaseManager, 'put_connection'),
        ):
            result = repo.approve_deposit_atomic(
                telegram_id='123', deposit_amount=25000, bonus_amount=0, tx_id=41
            )

        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'duplicate_external_ref')
        self.assertTrue(connection.rolled_back)
        self.assertFalse(any('UPDATE users' in query for query in connection.db_cursor.queries))


class OxaPayAdminRecheckTests(unittest.IsolatedAsyncioTestCase):
    def callback(self):
        message = SimpleNamespace(answer=AsyncMock())
        return SimpleNamespace(
            data='recheck_oxapay_52',
            from_user=SimpleNamespace(id=8312300160),
            answer=AsyncMock(),
            message=message,
            bot=SimpleNamespace(send_message=AsyncMock()),
        )

    async def test_api_unavailable_keeps_request_pending(self):
        callback = self.callback()
        tx = {
            'id': 52, 'status': 'pending', 'payment_method': 'usdt_trc',
            'oxapay_track_id': 'track-52', 'oxapay_order_id': 'NOVAX-52',
            'user_telegram_id': '1001',
        }
        with (
            patch.object(admin, 'ensure_admin_callback', new=AsyncMock(return_value=True)),
            patch.object(admin.repo, 'get_transaction_by_id', return_value=tx),
            patch.object(admin.oxapay, 'get_payment_information', new=AsyncMock(side_effect=RuntimeError('unavailable'))),
            patch.object(admin.repo, 'complete_oxapay_payment_atomic') as complete,
        ):
            await admin.recheck_oxapay_deposit_callback(callback)
        complete.assert_not_called()
        self.assertIn('بقي الطلب معلّقاً', callback.message.answer.await_args.args[0])

    async def test_paid_result_confirms_without_credit_until_admin_approval(self):
        callback = self.callback()
        tx = {
            'id': 52, 'status': 'pending', 'payment_method': 'usdt_trc',
            'oxapay_track_id': 'track-52', 'oxapay_order_id': 'NOVAX-52',
            'user_telegram_id': '1001', 'expected_crypto_amount': '10',
        }
        payment = {
            'status': 'paid', 'currency': 'USDT', 'amount': '10',
            'txs': [{'tx_hash': 'hash-52'}],
        }
        with (
            patch.object(admin, 'ensure_admin_callback', new=AsyncMock(return_value=True)),
            patch.object(admin.repo, 'get_transaction_by_id', return_value=tx),
            patch.object(admin.oxapay, 'get_payment_information', new=AsyncMock(return_value=payment)),
            patch.object(admin.repo, 'complete_oxapay_payment_atomic') as complete,
            patch.object(admin.repo, 'set_pending_transaction_payment_tx_hash') as set_hash,
        ):
            await admin.recheck_oxapay_deposit_callback(callback)
        complete.assert_not_called()
        set_hash.assert_called_once_with(52, 'hash-52')
        callback.bot.send_message.assert_not_awaited()
        self.assertIn('الطلب ما زال معلّقاً ولم يُضف أي رصيد', callback.message.answer.await_args.args[0])


if __name__ == '__main__':
    unittest.main()
