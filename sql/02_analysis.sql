-- =====================================================================
-- Analysis queries on the US electricity generation star schema.
-- Each block is tagged "-- @query: <title>" so scripts/run_analysis.py
-- can run them one by one and print results. All queries run on the
-- SQLite build; they use standard JOIN / CTE / window-function syntax.
--
-- Notes on the data:
--   * Filter producer_type = 'Total Electric Power Industry' to use the
--     industry roll-up and avoid double-counting the producer sub-types.
--   * Exclude the 'Total' energy_source (is_total = 1) from any mix, and
--     the US-TOTAL state from any state-level ranking.
--   * "Gross generation" below excludes Pumped Storage, which is net
--     negative (it consumes more than it produces).
--   * 1 TWh = 1,000,000 MWh.
-- =====================================================================


-- @query: National generation mix, 2024 (share by source, window SUM)
SELECT  s.energy_source,
        s.category,
        ROUND(g.generation_mwh / 1e6, 1)                          AS twh,
        ROUND(100.0 * g.generation_mwh / SUM(g.generation_mwh) OVER (), 1) AS pct_of_total
FROM    generation g
JOIN    dim_energy_source s ON s.energy_source = g.energy_source
WHERE   g.year = 2024
  AND   g.state_code = 'US-TOTAL'
  AND   g.producer_type = 'Total Electric Power Industry'
  AND   s.is_total = 0
  AND   g.generation_mwh > 0
ORDER BY g.generation_mwh DESC;


-- @query: The coal-to-gas-and-renewables shift (national, by milestone year)
SELECT  g.year,
        ROUND(SUM(CASE WHEN g.energy_source = 'Coal'        THEN g.generation_mwh END) / 1e6, 0) AS coal_twh,
        ROUND(SUM(CASE WHEN g.energy_source = 'Natural Gas' THEN g.generation_mwh END) / 1e6, 0) AS gas_twh,
        ROUND(SUM(CASE WHEN g.energy_source = 'Nuclear'     THEN g.generation_mwh END) / 1e6, 0) AS nuclear_twh,
        ROUND(SUM(CASE WHEN s.is_renewable = 1              THEN g.generation_mwh END) / 1e6, 0) AS renewable_twh
FROM    generation g
JOIN    dim_energy_source s ON s.energy_source = g.energy_source
WHERE   g.state_code = 'US-TOTAL'
  AND   g.producer_type = 'Total Electric Power Industry'
  AND   g.year IN (1990, 2000, 2010, 2015, 2020, 2024)
GROUP BY g.year
ORDER BY g.year;


-- @query: Renewable share of US generation, with year-over-year change (window LAG)
WITH yearly AS (
    SELECT  g.year,
            SUM(CASE WHEN s.is_renewable = 1 THEN g.generation_mwh ELSE 0 END)                   AS renewable,
            SUM(CASE WHEN s.is_total = 0 AND g.generation_mwh > 0 THEN g.generation_mwh ELSE 0 END) AS gross
    FROM    generation g
    JOIN    dim_energy_source s ON s.energy_source = g.energy_source
    WHERE   g.state_code = 'US-TOTAL'
      AND   g.producer_type = 'Total Electric Power Industry'
    GROUP BY g.year
)
SELECT  year,
        ROUND(100.0 * renewable / gross, 1)                                            AS renewable_pct,
        ROUND(100.0 * renewable / gross
              - LAG(100.0 * renewable / gross) OVER (ORDER BY year), 1)                 AS change_vs_prev_shown_pp
FROM    yearly
WHERE   year % 5 = 0 OR year = 2024
ORDER BY year;


-- @query: Top 10 states by total generation, 2024 (window RANK + share)
SELECT  RANK() OVER (ORDER BY g.generation_mwh DESC)                          AS rnk,
        st.state_name,
        st.census_region,
        ROUND(g.generation_mwh / 1e6, 1)                                      AS twh,
        ROUND(100.0 * g.generation_mwh / SUM(g.generation_mwh) OVER (), 1)    AS pct_of_us
FROM    generation g
JOIN    dim_state st ON st.state_code = g.state_code
WHERE   g.year = 2024
  AND   g.producer_type = 'Total Electric Power Industry'
  AND   g.energy_source = 'Total'
  AND   st.is_aggregate = 0
ORDER BY g.generation_mwh DESC
LIMIT 10;


-- @query: Which energy source leads each state in 2024 (ROW_NUMBER partition)
WITH ranked AS (
    SELECT  g.state_code,
            g.energy_source,
            ROW_NUMBER() OVER (PARTITION BY g.state_code ORDER BY g.generation_mwh DESC) AS rn
    FROM    generation g
    JOIN    dim_state st ON st.state_code = g.state_code
    JOIN    dim_energy_source s ON s.energy_source = g.energy_source
    WHERE   g.year = 2024
      AND   g.producer_type = 'Total Electric Power Industry'
      AND   s.is_total = 0 AND s.category <> 'Storage'
      AND   st.is_aggregate = 0
      AND   g.generation_mwh > 0
)
SELECT  energy_source AS leading_source,
        COUNT(*)      AS num_states
FROM    ranked
WHERE   rn = 1
GROUP BY energy_source
ORDER BY num_states DESC;


-- @query: States with the largest coal generation decline, 2010 vs 2024
WITH coal AS (
    SELECT  g.state_code,
            -- ELSE 0 so a state that stopped burning coal (no 2024 row)
            -- counts as a full decline instead of sorting NULL to the top.
            SUM(CASE WHEN g.year = 2010 THEN g.generation_mwh ELSE 0 END) AS coal_2010,
            SUM(CASE WHEN g.year = 2024 THEN g.generation_mwh ELSE 0 END) AS coal_2024
    FROM    generation g
    WHERE   g.energy_source = 'Coal'
      AND   g.producer_type = 'Total Electric Power Industry'
      AND   g.state_code <> 'US-TOTAL'
    GROUP BY g.state_code
)
SELECT  st.state_name,
        ROUND(coal_2010 / 1e6, 1)                 AS coal_2010_twh,
        ROUND(coal_2024 / 1e6, 1)                 AS coal_2024_twh,
        ROUND((coal_2024 - coal_2010) / 1e6, 1)   AS change_twh
FROM    coal
JOIN    dim_state st ON st.state_code = coal.state_code
WHERE   coal_2010 > 0
ORDER BY (coal_2024 - coal_2010) ASC
LIMIT 10;


-- @query: Wind and solar national growth, 2000 vs 2024
WITH ws AS (
    SELECT  g.energy_source, g.year, g.generation_mwh
    FROM    generation g
    WHERE   g.state_code = 'US-TOTAL'
      AND   g.producer_type = 'Total Electric Power Industry'
      AND   g.energy_source IN ('Wind', 'Solar Thermal and Photovoltaic')
)
SELECT  energy_source,
        ROUND(MAX(CASE WHEN year = 2000 THEN generation_mwh END) / 1e6, 2) AS twh_2000,
        ROUND(MAX(CASE WHEN year = 2024 THEN generation_mwh END) / 1e6, 1) AS twh_2024
FROM    ws
GROUP BY energy_source;
