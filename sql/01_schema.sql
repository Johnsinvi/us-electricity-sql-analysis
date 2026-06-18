-- =====================================================================
-- US Electricity Generation - star schema
-- Source: EIA "Net Generation by State by Type of Producer by Energy
--         Source" (annual_generation_state.xls), 1990-2024.
-- Grain of the fact table: one row per (year, state, producer type,
-- energy source).
-- Written in standard SQL; runs on SQLite (the included build) and,
-- with minimal change, on PostgreSQL / DuckDB.
-- =====================================================================

DROP TABLE IF EXISTS generation;
DROP TABLE IF EXISTS dim_state;
DROP TABLE IF EXISTS dim_energy_source;
DROP TABLE IF EXISTS dim_producer_type;

-- ---- Dimensions --------------------------------------------------------

CREATE TABLE dim_state (
    state_code    TEXT PRIMARY KEY,   -- 2-letter code, or US-TOTAL aggregate
    state_name    TEXT NOT NULL,
    census_region TEXT,               -- Northeast / Midwest / South / West
    is_aggregate  INTEGER NOT NULL DEFAULT 0  -- 1 = national roll-up, not a state
);

CREATE TABLE dim_energy_source (
    energy_source TEXT PRIMARY KEY,
    category      TEXT NOT NULL,      -- Fossil / Nuclear / Renewable / Storage / Other / Total
    is_renewable  INTEGER NOT NULL DEFAULT 0,
    is_total      INTEGER NOT NULL DEFAULT 0   -- 1 = "Total" roll-up row, exclude from mix
);

CREATE TABLE dim_producer_type (
    producer_type TEXT PRIMARY KEY,
    is_total      INTEGER NOT NULL DEFAULT 0   -- 1 = "Total Electric Power Industry" roll-up
);

-- ---- Fact --------------------------------------------------------------

CREATE TABLE generation (
    year           INTEGER NOT NULL,
    state_code     TEXT NOT NULL REFERENCES dim_state(state_code),
    producer_type  TEXT NOT NULL REFERENCES dim_producer_type(producer_type),
    energy_source  TEXT NOT NULL REFERENCES dim_energy_source(energy_source),
    generation_mwh REAL NOT NULL      -- can be negative (e.g. pumped storage)
);

CREATE INDEX idx_gen_year   ON generation(year);
CREATE INDEX idx_gen_state  ON generation(state_code);
CREATE INDEX idx_gen_source ON generation(energy_source);
