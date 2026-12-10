import pandas as pd
import pytest

from dashboards.ecommerce import metrics



def make_orders():
    # five orders from three customers
    orders = pd.DataFrame({
        "order_id": ["O1", "O2", "O3", "O4", "O5"],
        "customer_id": ["C1", "C1", "C2", "C3", "C3"],
        "date": pd.to_datetime(["2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", "2026-10-03"]),
        "platform": ["app", "web", "app", "web", "app"],
        "area": ["Gulberg", "Gulberg", "Cantt", "Cantt", "Cantt"],
        "payment_method": ["COD", "COD", "card", "COD", "card"],
        "status": ["delivered", "returned", "delivered", "cancelled", "delivered"],
        "order_value_pkr": [1000, 2000, 3000, 4000, 500],
        "discount_pkr": [0, 0, 500, 0, 100],
        "net_value_pkr": [1000, 2000, 2500, 4000, 400],
        "delivery_minutes": [40, 50, 60, None, 30],
        "is_first_order": [True, False, True, True, False],
    })
    return orders


def make_sessions():
    # two app days and one web day
    sessions = pd.DataFrame({
        "date": pd.to_datetime(["2026-10-01", "2026-10-02", "2026-10-01"]),
        "platform": ["app", "app", "web"],
        "sessions": [100, 300, 1000],
        "add_to_cart": [20, 40, 100],
        "checkout_started": [10, 20, 50],
        "orders": [5, 15, 20],
    })
    return sessions


def first_row_where(table, column, value):
    # the first row whose column equals the value
    matches = table[table[column] == value]
    return matches.iloc[0]




def test_count_orders_includes_every_status():
    # delivered, returned and cancelled orders all count
    count = metrics.count_orders(make_orders())
    assert count == 5


def test_revenue_counts_only_delivered_orders():
    # delivered net values 1000, 2500 and 400 only
    revenue = metrics.total_revenue(make_orders())
    assert revenue == 3900


def test_average_order_value():
    # 3900 revenue over 3 delivered orders
    average = metrics.average_order_value(make_orders())
    assert average == 1300


def test_average_order_value_with_no_orders_is_zero():
    #  empty filter result 
    all_orders = make_orders()
    empty = all_orders.iloc[0:0]
    average = metrics.average_order_value(empty)
    assert average == 0


# conversion rate and funnel


def test_conversion_rate_uses_totals_not_daily_average():
    # 40 orders over 1400 sessions not the 4% daily average
    rate = metrics.conversion_rate(make_sessions())
    assert rate == pytest.approx(40 / 1400)


def test_daily_conversion():
    daily = metrics.daily_conversion(make_sessions())

    # app on the first day 5 orders from 100 sessions
    is_day_one = daily["date"] == "2026-10-01"
    is_app = daily["platform"] == "app"
    app_day_one = daily[is_day_one & is_app].iloc[0]
    assert app_day_one["conversion_rate"] == pytest.approx(0.05)

    # web on the first day 20 orders from 1000 sessions
    is_web = daily["platform"] == "web"
    web_day_one = daily[is_day_one & is_web].iloc[0]
    assert web_day_one["conversion_rate"] == pytest.approx(0.02)

    # one row for each day and platform
    assert len(daily) == 3


def test_funnel_by_platform():
    funnel = metrics.funnel_by_platform(make_sessions())

    # pick out the app checkout row
    is_app = funnel["platform"] == "app"
    is_checkout = funnel["step"] == "checkout_started"
    app_checkout = funnel[is_app & is_checkout]

    # app has 30 checkouts out of 400 sessions
    assert app_checkout["visits"].iloc[0] == 30
    assert app_checkout["share_of_sessions"].iloc[0] == pytest.approx(30 / 400)

    # 2 platforms times 4 steps
    assert len(funnel) == 8


# returns and cancellations


