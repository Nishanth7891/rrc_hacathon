-- ============================================================
-- Kisan Voice Agent — Initial Migration (001)
-- All 8 tables from FINAL_PROJECT.md §7
-- ============================================================

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================
-- 1. farmers
-- ============================================================
CREATE TABLE IF NOT EXISTS farmers (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    phone        text UNIQUE NOT NULL,
    name         text,
    language     text NOT NULL DEFAULT 'hi',    -- BCP-47 / ISO 639-1
    village      text,
    district     text,
    state        text,
    lat          numeric(9, 6),
    lng          numeric(9, 6),
    land_size    numeric(10, 3),
    land_unit    text NOT NULL DEFAULT 'acre',  -- 'acre' | 'bigha' | 'hectare'
    bigha_to_ha  numeric(6, 4) DEFAULT 0.2529, -- conversion factor (varies by region)
    consent      boolean NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_farmers_phone ON farmers (phone);
CREATE INDEX IF NOT EXISTS idx_farmers_state  ON farmers (state);

-- Auto-update updated_at
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_farmers_updated_at ON farmers;
CREATE TRIGGER trg_farmers_updated_at
    BEFORE UPDATE ON farmers
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- ============================================================
-- 2. crops
-- ============================================================
CREATE TABLE IF NOT EXISTS crops (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    farmer_id        uuid NOT NULL REFERENCES farmers (id) ON DELETE CASCADE,
    crop             text NOT NULL,
    quantity_quintal numeric(10, 2),
    active           boolean NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_crops_farmer ON crops (farmer_id);
CREATE INDEX IF NOT EXISTS idx_crops_active  ON crops (farmer_id, active) WHERE active = true;

-- ============================================================
-- 3. episodes
-- ============================================================
CREATE TABLE IF NOT EXISTS episodes (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    farmer_id   uuid NOT NULL REFERENCES farmers (id) ON DELETE CASCADE,
    kind        text NOT NULL,   -- 'mandi_query' | 'scheme_check' | 'greeting' | 'alert'
    summary     text,
    payload     jsonb,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_episodes_farmer      ON episodes (farmer_id);
CREATE INDEX IF NOT EXISTS idx_episodes_kind        ON episodes (kind);
CREATE INDEX IF NOT EXISTS idx_episodes_farmer_time ON episodes (farmer_id, created_at DESC);

-- ============================================================
-- 4. mandis (reference table — coordinates of mandi markets)
-- ============================================================
CREATE TABLE IF NOT EXISTS mandis (
    name      text PRIMARY KEY,
    state     text NOT NULL,
    district  text,
    lat       numeric(9, 6),
    lng       numeric(9, 6)
);

CREATE INDEX IF NOT EXISTS idx_mandis_state ON mandis (state);

-- Seed a few representative mandis for demo
INSERT INTO mandis (name, state, district, lat, lng) VALUES
    ('Hubballi',    'Karnataka', 'Dharwad',       15.3647, 75.1240),
    ('Davanagere',  'Karnataka', 'Davanagere',    14.4664, 75.9231),
    ('Gadag',       'Karnataka', 'Gadag',         15.4150, 75.6360),
    ('Pune',        'Maharashtra', 'Pune',         18.5204, 73.8567),
    ('Nashik',      'Maharashtra', 'Nashik',       20.0059, 73.7897),
    ('Lasalgaon',   'Maharashtra', 'Nashik',       20.1333, 74.0167),
    ('Delhi_Azadpur','Delhi',    'North West',    28.7275, 77.1588),
    ('Warangal',    'Telangana',  'Warangal',      17.9784, 79.5941),
    ('Guntur',      'Andhra Pradesh', 'Guntur',   16.3067, 80.4365),
    ('Madurai',     'Tamil Nadu', 'Madurai',       9.9252, 78.1198)
ON CONFLICT (name) DO NOTHING;

-- ============================================================
-- 5. mandi_prices
-- ============================================================
CREATE TABLE IF NOT EXISTS mandi_prices (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    commodity    text NOT NULL,
    mandi        text REFERENCES mandis (name) ON DELETE SET NULL,
    state        text NOT NULL,
    modal_price  numeric(10, 2) NOT NULL,
    min_price    numeric(10, 2),
    max_price    numeric(10, 2),
    price_date   date NOT NULL,
    fetched_at   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_price_range CHECK (
        min_price IS NULL OR max_price IS NULL OR min_price <= max_price
    )
);

CREATE INDEX IF NOT EXISTS idx_mandi_prices_commodity_state_date
    ON mandi_prices (commodity, state, price_date DESC);
CREATE INDEX IF NOT EXISTS idx_mandi_prices_mandi_date
    ON mandi_prices (mandi, price_date DESC);
CREATE INDEX IF NOT EXISTS idx_mandi_prices_fetched
    ON mandi_prices (fetched_at DESC);

-- ============================================================
-- 6. scheme_rules
-- ============================================================
CREATE TABLE IF NOT EXISTS scheme_rules (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    scheme      text NOT NULL,         -- 'PM-KISAN' | 'PMFBY' | 'KCC' | 'RythuSiri'
    rule_json   jsonb NOT NULL,        -- eligibility rules as structured JSON
    source_url  text NOT NULL,
    verified_on date NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_scheme_rules_scheme ON scheme_rules (scheme);

-- Seed scheme rules (hardcoded eligibility logic mirrors Python code)
INSERT INTO scheme_rules (scheme, rule_json, source_url, verified_on) VALUES
(
    'PM-KISAN',
    '{
        "max_land_ha": null,
        "excluded_categories": ["institutional_landholders", "government_employees",
            "income_tax_payers", "doctors_engineers_lawyers_chartered_accountants",
            "former_constitutional_post_holders"],
        "bank_account_required": true,
        "aadhaar_linked_required": true,
        "benefit_inr_per_year": 6000,
        "installments": 3,
        "notes": "All small and marginal farmers; no upper land limit since Feb 2019"
    }',
    'https://pmkisan.gov.in/Documents/RevisedPM-KISANOperationalGuidelines(English).pdf',
    '2024-04-01'
),
(
    'PMFBY',
    '{
        "coverage": "all_food_crops_oilseeds_annual_horticulture",
        "premium_rate_kharif_pct": 2.0,
        "premium_rate_rabi_pct": 1.5,
        "premium_rate_commercial_pct": 5.0,
        "bank_account_required": true,
        "loanee_farmers_mandatory": true,
        "non_loanee_voluntary": true,
        "max_sum_insured_per_ha": "district_notified",
        "notes": "Loanee farmers auto-enrolled. Non-loanee can opt-in before cut-off date."
    }',
    'https://pmfby.gov.in/pdf/PMFBY_Operational_Guidelines_2016.pdf',
    '2024-04-01'
),
(
    'KCC',
    '{
        "eligible_farmers": ["small_marginal", "tenant_farmers", "share_croppers",
            "self_help_groups", "joint_liability_groups"],
        "max_loan_inr": 300000,
        "interest_rate_pct": 7.0,
        "govt_subvention_pct": 2.0,
        "repayment_period_years": 1,
        "collateral_required_above_inr": 160000,
        "documents": ["land_records", "identity_proof", "address_proof", "passport_photo"],
        "notes": "Interest subvention available for timely repayment"
    }',
    'https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12143',
    '2024-04-01'
),
(
    'RythuSiri',
    '{
        "state": "Karnataka",
        "max_land_acres": 5,
        "benefit_inr_per_year": 10000,
        "installments": 2,
        "bank_account_required": true,
        "aadhaar_linked_required": true,
        "must_be_registered_in_ReSAP": true,
        "notes": "Karnataka state scheme; farmers with up to 5 acres of dry land"
    }',
    'https://raitamitra.karnataka.gov.in/ENG/Pages/rythu-siri.aspx',
    '2024-04-01'
)
ON CONFLICT (scheme) DO NOTHING;

