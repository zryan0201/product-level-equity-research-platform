"""Apply analyst subsector reclassifications to the serving DB.

data/subsector_reclassifications.csv (ticker,new_code,reason) fixes companies
whose ICB mapping put them in the wrong subsector (e.g. satellite-communication
companies filed under Computer Hardware / crypto mining machines).

Idempotent; matched on ticker; new_code must exist in subsectors. Run after
the companies table is built (wired into etl.build_database).
"""

import csv
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
FIXES_CSV = BASE / "data" / "subsector_reclassifications.csv"


def apply(db_path: Path = BASE / "product_intel.db") -> dict:
    if not FIXES_CSV.exists():
        return {"status": "ok", "applied": 0, "note": "no fixes file"}
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    valid = {c for (c,) in cur.execute("SELECT code FROM subsectors")}
    applied, skipped = 0, []
    with open(FIXES_CSV, newline="") as f:
        for r in csv.DictReader(f):
            code = r["new_code"].strip()
            if code not in valid:
                skipped.append((r["ticker"], "unknown code " + code))
                continue
            n = cur.execute(
                """UPDATE companies SET primary_subsector_code = ?
                   WHERE ticker = ? AND primary_subsector_code != ?""",
                (code, r["ticker"].strip().upper(), code)).rowcount
            applied += n
    con.commit()
    con.close()
    return {"status": "ok", "applied": applied, "skipped": skipped}


if __name__ == "__main__":
    print(apply())
