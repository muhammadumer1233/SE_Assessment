import pandas as pd

# each metric takes one table, returns a number or table
# revenue counts only delivered orders, value minus discount

# the steps of the funnel, in order
FUNNEL_STEPS = ["sessions", "add_to_cart", "checkout_started", "orders"]


def delivered_only(orders):
    # keep the orders the customer received and kept
    is_delivered = orders["status"] == "delivered"
    delivered = orders[is_delivered]
    return delivered


def safe_divide(top, bottom):
    # avoid a crash when nothing is left to divide by
    if bottom == 0:
        return 0.0

    top_number = float(top)
    bottom_number = float(bottom)
    result = top_number / bottom_number
    return result


def count_status(group, status):
    # how many orders in the group have this status
    has_status = group["status"] == status
    count = has_status.sum()
    return count


# single numbers for the kpi tiles


def count_orders(orders):
    return len(orders)


def total_revenue(orders):
    # add up what was paid on delivered orders
    delivered = delivered_only(orders)
    revenue_sum = delivered["net_value_pkr"].sum()
    return float(revenue_sum)


def average_order_value(orders):
    # revenue divided by the number of delivered orders
    delivered = delivered_only(orders)
    revenue_sum = delivered["net_value_pkr"].sum()
    delivered_count = len(delivered)
    return safe_divide(revenue_sum, delivered_count)


def conversion_rate(sessions):
    # share of visits that ended in an order
    total_orders = sessions["orders"].sum()
    total_sessions = sessions["sessions"].sum()
    return safe_divide(total_orders, total_sessions)


def new_customer_count(orders):
    # each first order belongs to one new customer
    first_orders = orders["is_first_order"].sum()
    return int(first_orders)


# tables for the charts


def daily_orders_and_revenue(orders):
    # count every order per day and platform
    order_groups = orders.groupby(["date", "platform"])
    order_counts = order_groups.size()
    daily = order_counts.reset_index(name="orders")

    # add up delivered revenue per day and platform
    delivered = delivered_only(orders)
    revenue_groups = delivered.groupby(["date", "platform"])
    revenue_sums = revenue_groups["net_value_pkr"].sum()
    revenue = revenue_sums.reset_index(name="revenue")

    # join both tables, days without revenue get 0
    daily = daily.merge(revenue, on=["date", "platform"], how="left")
    daily["revenue"] = daily["revenue"].fillna(0)
    return daily


def funnel_by_platform(sessions):
    # add up every funnel step for each platform
    platform_groups = sessions.groupby("platform")
    totals = platform_groups[FUNNEL_STEPS].sum()

    rows = []
    for platform in totals.index:
        platform_sessions = totals.loc[platform, "sessions"]
        for step in FUNNEL_STEPS:
            visits = totals.loc[platform, step]

            row = {}
            row["platform"] = platform
            row["step"] = step
            row["visits"] = int(visits)
            # share of all visits that reached this step
            row["share_of_sessions"] = safe_divide(visits, platform_sessions)
            rows.append(row)

    funnel = pd.DataFrame(rows)
    return funnel


def daily_conversion(sessions):
    # conversion rate for each day and platform
    daily = sessions[["date", "platform", "sessions", "orders"]].copy()
    daily["conversion_rate"] = daily["orders"] / daily["sessions"]
    return daily


def new_vs_returning_by_week(orders):
    data = orders.copy()

    # go back to the monday of each order's week
    days_since_monday = data["date"].dt.day_of_week
    days_to_subtract = pd.to_timedelta(days_since_monday, unit="D")
    data["week"] = data["date"] - days_to_subtract

    # a customer's first order ever counts as new
    data["customer_type"] = "returning"
    data.loc[data["is_first_order"], "customer_type"] = "new"

    # count different customers, not orders
    week_groups = data.groupby(["week", "customer_type"])
    customer_counts = week_groups["customer_id"].nunique()
    weekly = customer_counts.reset_index(name="customers")
    return weekly


