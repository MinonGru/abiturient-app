from pathlib import Path
import random
import sqlite3

DB_PATH = Path(__file__).resolve().parent / "vuz.db"

DEFAULT_SPECIALTIES = [
    ("РТУ МИРЭА", "09.03.01", "Информатика и вычислительная техника", 150, 255),
    ("РТУ МИРЭА", "10.03.01", "Информационная безопасность", 120, 258),
    ("МАИ", "09.03.01", "Информатика и вычислительная техника", 110, 252),
    ("МАИ", "09.03.04", "Программная инженерия", 90, 265),
    ("МТУСИ", "10.03.01", "Информационная безопасность", 100, 248),
    ("МТУСИ", "09.03.02", "Информационные системы и технологии", 130, 245),
]


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _ensure_columns(cursor: sqlite3.Cursor) -> None:
    cursor.execute("PRAGMA table_info(universities);")
    uni_cols = {row[1] for row in cursor.fetchall()}
    if "specialty_name" not in uni_cols:
        cursor.execute("ALTER TABLE universities ADD COLUMN specialty_name TEXT;")
    if "budget_places" not in uni_cols:
        cursor.execute("ALTER TABLE universities ADD COLUMN budget_places INTEGER NOT NULL DEFAULT 50;")
    if "passing_score_last_year" not in uni_cols:
        cursor.execute("ALTER TABLE universities ADD COLUMN passing_score_last_year INTEGER;")


def _generate_applicants(vuz_id: int, seed: int, count: int = 100) -> list[tuple[int, str, int, int, int]]:
    rng = random.Random(seed)
    rows: list[tuple[int, str, int, int, int]] = []
    for i in range(1, count + 1):
        code = f"{rng.randint(100, 999)}-{rng.randint(100, 999)}-{rng.randint(100, 999)} {i:03d}"
        score = int(max(175, min(308, rng.gauss(254, 21))))
        priority = rng.choices([1, 2, 3, 4], weights=[45, 25, 20, 10])[0]
        agreement_prob = 0.58 if priority == 1 else (0.28 if priority == 2 else 0.12)
        has_agreement = 1 if rng.random() < agreement_prob else 0
        rows.append((vuz_id, code, score, priority, has_agreement))
    return rows


def init_db(db_path: Path = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS universities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vuz_name TEXT NOT NULL,
                specialty_code TEXT NOT NULL,
                specialty_name TEXT,
                budget_places INTEGER NOT NULL DEFAULT 50,
                passing_score_last_year INTEGER,
                UNIQUE(vuz_name, specialty_code)
            );
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS applicants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vuz_id INTEGER NOT NULL,
                code TEXT NOT NULL,
                score INTEGER NOT NULL,
                priority INTEGER NOT NULL DEFAULT 1,
                has_agreement INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (vuz_id) REFERENCES universities(id) ON DELETE CASCADE
            );
            """
        )
        _ensure_columns(cursor)

        for idx, (vuz_name, spec_code, spec_name, budget_places, prev_score) in enumerate(
            DEFAULT_SPECIALTIES, start=1
        ):
            cursor.execute(
                """
                SELECT id FROM universities
                WHERE vuz_name = ? AND specialty_code = ?;
                """,
                (vuz_name, spec_code),
            )
            existing = cursor.fetchone()
            if existing:
                cursor.execute(
                    """
                    UPDATE universities
                    SET specialty_name = COALESCE(NULLIF(specialty_name, ''), ?),
                        budget_places = COALESCE(budget_places, ?),
                        passing_score_last_year = COALESCE(passing_score_last_year, ?)
                    WHERE id = ?;
                    """,
                    (spec_name, budget_places, prev_score, existing[0]),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO universities (
                        vuz_name, specialty_code, specialty_name, budget_places, passing_score_last_year
                    )
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    (vuz_name, spec_code, spec_name, budget_places, prev_score),
                )

        cursor.execute("SELECT COUNT(*) FROM applicants;")
        total_applicants = cursor.fetchone()[0]
        if total_applicants == 0:
            cursor.execute("SELECT id FROM universities ORDER BY id;")
            vuz_ids = [row[0] for row in cursor.fetchall()]
            for idx, vuz_id in enumerate(vuz_ids, start=1):
                generated = _generate_applicants(vuz_id=vuz_id, seed=1000 + idx, count=100)
                cursor.executemany(
                    """
                    INSERT INTO applicants (vuz_id, code, score, priority, has_agreement)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    generated,
                )

        conn.commit()
    def seed_universities():
    init_db()
