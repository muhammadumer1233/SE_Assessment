import os

import pandas as pd


class DataSource:

    name = "base"
    file_path = ""
    date_columns = []

    def load(self):
        if not os.path.exists(self.file_path):
            message = "clean file not found: " + self.file_path + ", run python clean_data.py first"
            raise FileNotFoundError(message)

        # read 
        data = pd.read_csv(self.file_path, parse_dates=self.date_columns)
        return data
