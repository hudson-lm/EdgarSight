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