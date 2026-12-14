"""
Main ETL Pipeline Runner.

Orchestrates extraction, staging transformation, schema/reference setup,
data quality checks, mart loading, and incremental load tracking in DuckDB.
"""
import sys
import pandas as pd
# Allow importing modules from src/ when running from project root
sys.path.insert(0, "src")

import extract
import quality
import transform
from extract import create_tables, get_connection
from load import create_mart_tables, load_marts, load_reference
from transform import create_staging_tables


def main():
    """Run the incremental ETL pipeline end to end."""
    print("1) EXTRACT: ingesting new files into raw")
    extract.run()

    print("\n2) TRANSFORM: staging raw data")
    transform.run()

    con = get_connection()
    # Ensure raw, staging, mart tables, and reference data exist before querying
    create_tables(con)
    create_staging_tables(con)
    create_mart_tables(con)
    load_reference(con)

    # Fetch staged matches not yet recorded in load_log
    pending = [r[0] for r in con.execute("""
        SELECT match_id FROM stg_matches
        WHERE match_id NOT IN (SELECT match_id FROM load_log)
        ORDER BY match_id""").fetchall()]
    if not pending:
        print("\nNothing new to load; pipeline is up to date.")
        con.close()
        return

    print(f"\n3) QUALITY CHECKS: {len(pending)} matches")
    failures = quality.run_checks(con, pending)
    if failures:
        print("\nPIPELINE STOPPED: quality checks failed; skipped mart load.")
        con.close()
        sys.exit(1)

    print("\n4) LOAD: writing to marts")
    load_marts(con, pending)

    # Record completed matches only after all prior steps succeed
    con.register("done_df", pd.DataFrame({"match_id": pending}))
    con.execute("""
        INSERT INTO load_log (match_id, rows_loaded, status)
        SELECT f.match_id, COUNT(*), 'success'
        FROM fact_deliveries f JOIN done_df d ON d.match_id = f.match_id
        GROUP BY f.match_id""")
    print(f"Recorded {len(pending)} matches in load_log.")
    con.close()


if __name__ == "__main__":
    main()