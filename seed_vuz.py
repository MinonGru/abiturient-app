import random
from database import get_connection, init_db

SPECIALTIES_SEED = [
    ("РТУ МИРЭА", "09.03.01", "Информатика и вычислительная техника", 150, 255),
    ("РТУ МИРЭА", "10.03.01", "Информационная безопасность", 120, 258),
    ("МАИ", "09.03.01", "Информатика и вычислительная техника", 110, 252),
    ("МАИ", "09.03.04", "Программная инженерия", 90, 265),
    ("МТУСИ", "10.03.01", "Информационная безопасность", 100, 248),
    ("МТУСИ", "09.03.02", "Информационные системы и технологии", 130, 245),
    ("МГУ им. М.В. Ломоносова", "01.03.02", "Прикладная математика и информатика", 150, 292),
    ("НИУ ВШЭ", "38.03.01", "Экономика", 180, 288),
    ("МГТУ им. Н.Э. Баумана", "09.03.01", "Информатика и вычислительная техника", 180, 275),
    ("МФТИ", "03.03.01", "Прикладные математика и физика", 140, 295),
    ("НИЯУ МИФИ", "10.03.01", "Информационная безопасность", 95, 282),
    ("РАНХиГС", "38.03.02", "Менеджмент", 160, 274),
    ("Финансовый университет", "38.03.01", "Экономика", 200, 272),
    ("РУДН", "40.03.01", "Юриспруденция", 110, 268),
    ("РЭУ им. Г.В. Плеханова", "38.03.05", "Бизнес-информатика", 130, 266),
    ("РТУ МИРЭА", "09.03.04", "Программная инженерия", 200, 258),
]

]


def _ensure_specialty_columns(cursor) -> set[str]:
    cursor.execute("PRAGMA table_info(universities);")
    cols = {row[1] for row in cursor.fetchall()}
    if "specialty_name" not in cols:
        cursor.execute("ALTER TABLE universities ADD COLUMN specialty_name TEXT;")
        cols.add("specialty_name")
    if "budget_places" not in cols:
        cursor.execute("ALTER TABLE universities ADD COLUMN budget_places INTEGER NOT NULL DEFAULT 50;")
        cols.add("budget_places")
    if "passing_score_last_year" not in cols:
        cursor.execute("ALTER TABLE universities ADD COLUMN passing_score_last_year INTEGER;")
        cols.add("passing_score_last_year")
    return cols


def _generate_applicants(count: int, seed: int) -> list[tuple[str, int, int, int]]:
    rng = random.Random(seed)
    rows: list[tuple[str, int, int, int]] = []
    for i in range(1, count + 1):
        code = f"{rng.randint(100, 999)}-{rng.randint(100, 999)}-{rng.randint(100, 999)} {i:03d}"
        score = int(max(175, min(308, rng.gauss(254, 22))))
        priority = rng.choices([1, 2, 3, 4], weights=[45, 25, 20, 10])[0]
        agreement_prob = 0.58 if priority == 1 else (0.28 if priority == 2 else 0.12)
        has_agreement = 1 if rng.random() < agreement_prob else 0
        rows.append((code, score, priority, has_agreement))
    return rows


def seed_vuz(applicants_per_specialty: int = 175, force_reseed_applicants: bool = False) -> None:
    init_db()
    with get_connection() as conn:
        cursor = conn.cursor()
        _ensure_specialty_columns(cursor)

        for idx, (vuz_name, spec_code, spec_name, budget_places, prev_score) in enumerate(
            SPECIALTIES_SEED, start=1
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
                vuz_id = existing[0]
                cursor.execute(
                    """
                    UPDATE universities
                    SET specialty_name = COALESCE(NULLIF(specialty_name, ''), ?),
                        budget_places = ?,
                        passing_score_last_year = ?
                    WHERE id = ?;
                    """,
                    (spec_name, budget_places, prev_score, vuz_id),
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
                vuz_id = cursor.lastrowid

            cursor.execute("SELECT COUNT(*) FROM applicants WHERE vuz_id = ?;", (vuz_id,))
            app_count = cursor.fetchone()[0]
            if app_count == 0 or force_reseed_applicants:
                if force_reseed_applicants:
                    cursor.execute("DELETE FROM applicants WHERE vuz_id = ?;", (vuz_id,))
                generated = _generate_applicants(count=applicants_per_specialty, seed=202500 + idx)
                cursor.executemany(
                    """
                    INSERT INTO applicants (vuz_id, code, score, priority, has_agreement)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    [(vuz_id, c, s, p, a) for c, s, p, a in generated],
                )

        conn.commit()


if __name__ == "__main__":
    seed_vuz(applicants_per_specialty=175, force_reseed_applicants=True)
    print("База обновлена: по 175 абитуриентов на каждое из 6 направлений.")
