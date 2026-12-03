import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "vuz.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS universities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vuz_name TEXT NOT NULL,
                specialty_code TEXT NOT NULL,
                budget_places INTEGER NOT NULL,
                passing_score_last_year INTEGER NOT NULL,
                UNIQUE(vuz_name, specialty_code)
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS applicants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vuz_id INTEGER NOT NULL,
                code TEXT NOT NULL,
                score INTEGER NOT NULL,
                priority INTEGER NOT NULL CHECK (priority BETWEEN 1 AND 5),
                has_agreement INTEGER NOT NULL DEFAULT 0 CHECK (has_agreement IN (0, 1)),
                FOREIGN KEY (vuz_id) REFERENCES universities(id) ON DELETE CASCADE
            );
        """)

        conn.commit()


def seed_universities() -> None:
    sample_vuz = [
        ("РТУ МИРЭА", "09.03.01", 150, 248),
        ("МАИ", "09.03.01", 120, 252),
        ("МТУСИ", "10.03.01", 90, 236),
    ]

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.executemany("""
            INSERT OR IGNORE INTO universities
                (vuz_name, specialty_code, budget_places, passing_score_last_year)
            VALUES (?, ?, ?, ?);
        """, sample_vuz)
        conn.commit()


if __name__ == "__main__":
    init_db()
    seed_universities()
    print(f"База данных готова: {DB_PATH}")