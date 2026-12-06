-- Reserved game-credit balance for promotional code redemptions.
-- This balance is never added to users.bot_balance and is consumed only by a successful game top-up.
BEGIN;

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS promo_pending_balance BIGINT NOT NULL DEFAULT 0;

ALTER TABLE transactions
    ADD COLUMN IF NOT EXISTS promo_amount_syp BIGINT NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS idx_gift_campaign_redemptions_user_time
    ON gift_campaign_redemptions (user_telegram_id, redeemed_at DESC);

COMMIT;
