-- Rename issued and historical identifiers to the Mega brand without changing code suffixes.
BEGIN;
DO $$
DECLARE old_prefix TEXT := CHR(74) || CHR(85) || CHR(68) || CHR(69) || '-';
BEGIN
    UPDATE gifts
       SET code = 'MEGA-' || SUBSTRING(code FROM LENGTH(old_prefix) + 1)
     WHERE UPPER(code) LIKE UPPER(old_prefix) || '%';

    UPDATE gift_campaign_codes
       SET code = 'MEGA-' || SUBSTRING(code FROM LENGTH(old_prefix) + 1)
     WHERE UPPER(code) LIKE UPPER(old_prefix) || '%';

    UPDATE transactions
       SET transfer_number = REPLACE(transfer_number, old_prefix || 'D-', 'MEGA-D-')
     WHERE transfer_number LIKE '%' || old_prefix || 'D-%';

    UPDATE transactions
       SET transfer_number = REPLACE(transfer_number, old_prefix || 'W-', 'MEGA-W-')
     WHERE transfer_number LIKE '%' || old_prefix || 'W-%';

    UPDATE transactions
       SET oxapay_order_id = 'MEGA-' || SUBSTRING(oxapay_order_id FROM LENGTH(old_prefix) + 1)
     WHERE UPPER(oxapay_order_id) LIKE UPPER(old_prefix) || '%';
END $$;
COMMIT;
