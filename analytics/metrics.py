"""Продуктовые метрики: воронка AARRR, удержание по когортам, юнит-экономика, A/B-тест."""
from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd


def safe_div(a: float, b: float) -> float:
    return float(a) / float(b) if b else 0.0


# ---------- AARRR ----------

def aarrr_funnel(tables: dict[str, pd.DataFrame], retention_day: int = 7) -> pd.DataFrame:
    """Воронка «пиратских метрик» Д. Макклюра.

    Acquisition — установили приложение; Activation — построили первый маршрут;
    Retention — вернулись через `retention_day` дней и позже; Revenue — сделали хотя бы
    один заказ; Referral — пригласили хотя бы одного друга. Первая строка — посетители.
    Воронка строгая: на каждом этапе считаются только те, кто прошёл все предыдущие.
    """
    users = tables["users"]
    visitors = int(tables["visitors"]["visitors"].sum())
    installed = set(users["user_id"])
    activated = set(users.loc[users["activated"], "user_id"]) & installed
    retained = retained_users(tables, retention_day) & activated
    paid = set(tables["orders"]["user_id"]) & retained
    referred = set(users.loc[users["referrals"] > 0, "user_id"]) & paid
    stages = [
        ("Посетители", visitors),
        ("Acquisition: установка", len(installed)),
        ("Activation: первый маршрут", len(activated)),
        (f"Retention: вернулись на {retention_day}+ день", len(retained)),
        ("Revenue: оплатили", len(paid)),
        ("Referral: пригласили друга", len(referred)),
    ]
    df = pd.DataFrame(stages, columns=["Этап", "Пользователи"])
    df["Конверсия из предыдущего, %"] = [100.0] + [
        round(100 * safe_div(df["Пользователи"][i], df["Пользователи"][i - 1]), 2) for i in range(1, len(df))
    ]
    df["Конверсия от установки, %"] = [
        round(100 * safe_div(v, len(users)), 2) if i else float("nan") for i, v in enumerate(df["Пользователи"])
    ]
    return df


def retained_users(tables: dict[str, pd.DataFrame], day: int) -> set[int]:
    """Пользователи, у которых есть активность через `day` и более дней после регистрации."""
    users = tables["users"][["user_id", "signup_date"]]
    act = tables["activity"].merge(users, on="user_id")
    lag = (act["date"] - act["signup_date"]).dt.days
    return set(act.loc[lag >= day, "user_id"])


# ---------- Когорты ----------