def test_return_and_cancel_rate_by_payment_method():
    table = metrics.returns_and_cancellations_by_payment(make_orders())
    cod = first_row_where(table, "payment_method", "COD")
    card = first_row_where(table, "payment_method", "card")

    # cod has 3 orders, one each delivered, returned, cancelled
    assert cod["orders"] == 3
    # returns counted only among orders that reached customers
    assert cod["return_rate"] == pytest.approx(0.5)
    # cancellations counted among all orders
    assert cod["cancel_rate"] == pytest.approx(1 / 3)

    # card has 2 delivered orders and nothing else
    assert card["return_rate"] == 0
    assert card["cancel_rate"] == 0


# new and returning customers


def test_new_customer_count():
    # three customers placed their first order
    count = metrics.new_customer_count(make_orders())
    assert count == 3


def test_new_vs_returning_counts_customers_not_orders():
    weekly = metrics.new_vs_returning_by_week(make_orders())

    # all orders fall in the week of monday 28 sep
    weeks = list(weekly["week"].unique())
    assert weeks == [pd.Timestamp("2026-09-28")]

    new_row = first_row_where(weekly, "customer_type", "new")
    returning_row = first_row_where(weekly, "customer_type", "returning")

    # new are C1, C2, C3 returning are C1 and C3
    assert new_row["customers"] == 3
    assert returning_row["customers"] == 2


# delivery time and daily totals


def test_delivery_time_by_area_skips_missing_times():
    table = metrics.delivery_time_by_area(make_orders())
    cantt = first_row_where(table, "area", "Cantt")

    # cantt has times 60 and 30, cancelled order left out
    assert cantt["orders"] == 2
    assert cantt["median_minutes"] == 45

    # gulberg has times 40 and 50, median also 45
    assert set(table["area"]) == {"Gulberg", "Cantt"}


def test_daily_orders_and_revenue():
    daily = metrics.daily_orders_and_revenue(make_orders())

    # app orders on the first day
    is_day_one = daily["date"] == "2026-10-01"
    is_app = daily["platform"] == "app"
    app_day_one = daily[is_day_one & is_app].iloc[0]

    # web orders on the second day
    is_day_two = daily["date"] == "2026-10-02"
    is_web = daily["platform"] == "web"
    web_day_two = daily[is_day_two & is_web].iloc[0]

    assert app_day_one["orders"] == 1
    assert app_day_one["revenue"] == 1000

    # the cancelled web order counts but earns nothing
    assert web_day_two["orders"] == 1
    assert web_day_two["revenue"] == 0


# repeat rate by source, the metric added in question 4


def make_repeat_orders():
    # customers a and b from the campaign, the rest organic
    repeat_orders = pd.DataFrame({
        "customer_id": ["a", "a", "b", "c", "c", "d", "e", "e"],
        "date": pd.to_datetime(["2026-10-15", "2026-10-20", "2026-10-16", "2026-10-17",
                                "2026-11-25", "2026-11-29", "2026-10-01", "2026-10-05"]),
        "is_first_order": [True, False, True, True, False, True, True, False],
        "acquisition_source": ["app_install_campaign", "app_install_campaign",
                               "app_install_campaign", "organic", "organic",
                               "organic", "organic", "organic"],
    })
    return repeat_orders


def test_repeat_rate_by_source():
    table = metrics.repeat_rate_by_source(make_repeat_orders())
    campaign = first_row_where(table, "acquisition_source", "app_install_campaign")
    organic = first_row_where(table, "acquisition_source", "organic")

    # a came back after 5 days, b never did
    assert campaign["new_customers"] == 2
    assert campaign["repeat_customers"] == 1
    assert campaign["repeat_rate"] == pytest.approx(0.5)

    # c came back after 39 days, too late to count
    # d was won too late, e before 15 Oct
    assert organic["new_customers"] == 1
    assert organic["repeat_rate"] == 0

    # highest repeat rate comes first
    assert table["acquisition_source"].iloc[0] == "app_install_campaign"
