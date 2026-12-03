# Product analytics: AARRR funnel, cohorts, unit economics, A/B test

[Русская версия](README.md)

A Streamlit app for product managers. It reads exports of users, activity and orders and shows where users drop off, which acquisition channels pay off, and whether a hypothesis was confirmed.

The sample data describes a mobile app for visitors of city parks: map, routes, event tickets, a "Park+" subscription. Demo data is generated; you can also upload your own CSV files.

![AARRR funnel](docs/funnel.png)

## Features

| Tab | What it computes | Decision it supports |
|---|---|---|
| AARRR funnel | Visitors → install → activation → return → payment → referral (strict funnel), step conversions, the narrowest step | Where to start growth hypotheses |
| Retention cohorts | Share of each cohort (signup week or month) active in each following period; incomplete periods are hidden | Whether retention improves for new cohorts after product changes |
| Unit economics | Per channel: spend, CAC, ARPU, ARPPU, LTV, LTV/CAC, ROMI and a recommendation | Which channels to scale, optimise or switch off |
| A/B test | Activation rate in groups A and B, relative uplift, two-proportion z-test, p-value; sample size calculator | Whether to roll out the new onboarding and how many users a test needs |
| Data | Table preview and download of all tables as a zip | Check the source data |

Sidebar settings: generator period and seed, effect in group B, margin, customer lifetime, Retention day.

## Running

### Locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501.

### With Docker

```bash
docker build -t product-analytics .
docker run -p 8501:8501 product-analytics
```

## Your own data

Switch "Источник данных" (data source) to "Свои CSV" (own CSV) and upload four files:

| File | Columns |
|---|---|
| `visitors.csv` | `date`, `channel`, `visitors`, `cost` |
| `users.csv` | `user_id`, `channel`, `signup_date`, `activated`, `group`, `referrals` |
| `activity.csv` | `user_id`, `date` |
| `orders.csv` | `order_id`, `user_id`, `date`, `amount` |

The app checks that all columns are present, dates parse and order amounts are non-negative. Sample files can be downloaded from the "Данные" (data) tab.

## Tests

```bash
pip install -r requirements-dev.txt
ruff check .
pytest -v
```

- `tests/test_metrics.py` — metrics on a tiny dataset with precomputed answers and on demo data; the z-test is checked against a reference example, the sample size against the textbook formula.
- `tests/test_data.py` — the generator (reproducibility, consistency between tables) and validation of uploaded CSV files.
- `tests/test_app.py` — end-to-end UI tests with `streamlit.testing`: the app starts without errors, shows KPIs and recalculates when settings change.

GitHub Actions (`.github/workflows/ci.yml`) runs the linter and tests on every commit, then builds the Docker image and checks that the app in the container answers on `/_stcore/health`.

## Layout

```
app.py                  Streamlit UI
analytics/data.py       data generation, validation and normalisation
analytics/metrics.py    metrics: AARRR, cohorts, unit economics, A/B test
tests/                  pytest tests
Dockerfile              app image
.github/workflows/      CI: lint, tests, image build and check
```

## Method

- **AARRR** — Dave McClure's "pirate metrics". The funnel is strict: each step counts only users who passed all previous steps.
- **CAC** = channel spend / installs. **ARPU** = revenue / installs. **LTV** = monthly ARPU × margin × customer lifetime. **ROMI** = (revenue × margin − spend) / spend.
- **LTV/CAC rule**: ≥ 3 scale, 1–3 optimise, < 1 switch off.
- **A/B test** — two-sided two-proportion z-test with pooled variance. Sample size uses the two-proportion formula for the given α and 80 % power.

Author: Sergey Akulov, NUST MISIS, group ММН-24-10. Project for the "Python analytics" and "Automated testing" courses and the term paper.
