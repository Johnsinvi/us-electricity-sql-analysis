# US Electricity Generation: a SQL analysis (1990-2024)

A SQL portfolio project on 35 years of US power generation, using the
official EIA record of net generation by state, producer type, and energy
source. It covers the full workflow an analyst owns: model a messy public
file into a clean star schema, validate it, and answer real questions with
JOINs, CTEs, and window functions.

**Stack:** SQL (SQLite) | Python (pandas) for the ETL | 64,414 fact rows,
51 jurisdictions, 14 energy sources, 1990-2024.

---

## The questions

1. What does the US electricity mix look like today, and how has it shifted since 1990?
2. How fast are renewables actually growing, and when did the curve bend?
3. Which states carry the grid, and what fuel does each one lean on?
4. Where did the coal fleet retire the hardest?

---

## Dataset

| | |
|---|---|
| Source | US Energy Information Administration (EIA) - [Net Generation by State by Type of Producer by Energy Source](https://www.eia.gov/electricity/data/state/) |
| File | `annual_generation_state.xls` (released Sep 2025, data through 2024) |
| Grain | one row per year x state x producer type x energy source |
| Units | megawatt-hours (MWh); the analysis reports terawatt-hours (1 TWh = 1,000,000 MWh) |
| License | US government public domain |

## Data model

The raw file is a single flat sheet. I modelled it into a star schema so the
analytical queries stay readable and the categorical logic (which sources are
renewable, which rows are roll-ups) lives in dimensions, not in every `WHERE`
clause.

```
        dim_state              dim_energy_source          dim_producer_type
  (code, name, region,     (source, category,           (producer_type,
   is_aggregate)            is_renewable, is_total)       is_total)
        |                          |                          |
        +--------------------------+--------------------------+
                                   |
                              generation  (fact)
                    year, state_code, producer_type,
                    energy_source, generation_mwh
```

Full DDL: [`sql/01_schema.sql`](sql/01_schema.sql).

## Data cleaning decisions

The source file looks tidy but has the usual traps. Each was handled
explicitly in [`scripts/build_db.py`](scripts/build_db.py):

- **Two spellings of the national total.** The roll-up appears as both
  `US-TOTAL` and `US-Total` depending on the year. Collapsed to one code so it
  doesn't split in a `GROUP BY`.
- **A blank-state footer row.** Dropped.
- **Roll-up rows that would double-count.** The file includes a `Total` energy
  source and a `Total Electric Power Industry` producer type that are sums of
  the detail rows. Flagged with `is_total` so queries opt in or out
  deliberately instead of silently summing twice.
- **Legitimately negative generation.** Pumped storage consumes more than it
  produces, so its MWh is negative. Kept (it's real), but excluded from "share
  of generation" math, which would otherwise be distorted.

**Validation:** for 2024, the national `Total` roll-up (4,308,634,297 MWh)
equals the sum of the 51 individual jurisdictions to within 1 MWh of rounding.
The check runs at the end of `build_db.py`.

---

## Key findings

### 1. Natural gas now generates more than coal and nuclear combined
2024 US generation mix (share of gross generation):

| Source | TWh | Share |
|---|---:|---:|
| Natural Gas | 1,869.9 | 43.3% |
| Nuclear | 781.9 | 18.1% |
| Coal | 652.2 | 15.1% |
| Wind | 451.9 | 10.5% |
| Hydro | 242.9 | 5.6% |
| Solar | 219.8 | 5.1% |

### 2. The fuel switch is dramatic over 35 years
Coal fell from 1,594 TWh in 1990 to 652 TWh in 2024 (down ~59%), while natural
gas rose 5x and renewables nearly tripled:

| Year | Coal | Gas | Nuclear | Renewables |
|---:|---:|---:|---:|---:|
| 1990 | 1,594 | 373 | 577 | 357 |
| 2010 | 1,847 | 988 | 807 | 427 |
| 2024 | 652 | 1,870 | 782 | 976 |

### 3. The renewables curve bent after 2010
Renewable share actually *fell* through the 1990s (cheap gas and flat hydro),
bottoming near 9% around 2000, then climbed to 22.6% by 2024 - with the
steepest jump between 2015 and 2020 (+6.2 percentage points). Wind grew from
5.6 TWh in 2000 to 451.9 TWh in 2024 (~80x); solar from 0.5 to 219.8 TWh
(~450x).

### 4. Texas is in a league of its own
Top states by 2024 generation. Texas alone produces 13.1% of US electricity -
more than Florida and Pennsylvania (ranks 2 and 3) combined:

| Rank | State | TWh | % of US |
|---:|---|---:|---:|
| 1 | Texas | 566.5 | 13.1% |
| 2 | Florida | 266.1 | 6.2% |
| 3 | Pennsylvania | 241.5 | 5.6% |
| 4 | California | 214.2 | 5.0% |

### 5. Gas is the new default fuel
Natural gas is the leading source in **28 of 51 jurisdictions** in 2024. Coal
still leads in 9, nuclear in 5, wind in 4, and hydro in 4.

### 6. The coal retirements are concentrated
Largest absolute drops in coal generation, 2010 to 2024: Pennsylvania
(-97 TWh), Ohio (-88), and Texas (-85) led the fleet's decline.

See [`sql/02_analysis.sql`](sql/02_analysis.sql) for all seven queries.

---

## Reproduce it

```bash
pip install -r requirements.txt
python scripts/build_db.py       # downloads the EIA file if absent, builds energy.db + CSVs
python scripts/run_analysis.py   # runs every query in sql/02_analysis.sql and prints results
```

Or query the database directly:

```bash
sqlite3 energy.db < sql/02_analysis.sql
```

## Repository structure

```
.
├── README.md
├── requirements.txt
├── data/
│   ├── generation.csv          # cleaned fact table (shipped)
│   ├── dim_state.csv
│   ├── dim_energy_source.csv
│   └── dim_producer_type.csv
├── sql/
│   ├── 01_schema.sql           # star-schema DDL
│   └── 02_analysis.sql         # 7 analytical queries
└── scripts/
    ├── build_db.py             # ETL: xls -> clean -> CSV -> SQLite
    └── run_analysis.py         # runs and prints each query
```

## Caveats

- "Share of generation" excludes pumped storage (net load, not supply).
- Figures are net generation reported to EIA; they exclude distributed
  rooftop solar, which EIA tracks separately.
- 2024 is the latest finalized annual release at time of writing.

## Source

Data: US Energy Information Administration, "Net Generation by State by Type of
Producer by Energy Source." Public domain. Code in this repo: MIT
([LICENSE](LICENSE)).
