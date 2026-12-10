import streamlit as st




@st.cache_resource
def load_dashboard(dashboard_name, _dashboard_class):
    # the name is  cache key
    dashboard = _dashboard_class()
    datasets = dashboard.load_data()
    return dashboard, datasets


def filter_options(datasets, column):
    values = set()
    for name in datasets:
        data = datasets[name]
        if column in data.columns:
            column_values = data[column].dropna()
            unique_values = column_values.unique()
            values.update(unique_values)

    sorted_values = sorted(values)
    return sorted_values


def date_limits(datasets, column):
    # first and last date across all datasets
    first_dates = []
    last_dates = []
    for name in datasets:
        data = datasets[name]
        if column in data.columns and len(data) > 0:
            first_dates.append(data[column].min())
            last_dates.append(data[column].max())

    # turn timestamps into plain dates 
    earliest = min(first_dates)
    latest = max(last_dates)
    first_day = earliest.date()
    last_day = latest.date()
    return first_day, last_day


def draw_date_filter(one_filter, datasets):
    first_day, last_day = date_limits(datasets, one_filter.column)
    picked = st.sidebar.date_input(one_filter.label, value=(first_day, last_day),
                                   min_value=first_day, max_value=last_day)

    # mid-pick there is only a start date, so use everything
    if len(picked) == 2:
        return picked
    else:
        full_range = (first_day, last_day)
        return full_range


def draw_choice_filter(one_filter, datasets):
    options = filter_options(datasets, one_filter.column)
    label = one_filter.label + " (empty = all)"
    picked = st.sidebar.multiselect(label, options)
    return picked


def draw_filters(dashboard, datasets):
    # one sidebar control per filter
    selections = {}
    for one_filter in dashboard.filters.filters:
        column = one_filter.column

        if one_filter.kind == "date_range":
            selections[column] = draw_date_filter(one_filter, datasets)
        elif one_filter.kind == "choice":
            selections[column] = draw_choice_filter(one_filter, datasets)

    return selections


def run_dashboard(dashboard_class):
    st.set_page_config(page_title=dashboard_class.title, layout="wide")
    dashboard, datasets = load_dashboard(dashboard_class.__name__, dashboard_class)
    st.title(dashboard.title)

    roles = []
    for role_name in dashboard.access.roles:
        roles.append(role_name)
    role = st.sidebar.selectbox("Viewing as (demo of access control)", roles)

    visible = dashboard.visible_data(datasets, role)
    st.sidebar.header("Filters")
    selections = draw_filters(dashboard, visible)
    filtered = dashboard.filtered_data(visible, selections)

    dashboard.layout(filtered, role, selections)

    # cleaning log
    with st.expander("Data cleaning log"):
        log_table = dashboard.cleaning_log()
        st.dataframe(log_table, hide_index=True)
