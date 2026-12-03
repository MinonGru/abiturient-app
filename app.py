from pathlib import Path
import tempfile
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from analyzer import filter_applicants_df, find_applicant, get_summary, load_applicants_df
from database import get_connection, init_db
from parser import fetch_and_store, get_universities
from seed_vuz import seed_vuz

st.set_page_config(page_title="Абитуриент — Конкурсные списки", layout="wide")
st.title("Анализ конкурсных списков")

seed_vuz(applicants_per_specialty=175, force_reseed_applicants=False)


def get_specialty_meta(vuz_name: str, specialty_code: str) -> dict:
    init_db()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(universities);")
        cols = {row[1] for row in cursor.fetchall()}

        select_cols = ["id"]
        if "specialty_name" in cols:
            select_cols.append("specialty_name")
        if "budget_places" in cols:
            select_cols.append("budget_places")
        if "passing_score_last_year" in cols:
            select_cols.append("passing_score_last_year")

        cursor.execute(
            f"""
            SELECT {", ".join(select_cols)}
            FROM universities
            WHERE vuz_name = ? AND specialty_code = ?;
            """,
            (vuz_name, specialty_code),
        )
        row = cursor.fetchone()

    meta = {
        "specialty_name": "",
        "budget_places": 25,
        "passing_score_last_year": None,
    }
    if not row:
        return meta

    idx = 1
    if "specialty_name" in cols:
        if row[idx]:
            meta["specialty_name"] = str(row[idx])
        idx += 1
    if "budget_places" in cols:
        if row[idx] is not None:
            meta["budget_places"] = int(row[idx])
        idx += 1
    if "passing_score_last_year" in cols:
        if row[idx] is not None:
            meta["passing_score_last_year"] = int(row[idx])
    return meta


def add_or_update_specialty(
    vuz_name: str,
    specialty_code: str,
    specialty_name: str,
    budget_places: int,
    passing_score_last_year: int,
) -> None:
    init_db()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(universities);")
        cols = {row[1] for row in cursor.fetchall()}

        if {"specialty_name", "budget_places", "passing_score_last_year"}.issubset(cols):
            cursor.execute(
                """
                INSERT INTO universities (
                    vuz_name, specialty_code, specialty_name, budget_places, passing_score_last_year
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(vuz_name, specialty_code) DO UPDATE SET
                    specialty_name = COALESCE(NULLIF(excluded.specialty_name, ''), universities.specialty_name),
                    budget_places = excluded.budget_places,
                    passing_score_last_year = excluded.passing_score_last_year;
                """,
                (
                    vuz_name.strip(),
                    specialty_code.strip(),
                    specialty_name.strip(),
                    int(budget_places),
                    int(passing_score_last_year),
                ),
            )
        else:
            cursor.execute(
                """
                INSERT OR IGNORE INTO universities (vuz_name, specialty_code)
                VALUES (?, ?);
                """,
                (vuz_name.strip(), specialty_code.strip()),
            )
        conn.commit()


universities = get_universities()
vuz_options = sorted({row[0] for row in universities if row[0]})

col_vuz, col_spec = st.columns(2)
with col_vuz:
    selected_vuz = st.selectbox("Вуз", vuz_options)

spec_rows = sorted(
    {(row[1], row[2]) for row in universities if row[0] == selected_vuz and row[1]},
    key=lambda item: item[0],
)
spec_labels = [f"{code} — {name}" if name else code for code, name in spec_rows]
with col_spec:
    selected_spec_label = st.selectbox("Направление", spec_labels)
selected_specialty_code = selected_spec_label.split(" — ", 1)[0]

meta = get_specialty_meta(selected_vuz, selected_specialty_code)

with st.sidebar:
    st.header("Загрузка данных")
    url_input = st.text_input("Ссылка на страницу списка", placeholder="https://...")
    uploaded_csv = st.file_uploader("Файл CSV со списком", type=["csv"])

    if st.button("Загрузить в базу", width="stretch"):
        temp_csv_path = None
        try:
            if uploaded_csv is not None:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp:
                    tmp.write(uploaded_csv.getvalue())
                    temp_csv_path = Path(tmp.name)
                count, mode = fetch_and_store(
                    selected_vuz,
                    selected_specialty_code,
                    url=url_input.strip() or None,
                    csv_path=temp_csv_path,
                    allow_csv_fallback=False,
                )
            elif url_input.strip():
                count, mode = fetch_and_store(
                    selected_vuz,
                    selected_specialty_code,
                    url=url_input.strip(),
                    allow_csv_fallback=False,
                )
            else:
                count, mode = fetch_and_store(
                    selected_vuz,
                    selected_specialty_code,
                    url=None,
                )
            st.success(f"Сохранено записей: {count} ({mode})")
            st.rerun()
        except Exception as exc:
            st.warning(f"Не удалось загрузить данные: {exc}")
        finally:
            if temp_csv_path and temp_csv_path.exists():
                temp_csv_path.unlink(missing_ok=True)

    if st.button("Загрузить данные прошлых лет (80 чел.)", width="stretch"):
        count, mode = fetch_and_store(
            selected_vuz,
            selected_specialty_code,
            use_historical_demo=True,
        )
        st.success(f"Сохранено записей: {count} ({mode})")
        st.rerun()

    st.divider()
    st.header("Фильтры и параметры")
    budget_seats = st.number_input(
        "Бюджетных мест",
        min_value=1,
        max_value=1000,
        value=max(1, meta["budget_places"]),
    )
    user_score = st.number_input(
        "Ваши баллы ЕГЭ",
        min_value=0,
        max_value=410,
        value=260,
    )
    only_agreed = st.checkbox("Только подавшие согласие", value=False)
    min_score = st.number_input("Минимальный балл", min_value=0, max_value=410, value=0)
    search_code = st.text_input("Поиск по коду абитуриента", placeholder="Например: 444-555-666 77")

    st.divider()
    with st.expander("Добавить вуз или направление"):
        new_vuz = st.text_input("Название вуза", value=selected_vuz)
        new_spec = st.text_input("Код направления", placeholder="Например: 09.03.02")
        new_spec_name = st.text_input("Название направления", placeholder="Например: Информационные системы")
        new_places = st.number_input("Мест в конкурсе", min_value=1, max_value=1000, value=50)
        new_prev_score = st.number_input("Проходной балл прошлого года", min_value=0, max_value=410, value=245)
        if st.button("Сохранить направление", width="stretch"):
            if new_vuz.strip() and new_spec.strip():
                add_or_update_specialty(
                    new_vuz,
                    new_spec,
                    new_spec_name,
                    int(new_places),
                    int(new_prev_score),
                )
                st.success("Направление сохранено")
                st.rerun()
            else:
                st.warning("Укажите название вуза и код направления.")

