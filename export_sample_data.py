"""Export the sample dataset from sample_data/demo_database.db to CSV + JSON files.

Run from the project root:  uv run export_sample_data.py
Creates in sample_data/: medicines.csv, batches.csv, residents.csv, sample_data.json
"""
import csv
import json
import os
import sqlite3

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data")
DB = os.path.join(FOLDER, "demo_database.db")
TABLES = ["medicines", "batches", "residents"]

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
everything = {}
for table in TABLES:
    rows = [dict(r) for r in con.execute(f"SELECT * FROM {table} ORDER BY 1")]
    everything[table] = rows
    if rows:
        with open(os.path.join(FOLDER, f"{table}.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print(f"{table}.csv: {len(rows)} rows")
with open(os.path.join(FOLDER, "sample_data.json"), "w", encoding="utf-8") as f:
    json.dump(everything, f, indent=2)
print("sample_data.json written")
con.close()
