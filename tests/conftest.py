import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analytics import data  # noqa: E402


@pytest.fixture(scope="session")
def demo():
    return data.generate(days=30, seed=7)


@pytest.fixture
def tiny():
    """Маленький набор с заранее известными ответами."""
    d = pd.Timestamp
    return {
        "visitors": pd.DataFrame({
            "date": [d("2025-09-01"), d("2025-09-01"), d("2025-09-30")],
            "channel": ["A", "B", "A"],
            "visitors": [100, 50, 0],
            "cost": [1000.0, 0.0, 0.0],
        }),
        "users": pd.DataFrame({
            "user_id": [1, 2, 3, 4],
            "channel": ["A", "A", "B", "B"],
            "signup_date": [d("2025-09-01")] * 4,
            "activated": [True, True, False, True],
            "group": ["A", "B", "A", "B"],
            "referrals": [0, 2, 0, 1],
        }),
        "activity": pd.DataFrame({
            "user_id": [1, 2, 3, 4, 1, 2, 3],
            "date": [d("2025-09-01")] * 4 + [d("2025-09-08"), d("2025-09-03"), d("2025-09-20")],
        }),
        "orders": pd.DataFrame({
            "order_id": [1, 2, 3],
            "user_id": [1, 1, 4],
            "date": [d("2025-09-02"), d("2025-09-10"), d("2025-09-05")],
            "amount": [300.0, 300.0, 400.0],
        }),
    }