df = load_applicants_df(selected_vuz, selected_specialty_code, budget_seats=int(budget_seats))
summary = get_summary(df, budget_seats=int(budget_seats))

m1, m2, m3, m4, m5, m6 = st.columns(6)
m1.metric("Всего заявлений", summary["total_applicants"])
m2.metric("С согласием", summary["agreed_count"])
m3.metric("Средний балл", summary["avg_score"] if summary["avg_score"] is not None else "—")
m4.metric("Текущий проходной", summary["passing_score"] if summary["passing_score"] is not None else "—")

prev_score = meta["passing_score_last_year"]
delta_str = None
if prev_score is not None and summary["passing_score"] is not None:
    diff = summary["passing_score"] - prev_score
    delta_str = f"{diff:+d} к прошлому году"
m5.metric("Прошлый год", prev_score if prev_score is not None else "—", delta=delta_str)

if df.empty:
    user_real_rank = 1
else:
    agreed_above = int((df[(df["has_agreement"] == 1) & (df["score"] > int(user_score))]).shape[0])
    user_real_rank = agreed_above + 1

user_in_wave = user_real_rank <= int(budget_seats)
m6.metric(
    "Ваше реальное место",
    f"#{user_real_rank}",
    delta="В зелёной волне" if user_in_wave else "Вне зелёной волны",
    delta_color="normal" if user_in_wave else "inverse",
)

found_code = None
if search_code.strip():
    found = find_applicant(df, search_code)
    if found is not None:
        found_code = str(found["code"]).strip()
        real_rank_str = str(int(found["real_rank"])) if pd.notna(found["real_rank"]) else "Нет согласия"
        wave_str = "В зелёной волне" if bool(found["in_green_wave"]) else "Вне зелёной волны"
        st.success(
            f"Код: {found['code']} | Балл: {found['score']} | Приоритет: {int(found['priority'])} | "
            f"Общее место: {int(found['total_rank'])} | Реальное место: {real_rank_str} | {wave_str}"
        )
    else:
        st.warning("Абитуриент с таким кодом не найден.")

view_df = filter_applicants_df(
    df,
    only_agreed=only_agreed,
    min_score=int(min_score) if min_score > 0 else None,
)

if view_df.empty:
    st.info("Нет записей, подходящих под выбранные фильтры.")
else:
    display_df = pd.DataFrame(
        {
            "Общее место": view_df["total_rank"].astype(int),
            "Реальное место": view_df["real_rank"].apply(
                lambda x: str(int(x)) if pd.notna(x) else "—"
            ),
            "Код абитуриента": view_df["code"].astype(str),
            "Баллы": view_df["score"].astype(int),
            "Приоритет": view_df["priority"].astype(int),
            "Согласие": view_df["has_agreement"].apply(lambda x: "Да" if int(x) == 1 else "Нет"),
            "Зелёная волна": view_df["in_green_wave"].apply(lambda x: "Да" if bool(x) else "Нет"),
        }
    )

    def highlight_rows(row: pd.Series) -> list[str]:
        row_code = str(row.get("Код абитуриента", "")).strip()
        if found_code and row_code == found_code:
            return ["background-color: #1f4e78; color: #ffffff; font-weight: bold;"] * len(row)
        if row.get("Зелёная волна") == "Да":
            return ["background-color: #164a2b; color: #e8f8ee;"] * len(row)
        return [""] * len(row)

    styled_df = display_df.style.apply(highlight_rows, axis=1)
    st.dataframe(styled_df, width="stretch", hide_index=True)

    st.subheader("Распределение баллов абитуриентов")
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.hist(view_df["score"].astype(int), bins=18, color="#4e79a7", edgecolor="white")
    ax.set_xlabel("Сумма баллов")
    ax.set_ylabel("Количество абитуриентов")
    ax.set_title(f"{selected_vuz} — {selected_spec_label}")

    cutoff = summary["passing_score"] if summary["passing_score"] is not None else prev_score
    if cutoff is not None:
        ax.axvline(
            cutoff,
            color="#e15759",
            linestyle="--",
            linewidth=2,
            label=f"Проходной балл: {cutoff}",
        )

    ax.axvline(
        int(user_score),
        color="green",
        linestyle="--",
        linewidth=2,
        label=f"Ваши баллы: {int(user_score)}",
    )
    ax.legend()

    plt.tight_layout()
    st.pyplot(fig)
    plt.close(fig)