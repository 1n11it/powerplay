"""
Raw Cricsheet JSON Extractor and DuckDB Loader 

Discovers new match JSON files in data/raw, validates JSON syntax, and
inserts raw match payloads into raw_matches alongside tracking load_log.
"""
import json
from pathlib import Path
import duckdb

# PATHS & CONNECTION
DB_PATH = "data/powerplay.duckdb"
RAW_DIR = Path("data/raw")

def get_connection():
    """Open and return a connection to the Powerplay DuckDB database."""
    return duckdb.connect(DB_PATH)

# RAW DDL & FILE DISCOVERY
def create_tables(con):
    """Create raw_matches and load_log tables if they do not already exist."""
    con.execute("""
        CREATE TABLE IF NOT EXISTS raw_matches (
            match_id    VARCHAR PRIMARY KEY,
            source_file VARCHAR NOT NULL,
            loaded_at   TIMESTAMP NOT NULL DEFAULT current_timestamp,
            raw_json    VARCHAR NOT NULL
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS load_log (
            match_id     VARCHAR PRIMARY KEY,
            processed_at TIMESTAMP NOT NULL DEFAULT current_timestamp,
            rows_loaded  INTEGER,
            status       VARCHAR
        )
    """)

def find_new_files(con):
    """Return sorted JSON paths in RAW_DIR that have not yet been loaded."""
    rows = con.execute("SELECT source_file FROM raw_matches").fetchall()
    already_loaded = {r[0] for r in rows}
    return [p for p in sorted(RAW_DIR.glob("*.json")) if p.name not in already_loaded]

# RAW INGESTION RUNNER
def load_raw(con, files):
    """Validate and insert each new match JSON file into raw_matches."""
    for path in files:
        text = path.read_text(encoding="utf-8")
        json.loads(text)  # Validate JSON structure before inserting
        con.execute(
            "INSERT INTO raw_matches (match_id, source_file, raw_json) VALUES (?, ?, ?)",
            [path.stem, path.name, text],
        )

def run():
    """Discover new match files and load them into raw_matches."""
    con = get_connection()
    create_tables(con)

    new_files = find_new_files(con)
    print(f"New files found: {len(new_files)}")
    load_raw(con, new_files)

    total = con.execute("SELECT COUNT(*) FROM raw_matches").fetchone()[0]
    print(f"Total matches in raw_matches: {total}")
    con.close()

if __name__ == "__main__":
    run()