def cohort_retention(tables: dict[str, pd.DataFrame], period: str = "W") -> pd.DataFrame:
    """Матрица удержания: строки — когорты по неделе регистрации, столбцы — номер периода
    с момента регистрации, значения — доля когорты, активная в этом периоде, %."""
    users = tables["users"][["user_id", "signup_date"]].copy()
    users["cohort"] = users["signup_date"].dt.to_period(period).dt.start_time
    act = tables["activity"].merge(users, on="user_id")
    step = 7 if period == "W" else 30
    act["n"] = (act["date"] - act["signup_date"]).dt.days // step
    sizes = users.groupby("cohort")["user_id"].nunique()
    counts = act.groupby(["cohort", "n"])["user_id"].nunique().unstack(fill_value=0)
    counts = counts.reindex(columns=range(int(counts.columns.max()) + 1), fill_value=0)
    matrix = counts.div(sizes, axis=0).mul(100).round(1)
    matrix.index = [d.strftime("%d.%m.%Y") for d in matrix.index]
    matrix.index.name = "Когорта"
    matrix.columns = [f"{'Нед' if period == 'W' else 'Мес'} {c}" for c in matrix.columns]
    # показываем только периоды, полностью завершившиеся для всей когорты: иначе последняя
    # диагональ занижена (часть пользователей когорты ещё не дожила до этого периода)
    last = tables["activity"]["date"].max()
    cohort_len = 7 if period == "W" else 31
    for i, cohort in enumerate(sizes.index):
        max_n = max(0, ((last - cohort).days - (cohort_len - 1)) // step)
        matrix.iloc[i, max_n + 1:] = float("nan")
    return matrix.dropna(axis=1, how="all")


# ---------- Юнит-экономика ----------

def unit_economics(tables: dict[str, pd.DataFrame], margin: float = 0.7, lifetime_months: float = 6.0) -> pd.DataFrame:
    """Юнит-экономика по каналам привлечения.

    CAC = затраты канала / число установок; ARPU = выручка / установки;
    ARPPU = выручка / платящие; LTV = ARPU в месяц × маржа × срок жизни клиента;
    ROMI = (выручка × маржа − затраты) / затраты.
    """
    users, orders, visitors = tables["users"], tables["orders"], tables["visitors"]
    days = max((visitors["date"].max() - visitors["date"].min()).days + 1, 1)
    months = days / 30
    rev = orders.merge(users[["user_id", "channel"]], on="user_id").groupby("channel")["amount"].sum()
    payers = orders.merge(users[["user_id", "channel"]], on="user_id").groupby("channel")["user_id"].nunique()
    rows = []
    for ch, cost in visitors.groupby("channel")["cost"].sum().items():
        n = int((users["channel"] == ch).sum())
        revenue = float(rev.get(ch, 0.0))
        p = int(payers.get(ch, 0))
        cac = safe_div(cost, n)
        arpu = safe_div(revenue, n)
        ltv = safe_div(arpu, months) * margin * lifetime_months
        rows.append({
            "Канал": ch,
            "Затраты, ₽": round(cost, 2),
            "Установки": n,
            "Платящие": p,
            "Выручка, ₽": round(revenue, 2),
            "CAC, ₽": round(cac, 2),
            "ARPU, ₽": round(arpu, 2),
            "ARPPU, ₽": round(safe_div(revenue, p), 2),
            "LTV, ₽": round(ltv, 2),
            "LTV/CAC": round(safe_div(ltv, cac), 2) if cac else None,
            "ROMI, %": round(100 * safe_div(revenue * margin - cost, cost), 1) if cost else None,
        })
    return pd.DataFrame(rows).sort_values("Выручка, ₽", ascending=False, ignore_index=True)


def channel_verdict(ltv_cac: float | None) -> str:
    """Правило из курса: LTV/CAC ≥ 3 — масштабировать, 1–3 — оптимизировать, < 1 — отключать."""
    if ltv_cac is None or pd.isna(ltv_cac):
        return "бесплатный канал — развивать"
    if ltv_cac >= 3:
        return "масштабировать"
    if ltv_cac >= 1:
        return "оптимизировать"
    return "отключить или пересобрать"


# ---------- A/B-тест ----------

@dataclass(frozen=True)
class ABResult:
    n_a: int
    n_b: int
    conv_a: float
    conv_b: float
    uplift: float      # относительный прирост B к A
    z: float
    p_value: float
    significant: bool


def normal_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def two_proportion_ztest(success_a: int, n_a: int, success_b: int, n_b: int, alpha: float = 0.05) -> ABResult:
    """Двусторонний z-тест разности долей с объединённой дисперсией."""
    if min(n_a, n_b) <= 0:
        raise ValueError("в каждой группе должен быть хотя бы один пользователь")
    if not (0 <= success_a <= n_a and 0 <= success_b <= n_b):
        raise ValueError("число успехов должно быть от 0 до размера группы")
    pa, pb = success_a / n_a, success_b / n_b
    pooled = (success_a + success_b) / (n_a + n_b)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    z = (pb - pa) / se if se else 0.0
    p = 2 * (1 - normal_cdf(abs(z)))
    return ABResult(n_a, n_b, pa, pb, safe_div(pb - pa, pa), z, p, p < alpha)


def ab_activation(tables: dict[str, pd.DataFrame], alpha: float = 0.05) -> ABResult:
    """A/B-тест нового онбординга: сравнение доли активированных в группах A и B."""
    u = tables["users"]
    a, b = u[u["group"] == "A"], u[u["group"] == "B"]
    return two_proportion_ztest(int(a["activated"].sum()), len(a), int(b["activated"].sum()), len(b), alpha)


def sample_size(base_rate: float, mde: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Размер каждой группы для обнаружения относительного эффекта `mde` (0.1 = +10 %)."""
    if not 0 < base_rate < 1 or mde <= 0:
        raise ValueError("base_rate должен быть в (0; 1), mde > 0")
    p2 = base_rate * (1 + mde)
    if p2 >= 1:
        raise ValueError("ожидаемая конверсия B не может быть ≥ 100 %")
    z_a = _norm_ppf(1 - alpha / 2)
    z_b = _norm_ppf(power)
    p_bar = (base_rate + p2) / 2
    num = (z_a * math.sqrt(2 * p_bar * (1 - p_bar)) + z_b * math.sqrt(base_rate * (1 - base_rate) + p2 * (1 - p2))) ** 2
    return math.ceil(num / (p2 - base_rate) ** 2)


def _norm_ppf(q: float) -> float:
    """Обратная функция стандартного нормального распределения (бисекция, без scipy)."""
    lo, hi = -10.0, 10.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if normal_cdf(mid) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# ---------- Сводка ----------

def kpis(tables: dict[str, pd.DataFrame]) -> dict[str, float]:
    users, orders, visitors = tables["users"], tables["orders"], tables["visitors"]
    revenue = float(orders["amount"].sum())
    cost = float(visitors["cost"].sum())
    n = len(users)
    return {
        "Установки": n,
        "Выручка, ₽": round(revenue, 2),
        "Маркетинг, ₽": round(cost, 2),
        "CAC, ₽": round(safe_div(cost, n), 2),
        "Конверсия в оплату, %": round(100 * safe_div(orders["user_id"].nunique(), n), 2),
        "Средний чек, ₽": round(safe_div(revenue, len(orders)), 2),
    }
