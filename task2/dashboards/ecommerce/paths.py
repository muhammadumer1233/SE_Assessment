import os

# the data folder sits at the top of the project
THIS_FILE = os.path.abspath(__file__)
ECOMMERCE_FOLDER = os.path.dirname(THIS_FILE)
DASHBOARDS_FOLDER = os.path.dirname(ECOMMERCE_FOLDER)
PROJECT_FOLDER = os.path.dirname(DASHBOARDS_FOLDER)

# raw files from the client
DATA_FOLDER = os.path.join(PROJECT_FOLDER, "data")

# clean files made by clean_data.py
CLEAN_FOLDER = os.path.join(DATA_FOLDER, "clean")
