"""Генерация и загрузка данных продукта.

Пример — мобильное приложение для посетителей городских парков: карта, маршруты,
билеты на мероприятия, платная подписка «Парк+». Данные синтетические, но устроены
как настоящие выгрузки: пользователи, дни активности и заказы.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Channel:
    name: str
    visitors_per_day: int   # сколько человек видят рекламу или страницу в магазине
    install_rate: float     # доля установивших приложение
    activation_rate: float  # доля установивших, кто построил первый маршрут
    retention_7d: float     # доля активированных, кто вернулся через неделю
    pay_rate: float         # доля активированных, кто купил билет или подписку
    cost_per_visitor: float  # затраты на канал в расчёте на одного посетителя, ₽


DEFAULT_CHANNELS: tuple[Channel, ...] = (
    Channel("Яндекс Директ", 400, 0.06, 0.55, 0.30, 0.12, 4.0),
    Channel("VK Реклама", 350, 0.05, 0.50, 0.25, 0.09, 3.0),
    Channel("Telegram-каналы", 150, 0.09, 0.65, 0.35, 0.15, 5.0),
    Channel("QR-коды в парке", 250, 0.12, 0.70, 0.40, 0.18, 0.8),
    Channel("Органика", 120, 0.10, 0.60, 0.33, 0.14, 0.0),
)

USER_COLUMNS = ["user_id", "channel", "signup_date", "activated", "group", "referrals"]
ACTIVITY_COLUMNS = ["user_id", "date"]
ORDER_COLUMNS = ["order_id", "user_id", "date", "amount"]
VISITOR_COLUMNS = ["date", "channel", "visitors", "cost"]


def generate(
    days: int = 60,
    seed: int = 42,
    start: str = "2025-09-01",
    channels: tuple[Channel, ...] = DEFAULT_CHANNELS,
    ab_uplift: float = 0.15,
) -> dict[str, pd.DataFrame]:
    """Синтетические данные за `days` дней.

    Пользователи случайно делятся на группы A и B (эксперимент с новым онбордингом);
    в группе B вероятность активации выше на `ab_uplift` (относительно).
    """
    if days < 1:
        raise ValueError("days должно быть не меньше 1")
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start, periods=days, freq="D")

    visitors_rows, users_rows, activity_rows, order_rows = [], [], [], []
    uid = 0
    oid = 0
    for d in dates:
        for ch in channels:
            visitors = int(rng.poisson(ch.visitors_per_day))
            visitors_rows.append((d, ch.name, visitors, round(visitors * ch.cost_per_visitor, 2)))
            installs = int(rng.binomial(visitors, ch.install_rate))
            for _ in range(installs):
                uid += 1
                group = "B" if rng.random() < 0.5 else "A"
                p_act = ch.activation_rate * (1 + ab_uplift if group == "B" else 1)
                activated = bool(rng.random() < min(p_act, 1.0))
                referrals = int(rng.poisson(0.3)) if activated else 0
                users_rows.append((uid, ch.name, d, activated, group, referrals))
                activity_rows.append((uid, d))
                if not activated:
                    continue
                # возвраты: вероятность падает с номером недели
                for day in range(1, days):
                    when = d + pd.Timedelta(days=day)
                    if when > dates[-1]:
                        break
                    week = day // 7 + 1
                    p_back = ch.retention_7d / week / 3.5
                    if rng.random() < p_back:
                        activity_rows.append((uid, when))
                if rng.random() < ch.pay_rate:
                    n_orders = 1 + int(rng.poisson(0.8))
                    for _ in range(n_orders):
                        oid += 1
                        when = d + pd.Timedelta(days=int(rng.integers(0, 30)))
                        if when > dates[-1]:
                            continue
                        amount = float(rng.choice([299.0, 450.0, 690.0, 199.0], p=[0.4, 0.3, 0.1, 0.2]))
                        order_rows.append((oid, uid, when, amount))

    return {
        "visitors": pd.DataFrame(visitors_rows, columns=VISITOR_COLUMNS),
        "users": pd.DataFrame(users_rows, columns=USER_COLUMNS),
        "activity": pd.DataFrame(activity_rows, columns=ACTIVITY_COLUMNS).drop_duplicates(),
        "orders": pd.DataFrame(order_rows, columns=ORDER_COLUMNS),
    }


def validate(name: str, df: pd.DataFrame) -> list[str]:
    """Проверить загруженную таблицу; вернуть список ошибок (пустой — всё хорошо)."""
    required = {
        "visitors": VISITOR_COLUMNS,
        "users": USER_COLUMNS,
        "activity": ACTIVITY_COLUMNS,
        "orders": ORDER_COLUMNS,
    }[name]
    missing = [c for c in required if c not in df.columns]
    errors = [f"{name}: нет столбца «{c}»" for c in missing]
    if not missing and "date" in df.columns:
        if pd.to_datetime(df["date"], errors="coerce").isna().any():
            errors.append(f"{name}: в столбце «date» есть значения, которые не являются датой")
    if not missing and name == "orders" and (pd.to_numeric(df["amount"], errors="coerce") < 0).any():
        errors.append("orders: сумма заказа не может быть отрицательной")
    return errors


def normalize(tables: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Привести типы столбцов загруженных CSV к ожидаемым."""
    out = {k: v.copy() for k, v in tables.items()}
    for name, col in (("visitors", "date"), ("users", "signup_date"), ("activity", "date"), ("orders", "date")):
        out[name][col] = pd.to_datetime(out[name][col])
    out["users"]["activated"] = out["users"]["activated"].astype(str).str.lower().isin(["true", "1", "да"])
    out["orders"]["amount"] = pd.to_numeric(out["orders"]["amount"])
    return out
