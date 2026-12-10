# Delivery Route Planning – Task 1

Plans delivery routes for 8 riders in Lahore, compares them with the current
area-based method, and shows the routes on a map.

## Files

```
task1.ipynb          notebook 
routes_map.html      interactive route map (created when the notebook runs)
data/task1/
    orders_2026-11-28.csv
    riders.csv
    depot.csv
```

## Setup

Requires Python 3.9 or newer.

```
pip install pandas numpy ortools folium jupyter
```

## How to run

1. Open `task1.ipynb` in Jupyter or VS Code.
2. Run all cells (Kernel → Restart & Run All).
3. The router takes about 60 seconds to solve.
4. Open `routes_map.html` in a browser to view the map.

## Notebook sections

1. **Load and check data:** finds and fixes one duplicate (D0043), one order with
   no location (D0089, reported as undeliverable) and one swapped lat/lon (D0018).
2. **Helpers:** distance and travel-time matrices (straight-line × 1.3, 20 km/h,
   5 min per stop).
3. **Router:** OR-Tools with delivery windows, rider shifts, 30 kg / 25-order
   limits and warehouse reloads.
4. **Baseline and comparison:** area-based plan like the supervisor's, both plans
   scored by the same simulator on distance, rider hours, late and undelivered orders.
5. **Map:** routes per rider, undelivered orders in grey.
6. **Tests:** `assert`-based checks for capacity limits, shifts, windows and that
   every order is delivered or reported as undelivered.
7. **Written answers.**

## Assumptions and limits

- Road distance estimated as straight-line distance × 1.3, at a fixed 20 km/h.
- Travel times rounded to whole minutes in the solver.
- Solver stops after 60 seconds, so results can vary slightly between runs.
