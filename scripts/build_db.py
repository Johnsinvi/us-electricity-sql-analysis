"""
Build the US electricity generation database from the EIA source file.

Pipeline:
  1. Read the raw EIA workbook (downloads it if missing).
  2. Clean it (trim codes, fix the US-TOTAL / US-Total casing split,
     drop the blank-state footer row).
  3. Derive three dimension tables (state, energy source, producer type).
  4. Write tidy CSVs to data/ and load everything into a SQLite db
     (energy.db) using the DDL in sql/01_schema.sql.

Run:  python scripts/build_db.py
Deps: pandas, xlrd  (pip install pandas xlrd)
"""
from pathlib import Path
import sqlite3
import urllib.request
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
XLS = DATA / "annual_generation_state.xls"
DB = ROOT / "energy.db"
SCHEMA = ROOT / "sql" / "01_schema.sql"
SOURCE_URL = "https://www.eia.gov/electricity/data/state/annual_generation_state.xls"

# US Census region for every state code (50 states + DC).
REGION = {
    "Northeast": ["CT", "ME", "MA", "NH", "RI", "VT", "NJ", "NY", "PA"],
    "Midwest":   ["IL", "IN", "MI", "OH", "WI", "IA", "KS", "MN", "MO", "NE", "ND", "SD"],
    "South":     ["DE", "FL", "GA", "MD", "NC", "SC", "VA", "DC", "WV",
                  "AL", "KY", "MS", "TN", "AR", "LA", "OK", "TX"],
    "West":      ["AZ", "CO", "ID", "MT", "NV", "NM", "UT", "WY",
                  "AK", "CA", "HI", "OR", "WA"],
}
CODE_TO_REGION = {c: r for r, codes in REGION.items() for c in codes}

STATE_NAME = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii",
    "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming",
}

# Energy source -> (category, is_renewable)
SOURCE_META = {
    "Coal":                            ("Fossil", 0),
    "Natural Gas":                     ("Fossil", 0),
    "Petroleum":                       ("Fossil", 0),
    "Other Gases":                     ("Fossil", 0),
    "Nuclear":                         ("Nuclear", 0),
    "Hydroelectric Conventional":      ("Renewable", 1),
    "Wind":                            ("Renewable", 1),
    "Solar Thermal and Photovoltaic":  ("Renewable", 1),
    "Geothermal":                      ("Renewable", 1),
    "Wood and Wood Derived Fuels":     ("Renewable", 1),
    "Other Biomass":                   ("Renewable", 1),
    "Pumped Storage":                  ("Storage", 0),
    "Other":                           ("Other", 0),
    "Total":                           ("Total", 0),
}


def load_raw() -> pd.DataFrame:
    if not XLS.exists():
        print(f"Source file not found, downloading from EIA ...")
        DATA.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(SOURCE_URL, XLS)
    df = pd.read_excel(XLS, engine="xlrd", header=1)
    df.columns = [c.strip() for c in df.columns]
    return df.rename(columns={
        "YEAR": "year",
        "STATE": "state_code",
        "TYPE OF PRODUCER": "producer_type",
        "ENERGY SOURCE": "energy_source",
        "GENERATION (Megawatthours)": "generation_mwh",
    })


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["state_code"] = df["state_code"].astype(str).str.strip()
    # Collapse the two casings of the national roll-up into one code.
    df["state_code"] = df["state_code"].replace({"US-Total": "US-TOTAL"})
    # Drop the blank-state footer row(s).
    df = df[df["state_code"] != ""]
    df["year"] = df["year"].astype(int)
    df["generation_mwh"] = df["generation_mwh"].astype(float)
    known = set(STATE_NAME) | {"US-TOTAL"}
    unknown = set(df["state_code"]) - known
    if unknown:
        raise ValueError(f"Unexpected state codes: {unknown}")
    return df.reset_index(drop=True)


def build_dimensions(df: pd.DataFrame):
    states = []
    for code in sorted(df["state_code"].unique()):
        if code == "US-TOTAL":
            states.append(("US-TOTAL", "United States (national total)", None, 1))
        else:
            states.append((code, STATE_NAME[code], CODE_TO_REGION[code], 0))
    dim_state = pd.DataFrame(states, columns=["state_code", "state_name", "census_region", "is_aggregate"])

    sources = []
    for src in sorted(df["energy_source"].unique()):
        cat, ren = SOURCE_META[src]
        sources.append((src, cat, ren, 1 if src == "Total" else 0))
    dim_source = pd.DataFrame(sources, columns=["energy_source", "category", "is_renewable", "is_total"])

    producers = []
    for p in sorted(df["producer_type"].unique()):
        producers.append((p, 1 if p == "Total Electric Power Industry" else 0))
    dim_producer = pd.DataFrame(producers, columns=["producer_type", "is_total"])

    return dim_state, dim_source, dim_producer


def main():
    raw = load_raw()
    df = clean(raw)
    dim_state, dim_source, dim_producer = build_dimensions(df)

    fact = df[["year", "state_code", "producer_type", "energy_source", "generation_mwh"]]

    DATA.mkdir(parents=True, exist_ok=True)
    fact.to_csv(DATA / "generation.csv", index=False)
    dim_state.to_csv(DATA / "dim_state.csv", index=False)
    dim_source.to_csv(DATA / "dim_energy_source.csv", index=False)
    dim_producer.to_csv(DATA / "dim_producer_type.csv", index=False)

    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA.read_text())
    dim_state.to_sql("dim_state", con, if_exists="append", index=False)
    dim_source.to_sql("dim_energy_source", con, if_exists="append", index=False)
    dim_producer.to_sql("dim_producer_type", con, if_exists="append", index=False)
    fact.to_sql("generation", con, if_exists="append", index=False)
    con.commit()

    print("Built energy.db")
    print(f"  generation rows : {len(fact):,}")
    print(f"  years           : {df.year.min()}-{df.year.max()}")
    print(f"  states           : {dim_state[dim_state.is_aggregate == 0].shape[0]} (+1 national aggregate)")
    print(f"  energy sources  : {dim_source.shape[0]}")

    # Validation: national 'Total' should equal the sum of the 50 states + DC.
    chk = con.execute("""
        WITH agg AS (
            SELECT generation_mwh AS national
            FROM generation
            WHERE state_code='US-TOTAL' AND producer_type='Total Electric Power Industry'
              AND energy_source='Total' AND year=2024),
        states AS (
            SELECT SUM(generation_mwh) AS summed
            FROM generation
            WHERE state_code<>'US-TOTAL' AND producer_type='Total Electric Power Industry'
              AND energy_source='Total' AND year=2024)
        SELECT national, summed, ROUND(100.0*(summed-national)/national, 4) AS pct_diff
        FROM agg, states
    """).fetchone()
    print(f"  validation 2024 : national={chk[0]:,.0f}  sum(states)={chk[1]:,.0f}  diff={chk[2]}%")
    con.close()


if __name__ == "__main__":
    main()
