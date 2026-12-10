import os

from dashboards.ecommerce.paths import CLEAN_FOLDER
from framework.data_source import DataSource

# the dashboard only reads files made by clean_data.py


# clean orders, one row per order
class OrdersSource(DataSource):

    name = "orders"
    file_path = os.path.join(CLEAN_FOLDER, "orders_clean.csv")
    date_columns = ["order_time", "date"]


# clean daily visits, one row per day and platform
class SessionsSource(DataSource):

    name = "sessions"
    file_path = os.path.join(CLEAN_FOLDER, "sessions_clean.csv")
    date_columns = ["date"]