def returns_and_cancellations_by_payment(orders):
    payment_methods = orders["payment_method"].unique()
    sorted_methods = sorted(payment_methods)

    rows = []
    for method in sorted_methods:
        is_this_method = orders["payment_method"] == method
        group = orders[is_this_method]

        returned = count_status(group, "returned")
        cancelled = count_status(group, "cancelled")
        delivered = count_status(group, "delivered")

        row = {}
        row["payment_method"] = method
        row["orders"] = len(group)
        # only orders that reached the customer can be returned
        reached_customer = delivered + returned
        row["return_rate"] = safe_divide(returned, reached_customer)
        # any order can be cancelled
        row["cancel_rate"] = safe_divide(cancelled, len(group))
        rows.append(row)

    table = pd.DataFrame(rows)
    return table


def delivery_time_by_area(orders):
    # only orders with a delivery time, cancelled ones have none
    has_time = orders["delivery_minutes"].notna()
    timed = orders[has_time]

    rows = []
    for area in timed["area"].unique():
        is_this_area = timed["area"] == area
        area_orders = timed[is_this_area]
        minutes = area_orders["delivery_minutes"]

        row = {}
        row["area"] = area
        row["orders"] = len(minutes)
        row["median_minutes"] = float(minutes.median())
        # 9 out of 10 orders arrive within this time
        row["p90_minutes"] = float(minutes.quantile(0.9))
        rows.append(row)

    # an empty table when nothing is left
    if len(rows) == 0:
        empty_table = pd.DataFrame(columns=["area", "orders", "median_minutes", "p90_minutes"])
        return empty_table

    # slowest areas first, rows numbered 0, 1, 2 again
    table = pd.DataFrame(rows)
    table = table.sort_values("median_minutes", ascending=False)
    table = table.reset_index(drop=True)
    return table


# a repeat customer orders again within this many days
REPEAT_WINDOW_DAYS = 30

# compare customers won in the same weeks, from campaign start
ACQUIRED_FROM = pd.Timestamp("2026-10-15")


def repeat_customer_ids(orders, first_orders):
    # put each customer's first order date on every order
    first_dates = first_orders[["customer_id", "date"]]
    first_dates = first_dates.rename(columns={"date": "first_date"})
    with_first_date = orders.merge(first_dates, on="customer_id")

    # days between each order and that customer's first order
    time_since_first = with_first_date["date"] - with_first_date["first_date"]
    days_since_first = time_since_first.dt.days

    # a later order inside the window makes a repeat customer
    is_later_order = with_first_date["is_first_order"] == False
    is_inside_window = days_since_first <= REPEAT_WINDOW_DAYS
    repeat_orders = with_first_date[is_later_order & is_inside_window]
    customer_ids = repeat_orders["customer_id"].unique()
    return customer_ids


def repeat_rate_by_source(orders):
    # first orders show when and how customers were won
    first_orders = orders[orders["is_first_order"]]

    # keep customers with a full window of data afterwards
    last_day = orders["date"].max()
    latest_first_order = last_day - pd.Timedelta(days=REPEAT_WINDOW_DAYS)
    won_after_start = first_orders["date"] >= ACQUIRED_FROM
    has_full_window = first_orders["date"] <= latest_first_order
    eligible = first_orders[won_after_start & has_full_window]

    came_back_ids = repeat_customer_ids(orders, first_orders)

    rows = []
    sources = eligible["acquisition_source"].unique()
    for source in sorted(sources):
        is_this_source = eligible["acquisition_source"] == source
        source_customers = eligible[is_this_source]
        came_back = source_customers["customer_id"].isin(came_back_ids)
        repeat_count = int(came_back.sum())

        row = {}
        row["acquisition_source"] = source
        row["new_customers"] = len(source_customers)
        row["repeat_customers"] = repeat_count
        row["repeat_rate"] = safe_divide(repeat_count, len(source_customers))
        rows.append(row)

    # an empty table when no customer has a full window
    if len(rows) == 0:
        empty_table = pd.DataFrame(columns=["acquisition_source", "new_customers",
                                            "repeat_customers", "repeat_rate"])
        return empty_table

    # highest repeat rate first, rows numbered 0, 1, 2 again
    table = pd.DataFrame(rows)
    table = table.sort_values("repeat_rate", ascending=False)
    table = table.reset_index(drop=True)
    return table
