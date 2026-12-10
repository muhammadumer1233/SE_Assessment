import os

import pandas as pd

from dashboards.ecommerce.cleaning import OrdersCleaner, SessionsCleaner, check_orders_match_sessions
from dashboards.ecommerce.paths import CLEAN_FOLDER

# cleans the raw data and saves the clean files


def main():
    # clean both raw files and save the clean versions
    orders_cleaner = OrdersCleaner()
    sessions_cleaner = SessionsCleaner()
    raw_orders = orders_cleaner.load_raw()
    orders = orders_cleaner.run()
    sessions = sessions_cleaner.run()

    all_notes = []
    for note in orders_cleaner.cleaning_log:
        all_notes.append(note)
    for note in sessions_cleaner.cleaning_log:
        all_notes.append(note)
    log = pd.DataFrame(all_notes)
    print(log.to_string(index=False))

    mismatches = check_orders_match_sessions(orders, sessions)
    print()
    print("raw order rows:  ", len(raw_orders))
    print("clean order rows:", len(orders))
    print("days where orders.csv and sessions_daily.csv disagree:", mismatches)

    log.to_csv(os.path.join(CLEAN_FOLDER, "cleaning_log.csv"), index=False)
    print("saved clean files to", CLEAN_FOLDER)


if __name__ == "__main__":
    main()
