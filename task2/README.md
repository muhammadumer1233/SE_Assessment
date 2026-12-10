# Dashboard framework and e-commerce dashboard

This project has two parts:
- a small framework that every client dashboard can build on;
- the first dashboard built on it, for an e-commerce client in Lahore.

## How to run it

You need Python 3.10 or newer.

```bash
# 1. create a virtual environment and install the libraries
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. clean the raw data and save the clean files (needed before step 3)
python clean_data.py

# 3. start the dashboard. it opens at http://localhost:8501
streamlit run app.py

# 4. run the tests
python -m pytest
```

The project works in two separate steps:

1. **Cleaning.** `clean_data.py` reads the raw files in `data/` (`orders.csv` and `sessions_daily.csv`) and fixes the problems it finds. It saves three files to `data/clean/`:
   - `orders_clean.csv`: the clean orders;
   - `sessions_clean.csv`: the clean daily sessions;
   - `cleaning_log.csv`: every problem found and what was done about it.
2. **Dashboard.** The dashboard only reads the files in `data/clean/`. It has no cleaning code of its own. If those files are missing, it stops with a message telling you to run `python clean_data.py`.

When the raw data or a cleaning rule changes:
1. Run `python clean_data.py` again.
2. Restart the dashboard. It keeps the data in memory while it runs, so it won't see the new files until it restarts.

## Libraries and what each one does

| Library | What it does here |
|---|---|
| pandas | Reads the raw files and cleans them (in `clean_data.py`), then reads the clean files and calculates every metric (in the dashboard). |
| streamlit | Turns the Python script into a web page with a sidebar, filters and tiles, with no HTML or JavaScript needed. |
| plotly | Draws the interactive charts, which show exact values when you hover over them. |
| pytest | Runs the tests in `tests/`. |

## Project layout

```
app.py                      step 2: starts the dashboard on the clean files
clean_data.py               step 1: cleans the raw data and saves data/clean/
framework/                  shared by every dashboard
    cleaning.py             Cleaner: raw file in, clean file and log out
    data_source.py          DataSource: reads a clean file for the dashboard
    metrics.py              MetricRegistry: metrics stored by name
    filters.py              FilterSet: date range and list filters
    access.py               AccessPolicy: which role sees which rows and metrics
    dashboard.py            Dashboard: the base class a dashboard extends
    streamlit_app.py        the shared page: role picker, filters, cleaning log
dashboards/ecommerce/       everything specific to this client
    paths.py                where the raw and clean files live
    cleaning.py             the cleaning rules for the two raw files
    sources.py              the two clean files the dashboard reads
    metrics.py              the metric functions
    dashboard.py            setup() and layout() for this dashboard
tests/                      tests for every metric calculation
```

## How to add a new dashboard

Say a client needs a finance dashboard. Everything goes in a new folder, and nothing in `framework/` changes.

**1. Create the folder** `dashboards/finance/`, with an empty `__init__.py` inside.

**2a. Write a cleaner for each raw file** in `dashboards/finance/cleaning.py`. Run it from a cleaning script like `clean_data.py`:

```python
import pandas as pd

from framework.cleaning import Cleaner

class InvoicesCleaner(Cleaner):
    name = "invoices"
    raw_path = "data/finance/invoices.csv"
    clean_path = "data/finance/clean/invoices_clean.csv"

    def clean(self, data):
        # make a date column so the shared date filter works
        data["date"] = pd.to_datetime(data["invoice_date"])

        # record each fix so it shows up in the cleaning log
        missing = data["amount"].isna().sum()
        has_amount = data["amount"].notna()
        data = data[has_amount]
        self.log_problem("amount missing", missing, "row removed")
        return data
```

**2b. Write a data source for each clean file** in `dashboards/finance/sources.py`. It only says where the file is and which columns are dates:

```python
from framework.data_source import DataSource

class InvoicesSource(DataSource):
    name = "invoices"
    file_path = "data/finance/clean/invoices_clean.csv"
    date_columns = ["date"]
```

**3. Write each metric as a plain function** in `dashboards/finance/metrics.py`:

```python
def total_invoiced(invoices):
    return float(invoices["amount"].sum())
```

**4. Write the dashboard class** in `dashboards/finance/dashboard.py`:

```python
import streamlit as st
from framework.dashboard import Dashboard
from dashboards.finance import metrics
from dashboards.finance.sources import InvoicesSource

class FinanceDashboard(Dashboard):
    title = "Finance dashboard"

    def setup(self):
        self.add_source(InvoicesSource())
        self.metrics.add("invoiced", metrics.total_invoiced, "invoices", "Invoiced (PKR)")
        self.filters.add_date_range("date", "Date range")
        self.access.add_role("Finance team")

    def layout(self, data, role, selections):
        st.metric("Invoiced (PKR)", self.metric("invoiced", data, role))
```

**5. Add a start file** called `finance_app.py`:

```python
from dashboards.finance.dashboard import FinanceDashboard
from framework.streamlit_app import run_dashboard

run_dashboard(FinanceDashboard)
```

Then start it with `streamlit run finance_app.py`. The new dashboard gets all of the following from the framework without extra code:
- loading and caching the data;
- the sidebar filters and the role picker;
- row-level and metric-level access control;
- the cleaning log on the page (set `cleaning_log_path` to the saved log).

**Two conventions to follow:**
- Give every dataset a `date` column and use the same column names across datasets (for example `platform` and `area`). One filter then works on all of them.
- A dataset without a filter's column is simply not filtered by it. A dataset without a role's restricted column is hidden from that role.

## How to add a new metric

This needs a few small steps. The "repeat rate by acquisition source" chart was added this way:

1. Write a function in the dashboard's `metrics.py`.
2. Register it in `setup()` with `self.metrics.add(...)`.
3. Show it in `layout()`.
4. If a role has a fixed list of allowed metrics, add the new name to that list.
5. Add a test in `tests/test_metrics.py`.
