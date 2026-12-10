# Nikahnama Registry: union council prototype

This is a small web app for entering Nikahnama (marriage contract) records into a SQLite
database. A union council clerk fills in a step-by-step form, and every input is checked
before it is saved. A report page shows the median mahr and the share of mahr that is
deferred, by district and year.

The prototype covers four districts of Punjab, with 10 union councils each:

| District | Union councils | Code |
|---|---|---|
| Lahore | 10 | `LHR` |
| Kasur | 10 | `KSR` |
| Nankana Sahib | 10 | `NNS` |
| Sheikhupura | 10 | `SKP` |

## Requirements

- Python 3.10 or newer (built and tested on 3.12)
- The Flask and SQLAlchemy packages, listed in `requirements.txt`

## Run it

Run these commands from this folder.

**1. Create a virtual environment and install the packages**

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

On Windows, use `.venv\Scripts\pip` and `.venv\Scripts\python` wherever these steps say `.venv/bin/...`.

**2. Build the database.** Skip this step if `nikahnama.db` is already present and you want to keep its data.

```bash
.venv/bin/python create_db.py            # creates an empty nikahnama.db from schema.sql (deletes any existing one)
.venv/bin/python load_union_councils.py  # adds the 4 districts, their 40 union councils and one registrar per council
.venv/bin/python generate_synthetic.py   # adds 200 synthetic Nikahnama records spread across the 40 union councils
```

**3. Start the app**

```bash
.venv/bin/python app.py
```

Open http://127.0.0.1:5001 in a browser. To stop the app, press Ctrl+C.


## Pages

| Page | URL | What it does |
|---|---|---|
| Records | `/` | Lists every record, newest marriage first. You can search by name, registration number, union council or CNIC. |
| New entry | `/new` | A seven-step form: registration, marriage, bride, groom, witnesses, mahr and conditions. |
| Record | `/record/<id>` | Shows one saved record in full. |
| Reports | `/report` | Shows the median mahr and the deferred share of mahr by district and year, as charts and a table. You can filter it to one district. |

In the form, the clerk picks the province (Punjab), then a district, then a union council in that district, then the registrar licensed for that union council. Each list only shows choices that belong to the one above it.

## What the form checks

The form checks inputs at three levels:

1. **In the browser.** `static/form.js` flags mistakes as the clerk types.
2. **On the server.** `validation.py` checks everything again before saving.
3. **In the database.** CHECK, UNIQUE and foreign-key constraints in `schema.sql` reject bad data even if the first two levels are bypassed.

The main rules:

- **CNICs:** every CNIC has exactly 13 digits. Dashes are allowed. No CNIC may appear twice in one record.
- **Dates:** every date must be a real calendar date. The marriage date cannot be in the future. The registration date must be on or after the marriage date.
- **Ages:** each person's age is worked out from their date of birth. The bride and groom must be at least the minimum age for the province.
- **Mahr:** the amount paid cannot be more than the total mahr. The deferred amount is calculated as total minus paid. The mahr items must add up to the total.
- **Location and registrar:** the union council must belong to the chosen district and province, and the registrar must be licensed for that union council.
- **Uniqueness:** each registration number can be used only once. The clerk copies it from the paper Nikahnama.

## Where the data comes from

- **Union councils:** one CSV per district in the `union_councils/` folder, with the columns `uc_no`, `name` and `uc_code`.
  - `lahore.csv` holds the first 10 union councils of Lahore, as listed by District Lahore, Government of the Punjab (2017).
  - `kasur.csv`, `nankana_sahib.csv` and `sheikhupura.csv` hold the first 10 rural union councils of each District Council, from the Punjab government's tables of rural union councils.
  - Codes follow the official UC numbers, for example `LHR-UC-001` or `KSR-UC-010`.
- **Registrars:** these are made up. `load_union_councils.py` creates one per union council, with a random name and CNIC. The licence number matches the union council, so `KSR-UC-008` gets `KSR-NR-008`. The script uses a fixed seed (40), so it creates the same registrars every time. Running it again adds nothing twice.
- **Records:** these are synthetic too (see below). Any match between a generated name or CNIC and a real person is coincidence.

To add a district, put its CSV in `union_councils/`, add a line to `DISTRICTS` in `load_union_councils.py`, and add its name to `ALLOWED` in `app.py` so the form offers it.

## Synthetic data

`generate_synthetic.py` builds random but realistic records with a fixed random seed. Each record goes to a randomly chosen union council, with that union council's registrar, so 200 records end up spread across all 40. Each record goes through the same `validate()` and `save()` functions as the form, so it obeys every rule above.

Each record uses its own district in its text. A Kasur record has a Kasur address, and plots in its mahr are in Kasur.

The synthetic records are easy to tell apart from real entries. Their registration numbers start with `SYN-`:

```
SYN-KSR-2024-00012
     │    │    └── running number, counted across all districts
     │    └── year of the marriage
     └── district code
```

All synthetic CNICs start with 3520 (the Lahore prefix), whatever the district.

```bash
.venv/bin/python generate_synthetic.py 500       # add 500 records instead of 200
.venv/bin/python generate_synthetic.py --seed 7  # use a different random seed (the default is 2026)
.venv/bin/python generate_synthetic.py --remove  # delete all synthetic records and keep the union councils and registrars
```

With the same seed, the script makes the same records when run on the same day. Marriage dates are counted back from today, so running it on a different day gives different dates.

## Viewing the database directly

```bash
sqlite3 nikahnama.db ".tables"
sqlite3 nikahnama.db "SELECT count(*) FROM nikahnama;"
```

You can also open `nikahnama.db` in a GUI tool such as DB Browser for SQLite.

## Files

| File | Purpose |
|---|---|
| `schema.sql` | The nine tables and their constraints |
| `create_db.py` | Creates the database and turns on foreign keys for every connection |
| `union_councils/` | One CSV of union councils per district |
| `load_union_councils.py` | Loads the districts, union councils and registrars |
| `validation.py` | Server-side checks (`validate`) and the single-transaction save (`save`) |
| `generate_synthetic.py`, `synthetic_names.py` | Synthetic record generator and its name lists |
| `app.py` | Flask app with the routes, dropdown lookups and report calculations |
| `templates/`, `static/` | HTML templates, CSS, form script and font |
