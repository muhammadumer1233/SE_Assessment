import os

import plotly.express as px
import streamlit as st

from dashboards.ecommerce import metrics
from dashboards.ecommerce.paths import CLEAN_FOLDER
from dashboards.ecommerce.sources import OrdersSource, SessionsSource
from framework.dashboard import Dashboard

# the day the app-install campaign started
CAMPAIGN_START = "2026-10-15"

# fixed colours, blue first series, orange second
PLATFORM_COLOURS = {"app": "#257de0", "web": "#f47230"}
CUSTOMER_COLOURS = {"new": "#257de0", "returning": "#f47230"}
RATE_COLOURS = {"Return rate": "#257de0", "Cancel rate": "#f47230"}
SINGLE_COLOUR = "#257de0"

# readable names for how customers were won
SOURCE_NAMES = {
    "app_install_campaign": "App install campaign",
    "facebook_ads": "Facebook ads",
    "google_ads": "Google ads",
    "organic": "Organic",
    "referral": "Referral",
}

# the kpi tiles, in the order shown
TILE_NAMES = ["orders", "revenue", "aov", "conversion", "new_customers"]


def format_tile(name, value):
    # revenue is too long for a tile, so show millions
    if name == "revenue":
        millions = value / 1000000
        return format(millions, ",.1f") + "M"
    elif name == "conversion":
        # rates as a percent with two decimals
        return format(value, ".2%")
    else:
        # whole numbers with thousands separators
        return format(value, ",.0f")


