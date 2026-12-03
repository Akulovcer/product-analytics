import pandas as pd
import pytest

from analytics import data


def test_generate_has_all_tables_and_columns(demo):
    assert set(demo) == {"visitors", "users", "activity", "orders"}
    assert list(demo["users"].columns) == data.USER_COLUMNS
    assert list(demo["orders"].columns) == data.ORDER_COLUMNS


def test_generate_is_reproducible():
    a = data.generate(days=10, seed=1)
    b = data.generate(days=10, seed=1)
    pd.testing.assert_frame_equal(a["users"], b["users"])
    pd.testing.assert_frame_equal(a["orders"], b["orders"])


def test_generated_data_is_consistent(demo):
    users = set(demo["users"]["user_id"])
    assert set(demo["activity"]["user_id"]) <= users
    assert set(demo["orders"]["user_id"]) <= users
    last = demo["visitors"]["date"].max()
    assert demo["orders"]["date"].max() <= last
    assert demo["activity"]["date"].max() <= last
    # платят только активированные
    paid = demo["users"].set_index("user_id").loc[list(set(demo["orders"]["user_id"])), "activated"]
    assert paid.all()


def test_generate_rejects_bad_period():
    with pytest.raises(ValueError):
        data.generate(days=0)


def test_validate_reports_missing_column(tiny):
    broken = tiny["orders"].drop(columns=["amount"])
    assert data.validate("orders", broken) == ["orders: нет столбца «amount»"]


def test_validate_rejects_negative_amount_and_bad_date(tiny):
    o = tiny["orders"].copy()
    o.loc[0, "amount"] = -1
    assert "orders: сумма заказа не может быть отрицательной" in data.validate("orders", o)
    a = tiny["activity"].astype({"date": str})
    a.loc[0, "date"] = "не дата"
    assert data.validate("activity", a)


def test_normalize_parses_csv_strings(tiny):
    raw = {k: v.astype(str) for k, v in tiny.items()}
    out = data.normalize(raw)
    assert pd.api.types.is_datetime64_any_dtype(out["users"]["signup_date"])
    assert out["users"]["activated"].tolist() == [True, True, False, True]
    assert out["orders"]["amount"].sum() == 1000
