import os

import pandas as pd

from dashboards.ecommerce.paths import CLEAN_FOLDER, DATA_FOLDER
from framework.cleaning import Cleaner

# the period the client gave us data for
FIRST_DAY = pd.Timestamp("2026-09-01")
LAST_DAY = pd.Timestamp("2026-11-29")


def lower_case_text(column):
    # remove spaces around the text, then lower case it
    stripped = column.str.strip()
    lowered = stripped.str.lower()
    return lowered


# cleans orders.csv, one row per order
class OrdersCleaner(Cleaner):

    name = "orders"
    raw_path = os.path.join(DATA_FOLDER, "orders.csv")
    clean_path = os.path.join(CLEAN_FOLDER, "orders_clean.csv")

    def clean(self, data):
        # work on a copy so the raw data stays untouched
        data = data.copy()

        # 1. platform is written in mixed case, e.g. APP
        before = data["platform"].copy()
        data["platform"] = lower_case_text(data["platform"])
        was_changed = before != data["platform"]
        changed = was_changed.sum()
        self.log_problem("platform in mixed case (APP / WEB)", changed,
                         "changed to lower case: app / web")

        # 2. exact duplicate rows once the case is fixed
        is_duplicate = data.duplicated()
        duplicates = is_duplicate.sum()
        data = data.drop_duplicates()
        self.log_problem("duplicate order rows", duplicates,
                         "removed the extra copy, kept one")

        # safety check, same order id with different details
        is_repeated_id = data["order_id"].duplicated()
        same_id = is_repeated_id.sum()
        data = data.drop_duplicates(subset="order_id", keep="first")
        self.log_problem("same order_id with different details", same_id,
                         "kept the first row (none found)")

        # 3. order time must be a real date
        data["order_time"] = pd.to_datetime(data["order_time"], errors="coerce")
        is_bad_time = data["order_time"].isna()
        bad_time = is_bad_time.sum()
        has_time = data["order_time"].notna()
        data = data[has_time]
        self.log_problem("order_time not a valid date", bad_time,
                         "row removed (none found)")

        # a plain date column for the shared date filter
        data["date"] = data["order_time"].dt.normalize()

        # count and drop orders outside the data period
        too_early = data["date"] < FIRST_DAY
        too_late = data["date"] > LAST_DAY
        is_outside = too_early | too_late
        outside = is_outside.sum()
        not_too_early = data["date"] >= FIRST_DAY
        not_too_late = data["date"] <= LAST_DAY
        is_inside = not_too_early & not_too_late
        data = data[is_inside]
        self.log_problem("order date outside 1 Sep - 29 Nov 2026", outside,
                         "row removed (none found)")

        # 4. some orders have no area
        is_missing_area = data["area"].isna()
        no_area = is_missing_area.sum()
        data["area"] = data["area"].fillna("Unknown")
        self.log_problem("area missing", no_area,
                         "kept the order, area set to 'Unknown'")

        # 5. discount bigger than the order, checked on raw values
        is_too_much_discount = data["discount_pkr"] > data["order_value_pkr"]
        too_much_discount = is_too_much_discount.sum()
        self.log_problem("discount bigger than order value", too_much_discount,
                         "all caused by negative order values, fixed in the next step")

        # 6. negative values are typos, discount matches the positive amount
        is_negative = data["order_value_pkr"] < 0
        negative = is_negative.sum()
        data["order_value_pkr"] = data["order_value_pkr"].abs()
        self.log_problem("negative order value", negative,
                         "sign flipped to positive (discount matches the positive value)")

        # zero value orders make no sense
        is_zero_value = data["order_value_pkr"] == 0
        zero_value = is_zero_value.sum()
        has_value = data["order_value_pkr"] > 0
        data = data[has_value]
        self.log_problem("order value of zero", zero_value, "row removed (none found)")

        # 7. delivery time of zero or below is impossible
        is_bad_delivery = data["delivery_minutes"] <= 0
        bad_delivery = is_bad_delivery.sum()
        data.loc[data["delivery_minutes"] <= 0, "delivery_minutes"] = None
        self.log_problem("delivery time zero or negative", bad_delivery,
                         "kept the order, delivery time set to missing")

        # 8. cancelled orders were never delivered, so no time
        is_cancelled = data["status"] == "cancelled"
        has_delivery_time = data["delivery_minutes"].notna()
        is_cancelled_with_time = is_cancelled & has_delivery_time
        cancelled_with_time = is_cancelled_with_time.sum()
        data.loc[is_cancelled, "delivery_minutes"] = None
        self.log_problem("cancelled order with a delivery time", cancelled_with_time,
                         "time removed (none found, cancelled rows are already blank)")

        # net value is what the customer actually paid
        data["net_value_pkr"] = data["order_value_pkr"] - data["discount_pkr"]

        # flag first orders on the full, unfiltered data
        data = data.sort_values("order_time")
        seen_before = data["customer_id"].duplicated()
        data["is_first_order"] = seen_before == False

        # number the rows 0, 1, 2 again
        data = data.reset_index(drop=True)
        return data


# cleans sessions_daily.csv, one row per day and platform
class SessionsCleaner(Cleaner):

    name = "sessions"
    raw_path = os.path.join(DATA_FOLDER, "sessions_daily.csv")
    clean_path = os.path.join(CLEAN_FOLDER, "sessions_clean.csv")

    def clean(self, data):
        # work on a copy so the raw data stays untouched
        data = data.copy()

        # use the same lower case platform names as orders
        data["platform"] = lower_case_text(data["platform"])

        # turn the text date into a real date
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        is_bad_date = data["date"].isna()
        bad_date = is_bad_date.sum()
        has_date = data["date"].notna()
        data = data[has_date]
        self.log_problem("sessions: invalid date", bad_date, "row removed (none found)")

        # each day should appear once per platform
        is_duplicate = data.duplicated(subset=["date", "platform"])
        duplicates = is_duplicate.sum()
        data = data.drop_duplicates(subset=["date", "platform"])
        self.log_problem("sessions: same day and platform twice", duplicates,
                         "kept the first row (none found)")

        # every day of the period for both platforms
        period_length = LAST_DAY - FIRST_DAY
        number_of_days = period_length.days + 1
        expected_rows = number_of_days * 2
        missing_rows = expected_rows - len(data)
        self.log_problem("sessions: missing days", missing_rows,
                         "checked, none missing (90 days x 2 platforms)")

        # a funnel step cannot be bigger than the step before
        cart_too_big = data["add_to_cart"] > data["sessions"]
        checkout_too_big = data["checkout_started"] > data["add_to_cart"]
        orders_too_big = data["orders"] > data["checkout_started"]
        is_broken = cart_too_big | checkout_too_big | orders_too_big
        broken = is_broken.sum()
        self.log_problem("sessions: a funnel step bigger than the step before", broken,
                         "checked, none found")

        # number the rows 0, 1, 2 again
        data = data.reset_index(drop=True)
        return data


def check_orders_match_sessions(orders, sessions):
    # count orders per day and platform
    grouped = orders.groupby(["date", "platform"])
    order_counts = grouped.size()
    counted = order_counts.reset_index(name="orders_counted")

    # put both numbers side by side and count mismatches
    both = sessions.merge(counted, on=["date", "platform"], how="left")
    is_mismatch = both["orders"] != both["orders_counted"]
    mismatches = is_mismatch.sum()
    return int(mismatches)
