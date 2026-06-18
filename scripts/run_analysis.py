"""
Run every query in sql/02_analysis.sql against energy.db and print the
results. Queries are split on the "-- @query: <title>" tags.

Run:  python scripts/run_analysis.py
"""
from pathlib import Path
import sqlite3
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "energy.db"
ANALYSIS = ROOT / "sql" / "02_analysis.sql"

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)


def split_queries(text: str):
    blocks = []
    title, buf = None, []
    for line in text.splitlines():
        if line.strip().startswith("-- @query:"):
            if title:
                blocks.append((title, "\n".join(buf)))
            title = line.split("-- @query:", 1)[1].strip()
            buf = []
        elif title is not None:
            buf.append(line)
    if title:
        blocks.append((title, "\n".join(buf)))
    return blocks


def main():
    con = sqlite3.connect(DB)
    for i, (title, sql) in enumerate(split_queries(ANALYSIS.read_text()), 1):
        sql = sql.strip().rstrip(";")
        if not sql:
            continue
        print("\n" + "=" * 78)
        print(f"Q{i}. {title}")
        print("=" * 78)
        df = pd.read_sql_query(sql, con)
        print(df.to_string(index=False))
    con.close()


if __name__ == "__main__":
    main()
