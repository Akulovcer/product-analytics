"""Streamlit-приложение «Продуктовая аналитика»: воронка AARRR, когорты, юнит-экономика, A/B-тест."""
from __future__ import annotations

import io
import zipfile

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analytics import data, metrics

st.set_page_config(page_title="Продуктовая аналитика", page_icon="📈", layout="wide")


@st.cache_data(show_spinner="Генерирую данные…")
def load_demo(days: int, seed: int, uplift: float) -> dict[str, pd.DataFrame]:
    return data.generate(days=days, seed=seed, ab_uplift=uplift)


def load_uploaded(files) -> tuple[dict[str, pd.DataFrame] | None, list[str]]:
    by_name = {f.name.rsplit(".", 1)[0].lower(): f for f in files}
    need = ["visitors", "users", "activity", "orders"]
    missing = [n for n in need if n not in by_name]
    if missing:
        return None, [f"Не загружен файл {n}.csv" for n in missing]
    tables = {n: pd.read_csv(by_name[n]) for n in need}
    errors = [e for n in need for e in data.validate(n, tables[n])]
    if errors:
        return None, errors
    return data.normalize(tables), []


def to_zip(tables: dict[str, pd.DataFrame]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, df in tables.items():
            z.writestr(f"{name}.csv", df.to_csv(index=False))
    return buf.getvalue()


# ---------- Боковая панель ----------
st.sidebar.title("Параметры")
source = st.sidebar.radio("Источник данных", ["Демо-данные", "Свои CSV"], key="source")
tables = None
if source == "Демо-данные":
    days = st.sidebar.slider("Период, дней", 14, 120, 60, key="days")
    seed = st.sidebar.number_input("Seed генератора", 0, 10_000, 42, key="seed")
    uplift = st.sidebar.slider("Эффект нового онбординга в группе B, %", 0, 50, 15, key="uplift") / 100
    tables = load_demo(days, int(seed), uplift)
else:
    files = st.sidebar.file_uploader(
        "visitors.csv, users.csv, activity.csv, orders.csv", type="csv", accept_multiple_files=True
    )
    if files:
        tables, errors = load_uploaded(files)
        for e in errors:
            st.sidebar.error(e)

margin = st.sidebar.slider("Маржинальность выручки, %", 10, 100, 70, key="margin") / 100
lifetime = st.sidebar.slider("Срок жизни клиента, мес.", 1, 24, 6, key="lifetime")
retention_day = st.sidebar.selectbox("Retention: день возврата", [1, 7, 14, 30], index=1, key="ret_day")

st.title("📈 Продуктовая аналитика")
st.caption(
    "Пример — мобильное приложение для посетителей городских парков: карта, маршруты, билеты, "
    "подписка «Парк+». Метрики считаются по выгрузкам пользователей, активности и заказов."
)

if tables is None:
    st.info("Загрузите четыре CSV-файла в боковой панели или переключитесь на демо-данные.")
    st.stop()

# ---------- KPI ----------
k = metrics.kpis(tables)
cols = st.columns(len(k))
for c, (name, value) in zip(cols, k.items(), strict=True):
    c.metric(name, f"{value:,.0f}".replace(",", " ") if value >= 1000 else f"{value:g}")

tab_funnel, tab_cohort, tab_unit, tab_ab, tab_data = st.tabs(
    ["Воронка AARRR", "Когорты удержания", "Юнит-экономика", "A/B-тест", "Данные"]
)

with tab_funnel:
    f = metrics.aarrr_funnel(tables, retention_day)
    fig = go.Figure(go.Funnel(y=f["Этап"], x=f["Пользователи"], textinfo="value+percent previous"))
    fig.update_layout(height=420, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(f, hide_index=True, use_container_width=True)
    worst = f.iloc[1:].nsmallest(1, "Конверсия из предыдущего, %").iloc[0]
    st.markdown(
        f"**Самое узкое место воронки:** «{worst['Этап']}» — "
        f"{worst['Конверсия из предыдущего, %']:.1f} % от предыдущего этапа. "
        "Гипотезы для роста стоит начинать отсюда."
    )

with tab_cohort:
    period = st.radio("Шаг когорты", ["Неделя", "Месяц"], horizontal=True, key="period")
    m = metrics.cohort_retention(tables, "W" if period == "Неделя" else "M")
    fig = px.imshow(m, text_auto=".0f", color_continuous_scale="Blues", aspect="auto",
                    labels=dict(color="Активны, %"))
    fig.update_layout(height=max(300, 28 * len(m)), margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Пустые клетки — период ещё не завершился для всей когорты.")

with tab_unit:
    u = metrics.unit_economics(tables, margin, lifetime)
    u["Решение"] = u["LTV/CAC"].map(metrics.channel_verdict)
    st.dataframe(u, hide_index=True, use_container_width=True)
    paid = u[u["Затраты, ₽"] > 0]
    if not paid.empty:
        fig = px.bar(paid, x="Канал", y=["CAC, ₽", "LTV, ₽"], barmode="group",
                     labels={"value": "₽ на пользователя", "variable": ""})
        fig.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=10), legend_title=None)
        st.plotly_chart(fig, use_container_width=True)
    st.caption("Правило: LTV/CAC ≥ 3 — канал масштабируем, 1–3 — оптимизируем, < 1 — отключаем.")

with tab_ab:
    st.subheader("Гипотеза: новый онбординг повышает активацию")
    alpha = st.select_slider("Уровень значимости α", [0.01, 0.05, 0.1], value=0.05, key="alpha")
    r = metrics.ab_activation(tables, alpha)
    c1, c2, c3 = st.columns(3)
    c1.metric("Активация A", f"{r.conv_a:.1%}", help=f"{r.n_a} пользователей")
    c2.metric("Активация B", f"{r.conv_b:.1%}", f"{r.uplift:+.1%}", help=f"{r.n_b} пользователей")
    c3.metric("p-value", f"{r.p_value:.4f}" if r.p_value >= 1e-4 else "< 0.0001")
    if r.significant:
        st.success(f"Разница статистически значима (p < {alpha}). Новый онбординг можно раскатывать.")
    else:
        st.warning(f"Разница не значима (p ≥ {alpha}). Нужно больше данных или эффект отсутствует.")
    st.divider()
    st.subheader("Калькулятор размера выборки")
    b1, b2 = st.columns(2)
    base = b1.number_input("Текущая конверсия, %", 1.0, 99.0, round(100 * r.conv_a, 1), key="base") / 100
    mde = b2.number_input("Минимальный эффект, % (относительный)", 1.0, 200.0, 10.0, key="mde") / 100
    try:
        st.metric("Нужно пользователей в каждой группе", metrics.sample_size(base, mde, alpha))
    except ValueError as e:
        st.error(str(e))

with tab_data:
    name = st.selectbox("Таблица", list(tables), key="table")
    st.dataframe(tables[name].head(500), use_container_width=True)
    st.download_button("Скачать все таблицы (zip)", to_zip(tables), "product_data.zip", "application/zip")
