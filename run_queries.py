"""
Analytics Query Runner.

Connects to the DuckDB database in read-only mode and prints formatted
results for every SQL query in sql/analytics/.
"""
from pathlib import Path
import duckdb

# Open read-only so query execution cannot modify database state
con = duckdb.connect("data/powerplay.duckdb", read_only=True)

# Run analytics queries in filename order
for path in sorted(Path("sql/analytics").glob("*.sql")):
    print("\n" + "=" * 70)
    print(path.name)
    print("=" * 70)
    # convert_dtypes() preserves clean nullable types before tabular display
    print(con.execute(path.read_text(encoding="utf-8")).df().convert_dtypes().to_string(index=False))