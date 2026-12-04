-- ============================================================================
-- Phase 1: Setup
-- ============================================================================

-- ---- Extensions ----

-- pgvector adds the "vector" column type and vector indexes (used in Phase 3).
CREATE EXTENSION IF NOT EXISTS vector;


-- ============================================================================
-- Phase 2a: Companies, filings and financial numbers (XBRL)
-- ============================================================================

-- ---- Tables ----

-- One row per company on the watchlist.
CREATE TABLE IF NOT EXISTS companies (
    cik              INTEGER PRIMARY KEY,
    ticker           TEXT NOT NULL UNIQUE,
    name             TEXT NOT NULL,
    sic              TEXT,
    sic_description  TEXT,
    fiscal_year_end  TEXT,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per downloaded 10-K / 10-Q document.
CREATE TABLE IF NOT EXISTS filings (
    accession_number TEXT PRIMARY KEY,     -- SEC filing ID, e.g. 0000320193-25-000079
    cik              INTEGER NOT NULL REFERENCES companies (cik),
    form             TEXT NOT NULL,        -- "10-K" or "10-Q"
    filing_date      DATE NOT NULL,
    report_date      DATE,
    accepted_at      TIMESTAMPTZ NOT NULL, -- exact time the SEC received it (used for backtests)
    primary_document TEXT NOT NULL,
    url              TEXT NOT NULL,
    local_path       TEXT
);

-- Every XBRL number from companyfacts.json, exactly as reported.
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

-- Maps many XBRL tags to one clean concept name. Filled from config/concepts.yaml.
-- Lower priority number = preferred tag when several tags exist for the same period.
CREATE TABLE IF NOT EXISTS concept_map (
    concept   TEXT NOT NULL,
    taxonomy  TEXT NOT NULL,
    tag       TEXT NOT NULL,
    priority  INTEGER NOT NULL,
    PRIMARY KEY (concept, taxonomy, tag)
);

-- ---- Indexes ----

-- Speeds up "this company's 10-Ks, newest first".
CREATE INDEX IF NOT EXISTS idx_filings_cik_form_date
    ON filings (cik, form, filing_date);

-- Speeds up "this company's values for this tag over time".
CREATE INDEX IF NOT EXISTS idx_facts_cik_tag_period
    ON financial_facts (cik, tag, period_end);

-- ---- Views ----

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


-- ============================================================================
-- Phase 2a (extension): Stock splits and split-adjusted per-share values
-- ============================================================================

-- ---- Tables ----

-- Stock splits, filled from config/splits.yaml. ratio = 4 means 4-for-1.
CREATE TABLE IF NOT EXISTS stock_splits (
    cik         INTEGER NOT NULL REFERENCES companies (cik),
    split_date  DATE NOT NULL,
    ratio       NUMERIC NOT NULL CHECK (ratio > 0),
    PRIMARY KEY (cik, split_date)
);

-- ---- Functions ----

-- Postgres has sum() but no product(). This defines one, using the built-in
-- numeric multiply function. product(ratio) over 7 and 4 gives exactly 28.
CREATE OR REPLACE AGGREGATE product(NUMERIC) (
    SFUNC = numeric_mul,   -- what to do with each row: multiply
    STYPE = NUMERIC,       -- type of the running result
    INITCOND = '1'         -- start value: 1 (no splits means no change)
);

-- ---- Views ----

-- annual_financials_full with per-share values restated to today's share count.
-- Rule: a value already reflects every split before its filing date, so we
-- only adjust for splits that happened AFTER the value was filed.
-- This is the view the dashboard reads.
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


-- ============================================================================
-- Phase 2b: Filing text sections
-- ============================================================================

-- ---- Table changes ----

-- Where the clean text of each filing is saved, and how parsing went.
ALTER TABLE filings ADD COLUMN IF NOT EXISTS text_path     TEXT;
ALTER TABLE filings ADD COLUMN IF NOT EXISTS parsed_at     TIMESTAMPTZ;
ALTER TABLE filings ADD COLUMN IF NOT EXISTS missing_items TEXT[];

-- ---- Tables ----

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


-- ============================================================================
-- Phase 3a: Chunks and embeddings
-- ============================================================================

-- ---- Tables ----

-- Sections cut into pieces of about 1,200 characters, each with an embedding
-- (for meaning-based search) and a tsvector (for keyword search).
CREATE TABLE IF NOT EXISTS chunks (
    id           BIGSERIAL PRIMARY KEY,
    section_id   BIGINT NOT NULL REFERENCES filing_sections (id) ON DELETE CASCADE,
    chunk_index  INTEGER NOT NULL,      -- 0, 1, 2, ... within the section
    char_start   INTEGER NOT NULL,      -- position in the clean text file, like sections
    char_end     INTEGER NOT NULL,
    text         TEXT NOT NULL,
    embedding    vector(384) NOT NULL,  -- must match DIMENSIONS in embeddings.py
    tsv          tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    UNIQUE (section_id, chunk_index)
);

-- ---- Indexes ----

-- HNSW: an index for fast "nearest vectors" search (approximate, but very close).
CREATE INDEX IF NOT EXISTS idx_chunks_embedding
    ON chunks USING hnsw (embedding vector_cosine_ops);

-- GIN: an index for fast keyword search on the tsvector column.
CREATE INDEX IF NOT EXISTS idx_chunks_tsv
    ON chunks USING gin (tsv);


-- ============================================================================
-- Phase 3c: Embedding map (2D coordinates for the dashboard)
-- Filled by:  python -m finrag.viz.build_map
-- ============================================================================

-- ---- Tables ----

-- Every chunk's 384-number embedding squeezed down to 2 numbers (x, y) with
-- UMAP, so it can be drawn as a dot. Only for pictures: search always uses the
-- full embedding. Rebuilt from scratch each time build_map runs.
CREATE TABLE IF NOT EXISTS chunk_map (
    chunk_id    BIGINT PRIMARY KEY REFERENCES chunks (id) ON DELETE CASCADE,
    x           REAL NOT NULL,
    y           REAL NOT NULL,
    built_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- Phase 6a: Stock prices (for the event study)
-- Filled by:  python -m finrag.prices
-- ============================================================================

-- ---- Tables ----

-- One row per ticker per trading day, from Yahoo Finance. SPY is stored too,
-- as the market benchmark, so ticker is not a foreign key to companies.
-- adj_close is adjusted for splits and dividends: returns use it.
CREATE TABLE IF NOT EXISTS stock_prices (
    ticker      TEXT NOT NULL,
    trade_date  DATE NOT NULL,
    open        DOUBLE PRECISION NOT NULL,
    high        DOUBLE PRECISION NOT NULL,
    low         DOUBLE PRECISION NOT NULL,
    close       DOUBLE PRECISION NOT NULL,
    adj_close   DOUBLE PRECISION NOT NULL,
    volume      BIGINT NOT NULL,
    loaded_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, trade_date)
);

-- ---- Views ----

-- Daily return: today's adjusted close divided by the previous trading day's,
-- minus 1. LAG looks one row back within the same ticker, ordered by date.
-- The first day of each ticker has no previous day, so its return is NULL.
CREATE OR REPLACE VIEW daily_returns AS
SELECT
    ticker,
    trade_date,
    adj_close,
    adj_close / LAG(adj_close) OVER (PARTITION BY ticker ORDER BY trade_date) - 1 AS ret
FROM stock_prices;

-- Trading days = the days the benchmark traded. Used to count "day 0, +1, +2".
CREATE OR REPLACE VIEW trading_days AS
SELECT trade_date
FROM stock_prices
WHERE ticker = 'SPY';

-- ============================================================================
-- Phase 6c: Filing changes (how much a section changed versus a year earlier)
-- Filled by:  python -m finrag.changes
-- ============================================================================

-- ---- Tables ----

-- One row per filing and section (Risk Factors, MD&A), compared with the same
-- section of the same form about one year earlier. Numbers are ignored, so a
-- change in figures alone does not count as a change in wording.
CREATE TABLE IF NOT EXISTS section_changes (
    accession_number    TEXT NOT NULL REFERENCES filings (accession_number) ON DELETE CASCADE,
    previous_accession  TEXT NOT NULL REFERENCES filings (accession_number) ON DELETE CASCADE,
    title               TEXT NOT NULL,
    similarity          DOUBLE PRECISION NOT NULL,   -- cosine of word counts: 1 = same wording
    change_score        DOUBLE PRECISION GENERATED ALWAYS AS (1 - similarity) STORED,
    n_sentences         INTEGER NOT NULL,            -- sentences in the newer section
    n_added             INTEGER NOT NULL,            -- sentences that are new
    n_removed           INTEGER NOT NULL,            -- sentences that disappeared
    added_sentences     TEXT[] NOT NULL,             -- the longest new sentences, for reading
    removed_sentences   TEXT[] NOT NULL,
    computed_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (accession_number, title)
);

-- Share of this year's sentences that are new: easier to read than the cosine
-- score, which stays close to 0 because common words dominate it.
-- ADD COLUMN IF NOT EXISTS, so it also works on a table created before this line.
ALTER TABLE section_changes ADD COLUMN IF NOT EXISTS new_share DOUBLE PRECISION
    GENERATED ALWAYS AS (n_added::double precision / NULLIF(n_sentences, 0)) STORED;