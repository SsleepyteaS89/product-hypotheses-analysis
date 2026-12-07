#!/usr/bin/env python3
"""Run a numbered SQL file on analysis.duckdb, print results, write results/<stem>.csv"""
import sys, duckdb
from pathlib import Path

sqlfile = Path(sys.argv[1])
outname = sys.argv[2] if len(sys.argv) > 2 else sqlfile.stem
results_dir = Path("./results"); results_dir.mkdir(exist_ok=True)

con = duckdb.connect("./analysis.duckdb", read_only=True)
sql = sqlfile.read_text(encoding="utf-8")
res = con.execute(sql)
cols = [d[0] for d in res.description]
rows = res.fetchall()

out = results_dir / f"{outname}.csv"
import csv
with out.open("w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(cols); w.writerows(rows)

print(f"--- {sqlfile.name} -> {out} ({len(rows)} rows) ---")
print("\t".join(cols))
for r in rows[:50]:
    print("\t".join("" if v is None else str(v) for v in r))
if len(rows) > 50:
    print(f"... ({len(rows)-50} more rows in CSV)")
