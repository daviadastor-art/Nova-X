-- Store Telegram photo file IDs for deposit QR images. The bot reuses these IDs when sending photos.
BEGIN;

CREATE TABLE IF NOT EXISTS payment_qr_settings (
    payment_method VARCHAR(50) PRIMARY KEY,
    qr_file_id VARCHAR(255) NOT NULL,
    updated_by VARCHAR(50),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cashier_profile_payment_qr (
    profile_id INTEGER NOT NULL REFERENCES cashier_profiles(id) ON DELETE CASCADE,
    payment_method VARCHAR(50) NOT NULL,
    qr_file_id VARCHAR(255) NOT NULL,
    updated_by VARCHAR(50),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (profile_id, payment_method)
);

COMMIT;