-- ============================================================
-- 7. calls
-- ============================================================
CREATE TABLE IF NOT EXISTS calls (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    farmer_id   uuid REFERENCES farmers (id) ON DELETE SET NULL,
    mode        text NOT NULL CHECK (mode IN ('inbound', 'outbound', 'web_mic')),
    transcript  jsonb,    -- [{speaker, text, lang, english_subtitle, timestamp}]
    started_at  timestamptz NOT NULL DEFAULT now(),
    ended_at    timestamptz,
    CONSTRAINT chk_call_times CHECK (ended_at IS NULL OR ended_at >= started_at)
);

CREATE INDEX IF NOT EXISTS idx_calls_farmer    ON calls (farmer_id);
CREATE INDEX IF NOT EXISTS idx_calls_started   ON calls (started_at DESC);
CREATE INDEX IF NOT EXISTS idx_calls_mode      ON calls (mode);

-- ============================================================
-- 8. alerts
-- ============================================================
CREATE TABLE IF NOT EXISTS alerts (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    farmer_id        uuid NOT NULL REFERENCES farmers (id) ON DELETE CASCADE,
    type             text NOT NULL CHECK (type IN ('price_jump', 'rain_risk')),
    condition_json   jsonb NOT NULL,
    last_triggered   timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_alerts_farmer ON alerts (farmer_id);
CREATE INDEX IF NOT EXISTS idx_alerts_type   ON alerts (type);

-- ============================================================
-- 9. impact_ledger
-- ============================================================
CREATE TABLE IF NOT EXISTS impact_ledger (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    farmer_id   uuid REFERENCES farmers (id) ON DELETE SET NULL,
    call_id     uuid REFERENCES calls (id) ON DELETE SET NULL,
    kind        text NOT NULL CHECK (kind IN ('mandi_savings', 'scheme_found', 'application_prepared')),
    amount_inr  numeric(12, 2),
    assumptions jsonb,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_impact_farmer ON impact_ledger (farmer_id);
CREATE INDEX IF NOT EXISTS idx_impact_kind   ON impact_ledger (kind);
CREATE INDEX IF NOT EXISTS idx_impact_date   ON impact_ledger (created_at DESC);

-- ============================================================
-- Row-Level Security (RLS) placeholders for Supabase
-- Enable these after configuring auth in Supabase dashboard
-- ============================================================
-- ALTER TABLE farmers ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE crops ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE episodes ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE calls ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE alerts ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE impact_ledger ENABLE ROW LEVEL SECURITY;
