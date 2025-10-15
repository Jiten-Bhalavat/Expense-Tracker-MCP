from fastmcp import FastMCP
import os
import sqlite3
import sys
from pathlib import Path

# Determine database path with cloud-friendly fallback
def get_db_path():
    """
    Get database path, prioritizing:
    1. DATABASE_PATH environment variable
    2. /tmp directory (for cloud/serverless environments)
    3. Current directory (for local development)
    """
    # Check if environment variable is set
    if env_path := os.getenv("DATABASE_PATH"):
        return env_path
    
    # Try to use /tmp for cloud environments (Linux/Unix)
    tmp_dir = Path("/tmp") if os.name != "nt" else Path(os.getenv("TEMP", "."))
    
    # Try current directory first for local development
    local_db = Path(__file__).parent / "expenses.db"
    
    # Check if current directory is writable
    try:
        test_file = local_db.parent / ".write_test"
        test_file.touch()
        test_file.unlink()
        return str(local_db)
    except (OSError, PermissionError):
        # Fall back to tmp directory
        print(f"⚠️  Current directory is read-only, using {tmp_dir} for database", file=sys.stderr)
        return str(tmp_dir / "expenses.db")

DB_PATH = get_db_path()
CATEGORIES_PATH = os.path.join(os.path.dirname(__file__), "categories.json")

print(f"📊 Database path: {DB_PATH}", file=sys.stderr)

mcp = FastMCP("ExpenseTracker")

def init_db():
    """Initialize the database with proper error handling"""
    try:
        with sqlite3.connect(DB_PATH) as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS expenses(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    subcategory TEXT DEFAULT '',
                    note TEXT DEFAULT ''
                )
            """)
            c.commit()
        print(f"✅ Database initialized successfully at {DB_PATH}", file=sys.stderr)
    except Exception as e:
        print(f"❌ Failed to initialize database: {e}", file=sys.stderr)
        raise

init_db()

@mcp.tool()
def add_expense(date, amount, category, subcategory="", note=""):
    '''Add a new expense entry to the database.'''
    try:
        with sqlite3.connect(DB_PATH) as c:
            cur = c.execute(
                "INSERT INTO expenses(date, amount, category, subcategory, note) VALUES (?,?,?,?,?)",
                (date, amount, category, subcategory, note)
            )
            c.commit()
            return {"status": "ok", "id": cur.lastrowid}
    except sqlite3.OperationalError as e:
        if "readonly" in str(e).lower() or "read-only" in str(e).lower():
            return {
                "status": "error",
                "message": f"Database is in read-only mode. Please check database permissions at: {DB_PATH}. "
                          f"Set DATABASE_PATH environment variable to a writable location or use a cloud database service."
            }
        return {"status": "error", "message": f"Database error: {str(e)}"}
    except Exception as e:
        return {"status": "error", "message": f"Failed to add expense: {str(e)}"}
    
@mcp.tool()
def list_expenses(start_date, end_date):
    '''List expense entries within an inclusive date range.'''
    try:
        with sqlite3.connect(DB_PATH) as c:
            cur = c.execute(
                """
                SELECT id, date, amount, category, subcategory, note
                FROM expenses
                WHERE date BETWEEN ? AND ?
                ORDER BY id ASC
                """,
                (start_date, end_date)
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]
    except Exception as e:
        return {"status": "error", "message": f"Failed to list expenses: {str(e)}"}

@mcp.tool()
def summarize(start_date, end_date, category=None):
    '''Summarize expenses by category within an inclusive date range.'''
    try:
        with sqlite3.connect(DB_PATH) as c:
            query = (
                """
                SELECT category, SUM(amount) AS total_amount
                FROM expenses
                WHERE date BETWEEN ? AND ?
                """
            )
            params = [start_date, end_date]

            if category:
                query += " AND category = ?"
                params.append(category)

            query += " GROUP BY category ORDER BY category ASC"

            cur = c.execute(query, params)
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]
    except Exception as e:
        return {"status": "error", "message": f"Failed to summarize expenses: {str(e)}"}

@mcp.resource("expense://categories", mime_type="application/json")
def categories():
    # Read fresh each time so you can edit the file without restarting
    with open(CATEGORIES_PATH, "r", encoding="utf-8") as f:
        return f.read()

if __name__ == "__main__":
    # mcp.run()
    mcp.run(transport="http", host="0.0.0.0", port=8000)


