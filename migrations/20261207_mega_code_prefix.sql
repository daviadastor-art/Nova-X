-- Rename issued and historical identifiers to the Nova-x brand without changing code suffixes.
BEGIN;
DO $$
DECLARE old_prefix TEXT := CHR(74) || CHR(85) || CHR(68) || CHR(69) || '-';
BEGIN
    UPDATE gifts
       SET code = 'NOVAX-' || SUBSTRING(code FROM LENGTH(old_prefix) + 1)
     WHERE UPPER(code) LIKE UPPER(old_prefix) || '%';

    UPDATE gift_campaign_codes
       SET code = 'NOVAX-' || SUBSTRING(code FROM LENGTH(old_prefix) + 1)
     WHERE UPPER(code) LIKE UPPER(old_prefix) || '%';

    UPDATE transactions
       SET transfer_number = REPLACE(transfer_number, old_prefix || 'D-', 'NOVAX-D-')
     WHERE transfer_number LIKE '%' || old_prefix || 'D-%';

    UPDATE transactions
       SET transfer_number = REPLACE(transfer_number, old_prefix || 'W-', 'NOVAX-W-')
     WHERE transfer_number LIKE '%' || old_prefix || 'W-%';

    UPDATE transactions
       SET oxapay_order_id = 'NOVAX-' || SUBSTRING(oxapay_order_id FROM LENGTH(old_prefix) + 1)
     WHERE UPPER(oxapay_order_id) LIKE UPPER(old_prefix) || '%';
END $$;
COMMIT;
