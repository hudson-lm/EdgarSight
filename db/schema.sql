CREATE EXTENSION IF NOT EXISTS vector;

-- One row per company on the watchlist.
CREATE TABLE IF NOT EXISTS companies (
    cik              INTEGER PRIMARY KEY,
    ticker           TEXT NOT NULL UNIQUE,
    name             TEXT NOT NULL,
    sic              TEXT,
    sic_description  TEXT,
    fiscal_year_end  TEXT,                -- "MMDD", e.g. "0927" for Apple
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per downloaded 10-K / 10-Q document.
CREATE TABLE IF NOT EXISTS filings (
    accession_number TEXT PRIMARY KEY,
    cik              INTEGER NOT NULL REFERENCES companies (cik),
    form             TEXT NOT NULL,
    filing_date      DATE NOT NULL,
    report_date      DATE,
    accepted_at      TIMESTAMPTZ NOT NULL, -- exact time the SEC received it (used for backtests)
    primary_document TEXT NOT NULL,
    url              TEXT NOT NULL,
    local_path       TEXT
);

CREATE INDEX IF NOT EXISTS idx_filings_cik_form_date
    ON filings (cik, form, filing_date);

-- Every XBRL number from companyfacts.json, exactly as reported.
-- The same number can appear in several filings (e.g. last year's revenue is repeated in this year's 10-K). We keep all of them: if a company restates a number, both the original and the restated value are preserved.
CREATE TABLE IF NOT EXISTS financial_facts (
    id               BIGSERIAL PRIMARY KEY,
    cik              INTEGER NOT NULL REFERENCES companies (cik),
    taxonomy         TEXT NOT NULL,       -- "us-gaap", "dei", ...
    tag              TEXT NOT NULL,       -- e.g. "NetIncomeLoss"
    unit             TEXT NOT NULL,       -- "USD", "shares", "USD/shares"
    period_start     DATE,                -- NULL for point-in-time values (balance sheet)
    period_end       DATE NOT NULL,
    value            NUMERIC NOT NULL,
    accession_number TEXT NOT NULL,       -- the filing that reported this value
    fiscal_year      INTEGER,             -- fiscal year of the FILING, not of the period!
    fiscal_period    TEXT,                -- "FY", "Q1", "Q2", "Q3"
    form             TEXT,
    filed_date       DATE NOT NULL,
    frame            TEXT,
    CONSTRAINT uq_fact UNIQUE NULLS NOT DISTINCT
        (cik, taxonomy, tag, unit, period_start, period_end, accession_number)
);

CREATE INDEX IF NOT EXISTS idx_facts_cik_tag_period
    ON financial_facts (cik, tag, period_end);

-- Maps many XBRL tags to one clean concept name. Filled from config/concepts.yaml.
-- Lower priority number = preferred tag when several tags exist for the same period.
CREATE TABLE IF NOT EXISTS concept_map (
    concept   TEXT NOT NULL,
    taxonomy  TEXT NOT NULL,
    tag       TEXT NOT NULL,
    priority  INTEGER NOT NULL,
    PRIMARY KEY (concept, taxonomy, tag)
);

-- Facts translated into clean concepts, one value per concept, period and filing.
CREATE OR REPLACE VIEW standardized_facts AS
SELECT DISTINCT ON (f.cik, m.concept, f.unit, f.period_start, f.period_end, f.accession_number)
    f.cik,
    m.concept,
    f.unit,
    f.period_start,
    f.period_end,
    f.period_end - f.period_start AS duration_days,
    f.value,
    f.form,
    f.fiscal_year,
    f.fiscal_period,
    f.filed_date,
    f.accession_number,
    f.tag AS source_tag
FROM financial_facts f
JOIN concept_map m
  ON m.taxonomy = f.taxonomy AND m.tag = f.tag
ORDER BY f.cik, m.concept, f.unit, f.period_start, f.period_end, f.accession_number, m.priority;

-- Annual values from 10-Ks, using the most recently filed number for each year
-- (so restatements win). Good for charts. NOT safe for backtests, because it
-- uses information that may not have been public at the time.
CREATE OR REPLACE VIEW annual_financials AS
SELECT DISTINCT ON (s.cik, s.concept, s.period_end)
    c.ticker,
    s.cik,
    s.concept,
    s.period_start,
    s.period_end,
    s.value,
    s.unit,
    s.filed_date,
    s.accession_number,
    s.source_tag
FROM standardized_facts s
JOIN companies c ON c.cik = s.cik
WHERE s.form IN ('10-K', '10-K/A')
  AND (
        s.period_start IS NULL                       -- balance sheet (point in time)
        OR s.duration_days BETWEEN 350 AND 380       -- a full fiscal year
      )
ORDER BY s.cik, s.concept, s.period_end, s.filed_date DESC;


-- annual_financials plus values we can calculate when a company does not report them directly. is_derived = TRUE marks calculated rows.
CREATE OR REPLACE VIEW annual_financials_full AS
-- 1. Values the company reported directly
SELECT ticker, cik, concept, period_start, period_end, value, unit,
       filed_date, accession_number, source_tag, FALSE AS is_derived
FROM annual_financials

UNION ALL

-- 2. Gross profit = revenue - cost of revenue (only when not reported)
SELECT r.ticker, r.cik, 'gross_profit', r.period_start, r.period_end,
       r.value - c.value, r.unit, r.filed_date, r.accession_number,
       'revenue - cost_of_revenue', TRUE
FROM annual_financials r
JOIN annual_financials c
  ON c.cik = r.cik AND c.period_end = r.period_end AND c.concept = 'cost_of_revenue'
WHERE r.concept = 'revenue'
  AND NOT EXISTS (
      SELECT 1 FROM annual_financials g
      WHERE g.cik = r.cik AND g.period_end = r.period_end AND g.concept = 'gross_profit'
  )

UNION ALL

-- 3. Total liabilities = (liabilities + equity) - equity (only when not reported)
SELECT t.ticker, t.cik, 'total_liabilities', t.period_start, t.period_end,
       t.value - e.value, t.unit, t.filed_date, t.accession_number,
       'total_liabilities_and_equity - stockholders_equity', TRUE
FROM annual_financials t
JOIN annual_financials e
  ON e.cik = t.cik AND e.period_end = t.period_end AND e.concept = 'stockholders_equity'
WHERE t.concept = 'total_liabilities_and_equity'
  AND NOT EXISTS (
      SELECT 1 FROM annual_financials l
      WHERE l.cik = t.cik AND l.period_end = t.period_end AND l.concept = 'total_liabilities'
  );

  -- ---------- Stock splits ----------

-- Stock splits, filled from config/splits.yaml. ratio = 4 means 4-for-1.
CREATE TABLE IF NOT EXISTS stock_splits (
    cik         INTEGER NOT NULL REFERENCES companies (cik),
    split_date  DATE NOT NULL,
    ratio       NUMERIC NOT NULL CHECK (ratio > 0),
    PRIMARY KEY (cik, split_date)
);

-- Postgres has sum() but no product(). This defines one, using the built-in
-- numeric multiply function. product(ratio) over 7 and 4 gives exactly 28.
CREATE OR REPLACE AGGREGATE product(NUMERIC) (
    SFUNC = numeric_mul,
    STYPE = NUMERIC,
    INITCOND = '1'
);

-- annual_financials_full with per-share values restated to today's share count.
-- Rule: a value already reflects every split before its filing date, so we
-- only adjust for splits that happened AFTER the value was filed.
CREATE OR REPLACE VIEW annual_financials_adjusted AS
SELECT
    a.*,
    COALESCE(s.factor, 1) AS split_factor,
    CASE
        WHEN a.unit LIKE '%/shares' THEN a.value / COALESCE(s.factor, 1)  -- EPS: divide
        WHEN a.unit = 'shares'      THEN a.value * COALESCE(s.factor, 1)  -- share counts: multiply
        ELSE a.value                                                      -- dollars: unchanged
    END AS adjusted_value
FROM annual_financials_full a
LEFT JOIN LATERAL (
    SELECT product(sp.ratio) AS factor
    FROM stock_splits sp
    WHERE sp.cik = a.cik
      AND sp.split_date > a.filed_date
) s ON TRUE;

-- ---------- Filing text sections ----------

-- Where the clean text of each filing is saved, and how parsing went.
ALTER TABLE filings ADD COLUMN IF NOT EXISTS text_path     TEXT;
ALTER TABLE filings ADD COLUMN IF NOT EXISTS parsed_at     TIMESTAMPTZ;
ALTER TABLE filings ADD COLUMN IF NOT EXISTS missing_items TEXT[];

-- One row per Item section of a filing (e.g. AAPL FY2026 10-K, Item 1A).
-- char_start / char_end point into the clean text file, for exact citations.
CREATE TABLE IF NOT EXISTS filing_sections (
    id               BIGSERIAL PRIMARY KEY,
    accession_number TEXT NOT NULL REFERENCES filings (accession_number) ON DELETE CASCADE,
    part             TEXT NOT NULL,           -- "I", "II", "III", "IV"
    item             TEXT NOT NULL,           -- "1A", "7", ...
    title            TEXT NOT NULL,           -- "Risk Factors"
    char_start       INTEGER NOT NULL,
    char_end         INTEGER NOT NULL,
    text             TEXT NOT NULL,
    n_chars          INTEGER GENERATED ALWAYS AS (length(text)) STORED,
    UNIQUE (accession_number, part, item)
);