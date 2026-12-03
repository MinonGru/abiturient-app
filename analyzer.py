import pandas as pd

from database import get_connection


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


def load_applicants_df(
    vuz_name: str = "РТУ МИРЭА",
    specialty_code: str = "09.03.01",
    budget_seats: int = 2,
) -> pd.DataFrame:
    vuz_id = get_vuz_id(vuz_name, specialty_code)
    if vuz_id is None:
        raise ValueError(f"Вуз/направление не найдены: {vuz_name} ({specialty_code})")

    with get_connection() as conn:
        df = pd.read_sql_query(
            """
            SELECT id, code, score, priority, has_agreement
            FROM applicants
            WHERE vuz_id = ?;
            """,
            conn,
            params=(vuz_id,),
        )

    if df.empty:
        return df

    df = df.sort_values(by=["score", "priority"], ascending=[False, True]).reset_index(drop=True)
    df["total_rank"] = df.index + 1

    agreed_df = df[df["has_agreement"] == 1].copy()
    agreed_df["real_rank"] = range(1, len(agreed_df) + 1)

    df = df.merge(agreed_df[["id", "real_rank"]], on="id", how="left")
    df["in_green_wave"] = df["real_rank"].notna() & (df["real_rank"] <= budget_seats)
    return df


def filter_applicants_df(
    df: pd.DataFrame,
    only_agreed: bool = False,
    min_score: int | None = None,
) -> pd.DataFrame:
    if df.empty:
        return df
    filtered = df.copy()
    if only_agreed:
        filtered = filtered[filtered["has_agreement"] == 1]
    if min_score is not None:
        filtered = filtered[filtered["score"] >= min_score]
    return filtered.reset_index(drop=True)


def get_summary(df: pd.DataFrame, budget_seats: int | None = None) -> dict:
    if df.empty:
        return {
            "total_applicants": 0,
            "agreed_count": 0,
            "avg_score": None,
            "passing_score": None,
        }

    agreed_df = df[df["has_agreement"] == 1].sort_values(by=["score", "priority"], ascending=[False, True])
    passing_score = None
    if budget_seats and budget_seats > 0 and not agreed_df.empty:
        idx = min(budget_seats, len(agreed_df)) - 1
        passing_score = int(agreed_df.iloc[idx]["score"])

    return {
        "total_applicants": int(len(df)),
        "agreed_count": int(len(agreed_df)),
        "avg_score": round(float(df["score"].mean()), 1),
        "passing_score": passing_score,
    }


def find_applicant(df: pd.DataFrame, code: str) -> pd.Series | None:
    if df.empty:
        return None
    matches = df[df["code"].str.strip() == code.strip()]
    if matches.empty:
        return None
    return matches.iloc[0]