import csv
import random
from pathlib import Path
import requests
from bs4 import BeautifulSoup

from database import get_connection, init_db, seed_universities

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CSV = BASE_DIR / "sample_applicants.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def get_universities() -> list[tuple[str, str, str]]:
    init_db()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM universities;")
        count = cursor.fetchone()[0]
        if count == 0:
            seed_universities()

        cursor.execute("PRAGMA table_info(universities);")
        columns = {row[1] for row in cursor.fetchall()}

        if "specialty_name" in columns:
            cursor.execute(
                """
                SELECT DISTINCT vuz_name, specialty_code, COALESCE(specialty_name, '')
                FROM universities
                ORDER BY vuz_name, specialty_code;
                """
            )
            return cursor.fetchall()

        cursor.execute(
            """
            SELECT DISTINCT vuz_name, specialty_code
            FROM universities
            ORDER BY vuz_name, specialty_code;
            """
        )
        return [(vuz, code, "") for vuz, code in cursor.fetchall()]


def get_vuz_id(vuz_name: str, specialty_code: str) -> int | None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id FROM universities
            WHERE vuz_name = ? AND specialty_code = ?;
            """,
            (vuz_name, specialty_code),
        )
        row = cursor.fetchone()
        return row[0] if row else None


def save_applicants_to_db(vuz_id: int, records: list[tuple[str, int, int, int]]) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM applicants WHERE vuz_id = ?;", (vuz_id,))

        rows_to_insert = [
            (vuz_id, code, score, priority, has_agreement)
            for code, score, priority, has_agreement in records
        ]
        cursor.executemany(
            """
            INSERT INTO applicants (vuz_id, code, score, priority, has_agreement)
            VALUES (?, ?, ?, ?, ?);
            """,
            rows_to_insert,
        )
        conn.commit()
    return len(rows_to_insert)


def parse_from_csv(csv_path: Path = DEFAULT_CSV) -> list[tuple[str, int, int, int]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"Не найден CSV-файл: {csv_path}")

    with open(csv_path, mode="r", encoding="utf-8-sig", newline="") as file:
        sample = file.read(1024)
        file.seek(0)
        delimiter = ";" if sample.count(";") > sample.count(",") else ","

        reader = csv.DictReader(file, delimiter=delimiter)
        if not reader.fieldnames:
            raise ValueError("CSV-файл пустой или не содержит заголовков.")

        field_map = {name.strip().lower(): name for name in reader.fieldnames if name}
        for required in ("code", "score", "priority", "has_agreement"):
            if required not in field_map:
                raise KeyError(
                    f"В CSV отсутствует столбец '{required}'. Найдены столбцы: {reader.fieldnames}"
                )

        records: list[tuple[str, int, int, int]] = []
        for row in reader:
            raw_code = (row[field_map["code"]] or "").strip()
            raw_score = (row[field_map["score"]] or "").strip()
            raw_priority = (row[field_map["priority"]] or "").strip()
            raw_agreement = (row[field_map["has_agreement"]] or "").strip()
            if not raw_code and not raw_score:
                continue
            records.append(
                (
                    raw_code,
                    int(raw_score),
                    int(raw_priority),
                    int(raw_agreement),
                )
            )
    return records


def _parse_cells_to_record(cells: list[str]) -> tuple[str, int, int, int] | None:
    cleaned = [c.strip() for c in cells if c.strip()]
    if len(cleaned) < 2:
        return None

    code = cleaned[0]
    digits_candidates: list[int] = []
    for cell in cleaned[1:]:
        digits_only = "".join(ch for ch in cell if ch.isdigit())
        if digits_only:
            digits_candidates.append(int(digits_only))

    if not digits_candidates:
        return None

    score = next((n for n in digits_candidates if n >= 100), digits_candidates[0])
    priority = next((n for n in digits_candidates if 1 <= n <= 10 and n != score), 1)

    joined_lower = " ".join(cleaned).lower()
    has_agreement = (
        1
        if any(
            token in joined_lower
            for token in ("согласие", "оригинал", "да", "yes", "true", "подлинник")
        )
        or (len(cleaned) >= 4 and cleaned[-1].strip() in ("1", "+"))
        else 0
    )
    return (code, score, priority, has_agreement)


def parse_html_table(html: str) -> list[tuple[str, int, int, int]]:
    soup = BeautifulSoup(html, "html.parser")
    records: list[tuple[str, int, int, int]] = []

    for table in soup.find_all("table"):
        for tr in table.find_all("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
            rec = _parse_cells_to_record(cells)
            if rec:
                records.append(rec)

    if not records:
        for row_el in soup.find_all(["tr", "div"], attrs={"data-row": True}):
            cells = [el.get_text(" ", strip=True) for el in row_el.find_all(["td", "div", "span"])]
            rec = _parse_cells_to_record(cells)
            if rec:
                records.append(rec)

    if not records:
        raise ValueError(
            "На странице не удалось распознать строки конкурсного списка. "
            "Пришлите фрагмент HTML-таблицы (3–5 строк <tr> или <div>) для точной настройки селекторов."
        )
    return records


def generate_historical_records(count: int = 80, seed: int = 2025) -> list[tuple[str, int, int, int]]:
    rng = random.Random(seed)
    records: list[tuple[str, int, int, int]] = []
    for i in range(1, count + 1):
        code = f"{rng.randint(100, 999)}-{rng.randint(100, 999)}-{rng.randint(100, 999)} {i:02d}"
        score = int(max(180, min(305, rng.gauss(254, 24))))
        priority = rng.choices([1, 2, 3, 4], weights=[45, 25, 20, 10])[0]
        agreement_prob = 0.55 if priority == 1 else (0.25 if priority == 2 else 0.1)
        has_agreement = 1 if rng.random() < agreement_prob else 0
        records.append((code, score, priority, has_agreement))
    return records


def fetch_and_store(
    vuz_name: str = "РТУ МИРЭА",
    specialty_code: str = "09.03.01",
    url: str | None = None,
    csv_path: Path = DEFAULT_CSV,
    use_historical_demo: bool = False,
    allow_csv_fallback: bool = False,
) -> tuple[int, str]:
    vuz_id = get_vuz_id(vuz_name, specialty_code)
    if vuz_id is None:
        raise ValueError(f"Вуз/направление не найдены в справочнике: {vuz_name} ({specialty_code})")

    if url:
        try:
            response = requests.get(url, headers=HEADERS, timeout=10)
            response.raise_for_status()
            records = parse_html_table(response.text)
            count = save_applicants_to_db(vuz_id, records)
            return count, "онлайн (HTML)"
        except requests.Timeout as exc:
            if not allow_csv_fallback:
                raise RuntimeError("Сайт не ответил вовремя (превышено время ожидания 10 сек).") from exc
        except requests.RequestException as exc:
            if not allow_csv_fallback:
                raise RuntimeError(f"Не удалось открыть страницу по ссылке: {exc}") from exc
        except ValueError as exc:
            if not allow_csv_fallback:
                raise RuntimeError(str(exc)) from exc

    if use_historical_demo:
        records = generate_historical_records(count=80, seed=2025)
        count = save_applicants_to_db(vuz_id, records)
        return count, "демо прошлых лет (80 записей)"

    records = parse_from_csv(csv_path)
    count = save_applicants_to_db(vuz_id, records)
    return count, "офлайн (CSV)"


if __name__ == "__main__":
    init_db()
    seed_universities()
    saved_count, mode = fetch_and_store("РТУ МИРЭА", "09.03.01", url=None)
    print(f"Загружено записей: {saved_count} | Режим: {mode}")