class EcommerceDashboard(Dashboard):
    title = "E-commerce dashboard: Lahore"

    # the log saved by clean_data.py
    cleaning_log_path = os.path.join(CLEAN_FOLDER, "cleaning_log.csv")

    def setup(self):
        # 1. data sources
        self.add_source(OrdersSource())
        self.add_source(SessionsSource())

        # 2. metrics, with name, function, dataset and label
        self.metrics.add("orders", metrics.count_orders, "orders", "Orders")
        self.metrics.add("revenue", metrics.total_revenue, "orders", "Revenue (PKR)")
        self.metrics.add("aov", metrics.average_order_value, "orders", "Average order value (PKR)")
        self.metrics.add("conversion", metrics.conversion_rate, "sessions", "Conversion rate")
        self.metrics.add("new_customers", metrics.new_customer_count, "orders", "New customers")
        self.metrics.add("daily_orders", metrics.daily_orders_and_revenue, "orders", "Daily orders and revenue")
        self.metrics.add("funnel", metrics.funnel_by_platform, "sessions", "Conversion funnel by platform")
        self.metrics.add("daily_conversion", metrics.daily_conversion, "sessions", "Daily conversion rate")
        self.metrics.add("new_vs_returning", metrics.new_vs_returning_by_week, "orders", "New and returning customers")
        self.metrics.add("returns_by_payment", metrics.returns_and_cancellations_by_payment, "orders",
                         "Returns and cancellations by payment method")
        self.metrics.add("delivery_by_area", metrics.delivery_time_by_area, "orders", "Delivery time by area")
        self.metrics.add("repeat_by_source", metrics.repeat_rate_by_source, "orders", "Repeat rate by source")

        # 3. filters shown in the sidebar
        self.filters.add_date_range("date", "Date range")
        self.filters.add_choice("platform", "Platform")
        self.filters.add_choice("area", "Area")

        # 4. who can see what
        self.access.add_role("Head office")

        # area manager sees only gulberg rows
        gulberg_only = {"area": ["Gulberg"]}
        self.access.add_role("Gulberg area manager", row_limits=gulberg_only)

        # marketing analyst sees no money or delivery metrics
        analyst_metrics = [
            "orders", "conversion", "new_customers", "daily_orders",
            "funnel", "daily_conversion", "new_vs_returning", "repeat_by_source",
        ]
        self.access.add_role("Marketing analyst", metrics=analyst_metrics)

    # small drawing helpers

    def mark_campaign(self, figure):
        # dashed line on the day the campaign started
        line_style = {"dash": "dash", "width": 1, "color": "#666666"}
        figure.add_shape(type="line", x0=CAMPAIGN_START, x1=CAMPAIGN_START, y0=0, y1=1,
                         yref="paper", line=line_style)

        # small label at the top of the line
        label_font = {"size": 11, "color": "#666666"}
        figure.add_annotation(x=CAMPAIGN_START, y=1, yref="paper", text="App campaign starts",
                              showarrow=False, xanchor="left", yanchor="bottom",
                              font=label_font)

    def style(self, figure, y_title, percent=False):
        # the same quiet look for every chart
        chart_margin = {"t": 40, "b": 10}
        legend_style = {"orientation": "h", "y": 1.12, "title": None}
        figure.update_layout(template="plotly_white", height=340, margin=chart_margin,
                             legend=legend_style,
                             yaxis_title=y_title, xaxis_title=None, hovermode="x unified",
                             barcornerradius=4)

        # thicker lines on line charts only
        line_charts_only = {"type": "scatter"}
        line_width = {"width": 2}
        figure.update_traces(selector=line_charts_only, line=line_width)

        # show the y axis as percentages when asked
        if percent:
            figure.update_yaxes(tickformat=".0%")
        return figure

    def show_table(self, table):
        # the chart's numbers underneath, for people who prefer tables
        with st.expander("Show table"):
            st.dataframe(table, hide_index=True)

    # drawing the page itself

    def layout(self, data, role, selections):
        orders = data["orders"]
        sessions = data["sessions"]

        intro = ("Revenue is what customers paid on delivered orders (value minus discount). "
                 + "Returned and cancelled orders earn nothing. The dashed line marks the start "
                 + "of the app-install campaign on 15 Oct.")
        st.caption(intro)

        # stop early when the filters leave nothing
        if len(orders) == 0:
            st.warning("No orders match these filters.")
            return

        self.draw_kpis(data, role)
        self.draw_daily(data, role)
        self.draw_funnel(data, role, selections)
        self.draw_customers_and_payments(data, role)
        self.draw_repeat_customers(data, role)
        self.draw_delivery(data, role)

    def draw_kpis(self, data, role):
        # collect the tiles this role may see
        allowed_names = []
        allowed_values = []
        for name in TILE_NAMES:
            # without visit data, 0% conversion would mislead
            if name == "conversion" and len(data["sessions"]) == 0:
                continue

            value = self.metric(name, data, role)
            if value is not None:
                allowed_names.append(name)
                allowed_values.append(value)

        # one column per tile
        columns = st.columns(len(allowed_names))
        for position in range(len(allowed_names)):
            name = allowed_names[position]
            value = allowed_values[position]
            column = columns[position]

            # conversion always covers all areas, so say so
            help_text = None
            if name == "conversion":
                help_text = "Orders / visits. Visits are not split by area, so this ignores the area filter."

            text = format_tile(name, value)
            label = self.metrics.label(name)
            column.metric(label, text, help=help_text)

    def draw_daily(self, data, role):
        daily = self.metric("daily_orders", data, role)
        if daily is None:
            return

        left, right = st.columns(2)

        # orders per day
        with left:
            st.subheader("Daily orders")
            figure = px.line(daily, x="date", y="orders", color="platform",
                             color_discrete_map=PLATFORM_COLOURS)
            self.mark_campaign(figure)
            styled_figure = self.style(figure, "Orders")
            st.plotly_chart(styled_figure, width="stretch")

        # revenue per day, only for roles that may see revenue
        with right:
            if self.access.can_see_metric(role, "revenue"):
                st.subheader("Daily revenue (PKR)")
                figure = px.line(daily, x="date", y="revenue", color="platform",
                                 color_discrete_map=PLATFORM_COLOURS)
                self.mark_campaign(figure)
                styled_figure = self.style(figure, "PKR")
                st.plotly_chart(styled_figure, width="stretch")
            else:
                # hide revenue from the table too
                daily = daily.drop(columns="revenue")

        self.show_table(daily)

    def draw_funnel(self, data, role, selections):
        funnel = self.metric("funnel", data, role)
        if funnel is None:
            return

        st.subheader("Conversion funnel by platform")

        # visits have no area, so explain the area filter
        chosen_areas = []
        if "area" in selections:
            chosen_areas = selections["area"]
        if len(chosen_areas) > 0:
            st.info("Visit data is not split by area, so the funnel shows all areas.")

        if len(data["sessions"]) == 0:
            st.info("Visit data is not available for your role.")
            return

        left, right = st.columns(2)

        with left:
            # leave out the first step, it is always 100%
            is_later_step = funnel["step"] != "sessions"
            later_steps = funnel[is_later_step]
            later_steps = later_steps.copy()

            # readable names for the steps
            step_names = {
                "add_to_cart": "Added to cart",
                "checkout_started": "Started checkout",
                "orders": "Placed order",
            }
            later_steps["step"] = later_steps["step"].replace(step_names)

            # share of visits reaching each step
            visits_format = {"visits": ":,"}
            figure = px.bar(later_steps, x="step", y="share_of_sessions", color="platform",
                            barmode="group", color_discrete_map=PLATFORM_COLOURS,
                            hover_data=visits_format)
            figure.update_layout(bargap=0.3, bargroupgap=0.1)
            styled_figure = self.style(figure, "Share of visits", percent=True)
            st.plotly_chart(styled_figure, width="stretch")
            self.show_table(funnel)

        # conversion rate over time
        with right:
            daily = self.metric("daily_conversion", data, role)
            figure = px.line(daily, x="date", y="conversion_rate", color="platform",
                             color_discrete_map=PLATFORM_COLOURS)
            self.mark_campaign(figure)
            styled_figure = self.style(figure, "Visits that ordered", percent=True)
            st.plotly_chart(styled_figure, width="stretch")
            self.show_table(daily)

    def draw_customers_and_payments(self, data, role):
        left, right = st.columns(2)

        with left:
            weekly = self.metric("new_vs_returning", data, role)
            if weekly is not None:
                st.subheader("New and returning customers per week")
                figure = px.bar(weekly, x="week", y="customers", color="customer_type",
                                color_discrete_map=CUSTOMER_COLOURS)

                # white gaps between the stacked parts
                figure.update_traces(marker_line_color="white", marker_line_width=2)
                self.mark_campaign(figure)
                styled_figure = self.style(figure, "Customers")
                st.plotly_chart(styled_figure, width="stretch")

                note = ("Weeks start on Monday. Data begins on 1 Sep, so some early "
                        + "'new' customers may have ordered before.")
                st.caption(note)
                self.show_table(weekly)

        with right:
            payments = self.metric("returns_by_payment", data, role)
            if payments is not None:
                st.subheader("Returns and cancellations by payment method")

                # turn the two rate columns into rows
                long_table = payments.melt(id_vars="payment_method",
                                           value_vars=["return_rate", "cancel_rate"],
                                           var_name="measure", value_name="rate")
                measure_names = {"return_rate": "Return rate", "cancel_rate": "Cancel rate"}
                long_table["measure"] = long_table["measure"].replace(measure_names)

                figure = px.bar(long_table, x="payment_method", y="rate", color="measure",
                                barmode="group", color_discrete_map=RATE_COLOURS)
                figure.update_layout(bargap=0.3, bargroupgap=0.1, hovermode="closest")
                styled_figure = self.style(figure, "Rate", percent=True)
                st.plotly_chart(styled_figure, width="stretch")

                note = ("Return rate = returned / orders that reached the customer. "
                        + "Cancel rate = cancelled / all orders.")
                st.caption(note)
                self.show_table(payments)

    def draw_repeat_customers(self, data, role):
        repeat = self.metric("repeat_by_source", data, role)
        if repeat is None:
            return

        st.subheader("Do new customers order again?")

        # no customer has 30 days of data yet
        if len(repeat) == 0:
            st.info("Pick a date range that ends at least 30 days after 15 Oct.")
            return

        # readable source names, e.g. App install campaign
        chart_table = repeat.copy()
        chart_table["acquisition_source"] = chart_table["acquisition_source"].replace(SOURCE_NAMES)

        # one bar per source, highest repeat rate first
        hover_details = {"new_customers": ":,", "repeat_customers": ":,"}
        figure = px.bar(chart_table, x="acquisition_source", y="repeat_rate",
                        hover_data=hover_details, color_discrete_sequence=[SINGLE_COLOUR],
                        text_auto=".0%")
        self.style(figure, "Ordered again within 30 days", percent=True)
        figure.update_layout(bargap=0.4, hovermode="closest")

        # print each rate above its bar, the bars look alike
        figure.update_traces(textposition="outside", cliponaxis=False)
        st.plotly_chart(figure, width="stretch")

        note = ("Customers won between 15 Oct and 30 days before the last date shown, "
                + "so every source is compared over the same weeks. "
                + "With a platform filter, reorders on the other platform are not counted.")
        st.caption(note)
        self.show_table(repeat)

    def draw_delivery(self, data, role):
        delivery = self.metric("delivery_by_area", data, role)
        if delivery is None:
            return
        if len(delivery) == 0:
            return

        st.subheader("Delivery time by area")

        # plotly draws upward, so the slowest area is on top
        sorted_delivery = delivery.sort_values("median_minutes")
        hover_details = {"p90_minutes": True, "orders": ":,"}
        figure = px.bar(sorted_delivery, x="median_minutes", y="area",
                        orientation="h", hover_data=hover_details,
                        color_discrete_sequence=[SINGLE_COLOUR])
        self.style(figure, None)

        # grow the chart with the number of areas
        chart_height = 120 + 28 * len(delivery)
        figure.update_layout(height=chart_height, bargap=0.3,
                             xaxis_title="Median minutes", yaxis_title=None, hovermode="closest")
        st.plotly_chart(figure, width="stretch")

        note = ("Median delivery time of delivered and returned orders. "
                + "Hover for the 90th percentile (9 in 10 orders arrive within it).")
        st.caption(note)
        self.show_table(delivery)
