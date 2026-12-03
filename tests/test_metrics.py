import math

import pytest

from analytics import metrics


def test_funnel_counts(tiny):
    f = metrics.aarrr_funnel(tiny, retention_day=7).set_index("Этап")["Пользователи"]
    assert f["Посетители"] == 150
    assert f["Acquisition: установка"] == 4
    assert f["Activation: первый маршрут"] == 3
    assert f["Retention: вернулись на 7+ день"] == 1  # только пользователь 1 (8 сентября)
    assert f["Revenue: оплатили"] == 1  # платили 1 и 4, но вернулся только 1
    assert f["Referral: пригласили друга"] == 0  # пользователь 1 никого не пригласил


def test_funnel_conversions(tiny):
    f = metrics.aarrr_funnel(tiny)
    assert f["Конверсия из предыдущего, %"].iloc[2] == 75.0
    assert f["Конверсия от установки, %"].iloc[1] == 100.0


def test_funnel_is_monotonic_on_demo(demo):
    f = metrics.aarrr_funnel(demo)
    v = f["Пользователи"].tolist()
    assert v == sorted(v, reverse=True)
    assert (f["Конверсия из предыдущего, %"] <= 100).all()


def test_cohort_matrix(tiny):
    m = metrics.cohort_retention(tiny, "W")
    assert m.loc["01.09.2025", "Нед 0"] == 100.0
    assert m.loc["01.09.2025", "Нед 1"] == 25.0
    # к 20.09 неделя 2 завершилась не для всей когорты — столбец не показывается
    assert "Нед 2" not in m.columns


def test_cohort_values_are_percentages(demo):
    m = metrics.cohort_retention(demo, "W")
    vals = m.stack()
    assert ((vals >= 0) & (vals <= 100)).all()
    assert (m["Нед 0"] == 100).all()


def test_unit_economics(tiny):
    u = metrics.unit_economics(tiny, margin=0.5, lifetime_months=6).set_index("Канал")
    a = u.loc["A"]
    assert a["Установки"] == 2
    assert a["CAC, ₽"] == 500
    assert a["Выручка, ₽"] == 600
    assert a["ARPPU, ₽"] == 600
    assert a["ROMI, %"] == -70.0  # (600*0.5 - 1000) / 1000
    assert u.loc["B", "LTV/CAC"] is None or math.isnan(u.loc["B", "LTV/CAC"])


@pytest.mark.parametrize("ratio,expected", [
    (5, "масштабировать"), (3, "масштабировать"), (1.5, "оптимизировать"),
    (0.4, "отключить или пересобрать"), (None, "бесплатный канал — развивать"),
])
def test_channel_verdict(ratio, expected):
    assert metrics.channel_verdict(ratio) == expected


def test_ztest_known_values():
    # 200/1000 против 250/1000: z ≈ 2.68, p ≈ 0.0074
    r = metrics.two_proportion_ztest(200, 1000, 250, 1000)
    assert r.z == pytest.approx(2.68, abs=0.01)
    assert r.p_value == pytest.approx(0.0074, abs=0.0005)
    assert r.significant
    assert r.uplift == pytest.approx(0.25)


def test_ztest_no_difference():
    r = metrics.two_proportion_ztest(50, 100, 50, 100)
    assert r.p_value == pytest.approx(1.0)
    assert not r.significant


@pytest.mark.parametrize("args", [(1, 0, 1, 10), (11, 10, 1, 10)])
def test_ztest_validates_input(args):
    with pytest.raises(ValueError):
        metrics.two_proportion_ztest(*args)


def test_ab_detects_big_effect():
    from analytics import data
    big = data.generate(days=40, seed=3, ab_uplift=0.3)
    assert metrics.ab_activation(big).significant


def test_sample_size_matches_reference():
    # классический пример: база 10 %, +20 % относительно → ≈ 3 841 на группу
    n = metrics.sample_size(0.10, 0.20)
    assert 3800 <= n <= 3900


def test_sample_size_validates():
    with pytest.raises(ValueError):
        metrics.sample_size(0.9, 0.5)


def test_kpis(tiny):
    k = metrics.kpis(tiny)
    assert k["Выручка, ₽"] == 1000
    assert k["CAC, ₽"] == 250
    assert k["Конверсия в оплату, %"] == 50.0
    assert k["Средний чек, ₽"] == pytest.approx(333.33)
