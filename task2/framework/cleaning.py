import os

import pandas as pd


class Cleaner:

    name = "base"
    raw_path = ""
    clean_path = ""

    def __init__(self):
        # problems found while cleaning
        self.cleaning_log = []

    def load_raw(self):
        # read the raw csv file into a table
        raw_data = pd.read_csv(self.raw_path)
        return raw_data

    def clean(self, data):
        return data

    def log_problem(self, problem, rows_affected, action):
        note = {}
        note["source"] = self.name
        note["problem"] = problem
        note["rows"] = int(rows_affected)
        note["action"] = action
        self.cleaning_log.append(note)

    def save(self, clean_data):
        # output folder
        folder = os.path.dirname(self.clean_path)
        os.makedirs(folder, exist_ok=True)

        clean_data.to_csv(self.clean_path, index=False)

    def run(self):
        self.cleaning_log = []

        raw_data = self.load_raw()
        clean_data = self.clean(raw_data)
        self.save(clean_data)
        return clean_data
