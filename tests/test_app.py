"""Сквозные тесты интерфейса через streamlit.testing (без браузера)."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def run(**state):
    at = AppTest.from_file(APP, default_timeout=60)
    for k, v in state.items():
        at.session_state[k] = v
    return at.run()


def test_app_starts_without_errors():
    at = run()
    assert not at.exception
    assert at.title[0].value == "📈 Продуктовая аналитика"
    assert len(at.tabs) == 5


def test_kpis_are_shown():
    at = run()
    labels = [m.label for m in at.metric]
    assert "Установки" in labels and "CAC, ₽" in labels


def test_changing_period_recalculates():
    at = run(days=14)
    small = next(m.value for m in at.metric if m.label == "Установки")
    at = run(days=60)
    big = next(m.value for m in at.metric if m.label == "Установки")
    assert int(big.replace(" ", "")) > int(small.replace(" ", ""))


def test_csv_mode_without_files_shows_hint():
    at = run(source="Свои CSV")
    assert not at.exception
    assert any("Загрузите четыре CSV" in i.value for i in at.info)
