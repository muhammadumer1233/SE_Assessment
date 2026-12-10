import math
from datetime import date
from pathlib import Path
from statistics import median

from flask import Flask, abort, flash, redirect, render_template, request, url_for
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from create_db import get_engine
from validation import (
    CONDITIONS, DEFERRED_TERMS, GENDERS, ITEM_TYPES, MARITAL_STATUS, SIDES, save, validate,
)

# one database engine for the whole app
DATABASE_FILE = Path(__file__).parent / "nikahnama.db"
engine = get_engine(str(DATABASE_FILE))

app = Flask(__name__)
# needed for the saved message after a redirect
app.secret_key = "prototype-only-change-me"

# provinces and districts the form offers
ALLOWED = {"Punjab": ["Lahore", "Kasur", "Nankana Sahib", "Sheikhupura"]}

# full names for province codes
PROVINCE_NAMES = {
    "KP": "Khyber Pakhtunkhwa",
    "ICT": "Islamabad Capital Territory",
    "GB": "Gilgit-Baltistan",
    "AJK": "Azad Jammu & Kashmir",
}

# the form sends item rows as one list per column
ITEM_COLUMNS = ["item_type", "item_description", "item_value", "item_gold_tola", "item_property_details"]

# records per page
PAGE_SIZE = 25


class DefaultValues(dict):
    # starting values for an empty form
    # getlist returns no item rows

    def getlist(self, key):
        return []


def to_int(value):
    # whole number or None
    if not value:
        return None
    if not str(value).isdigit():
        return None
    return int(value)


def rows_to_dicts(result):
    # rows to plain dicts for json
    dicts = []
    for row in result:
        dicts.append(dict(row._mapping))
    return dicts


# lookups for the location dropdowns


def provinces(connection):
    # allowed provinces that have districts
    query = text("SELECT DISTINCT province FROM district")
    provinces_in_database = set()
    for row in connection.execute(query):
        provinces_in_database.add(row[0])

    # each entry is (code, display name)
    province_list = []
    for province in ALLOWED:
        if province in provinces_in_database:
            display_name = PROVINCE_NAMES.get(province, province)
            province_list.append((province, display_name))
    return province_list


def districts(connection, province):
    allowed_names = ALLOWED.get(province, [])

    query = text("SELECT id, name FROM district WHERE province = :province ORDER BY name")
    district_list = []
    for row in connection.execute(query, {"province": province}):
        if row.name in allowed_names:
            district_list.append(dict(row._mapping))
    return district_list


def default_location(connection):
    # preselect province and district when there is only one
    province_list = provinces(connection)
    if len(province_list) != 1:
        return {}

    only_province = province_list[0][0]
    location = {"province": only_province}

    district_list = districts(connection, only_province)
    if len(district_list) == 1:
        location["district_id"] = str(district_list[0]["id"])
    return location


def union_councils(connection, district_id):
    query = text("SELECT id, name, uc_code FROM union_council WHERE district_id = :district_id ORDER BY name")
    result = connection.execute(query, {"district_id": district_id})
    return rows_to_dicts(result)


def registrars(connection, union_council_id):
    query = text("""
        SELECT id, full_name, license_no
        FROM registrar
        WHERE union_council_id = :union_council_id
        ORDER BY full_name
    """)
    result = connection.execute(query, {"union_council_id": union_council_id})
    return rows_to_dicts(result)


# json routes for the dropdowns


@app.get("/api/districts")
def api_districts():
    province = request.args.get("province", "")
    with engine.connect() as connection:
        return districts(connection, province)


@app.get("/api/union_councils")
def api_union_councils():
    district_id = to_int(request.args.get("district_id"))
    with engine.connect() as connection:
        return union_councils(connection, district_id)


@app.get("/api/registrars")
def api_registrars():
    union_council_id = to_int(request.args.get("union_council_id"))
    with engine.connect() as connection:
        return registrars(connection, union_council_id)


def read_item_rows(values):
    # rebuild typed item rows after an error
    if not hasattr(values, "getlist"):
        return []

    columns = []
    for column_name in ITEM_COLUMNS:
        columns.append(values.getlist(column_name))

    # use the length of the shortest column
    row_count = len(columns[0])
    for column_values in columns:
        if len(column_values) < row_count:
            row_count = len(column_values)

    rows = []
    for row_index in range(row_count):
        row = {}
        for column_position in range(len(ITEM_COLUMNS)):
            column_name = ITEM_COLUMNS[column_position]
            row[column_name] = columns[column_position][row_index]
        rows.append(row)
    return rows


def render_form(values, errors, status=200):
    # refill dropdowns so the clerk's choices stay
    with engine.connect() as connection:
        province_list = provinces(connection)

        district_list = []
        if values.get("province"):
            district_list = districts(connection, values.get("province", ""))

        union_council_list = []
        district_id = to_int(values.get("district_id"))
        if district_id:
            union_council_list = union_councils(connection, district_id)

        registrar_list = []
        union_council_id = to_int(values.get("union_council_id"))
        if union_council_id:
            registrar_list = registrars(connection, union_council_id)

    # start with one empty item row
    items = read_item_rows(values)
    if len(items) == 0:
        empty_row = {}
        for column_name in ITEM_COLUMNS:
            empty_row[column_name] = ""
        items = [empty_row]

    page = render_template(
        "form.html",
        v=values,
        errors=errors,
        items=items,
        provinces=province_list,
        districts=district_list,
        ucs=union_council_list,
        registrars=registrar_list,
        today=date.today().isoformat(),
        MARITAL_STATUS=MARITAL_STATUS,
        DEFERRED_TERMS=DEFERRED_TERMS,
        ITEM_TYPES=ITEM_TYPES,
        SIDES=SIDES,
        GENDERS=GENDERS,
        CONDITIONS=CONDITIONS,
    )
    return page, status


@app.context_processor
def nav_counts():
    # record count shown in the sidebar
    with engine.connect() as connection:
        total_records = connection.execute(text("SELECT count(*) FROM nikahnama")).scalar()
    return {"nav_total": total_records}


def escape_for_like(search_text):
    # escape special LIKE characters
    escaped = search_text.replace("\\", "\\\\")
    escaped = escaped.replace("%", "\\%")
    escaped = escaped.replace("_", "\\_")
    return escaped


@app.get("/")
def index():
    search_text = request.args.get("q", "").strip()

    # page number, at least 1
    page = to_int(request.args.get("page"))
    if not page:
        page = 1
    page = max(1, page)

    where_clause = ""
    params = {}
    if search_text:
        # match reg no, names or union council
        params["q"] = "%" + escape_for_like(search_text) + "%"
        where_clause = r"""WHERE n.registration_no LIKE :q ESCAPE '\' OR b.full_name LIKE :q ESCAPE '\'
                    OR g.full_name LIKE :q ESCAPE '\' OR uc.name LIKE :q ESCAPE '\'"""

        # match cnics too, with or without dashes
        digits = ""
        for character in search_text:
            if character.isdigit():
                digits = digits + character
        if len(digits) >= 4:
            where_clause = where_clause + " OR b.cnic LIKE :c OR g.cnic LIKE :c"
            params["c"] = "%" + digits + "%"

    # shared by the count and page queries
    from_clause = """FROM nikahnama n
               JOIN person b ON b.id = n.bride_id
               JOIN person g ON g.id = n.groom_id
               JOIN union_council uc ON uc.id = n.union_council_id
               LEFT JOIN mahr m ON m.nikahnama_id = n.id """ + where_clause

    with engine.connect() as connection:
        count_query = text("SELECT count(*) " + from_clause)
        matched = connection.execute(count_query, params).scalar()

        # pages rounded up, at least 1
        pages = math.ceil(matched / PAGE_SIZE)
        pages = max(1, pages)
        page = min(page, pages)

        rows_query = text("""
            SELECT n.id, n.registration_no, b.full_name AS bride, g.full_name AS groom,
                   n.marriage_date, n.registration_date, uc.name AS uc, uc.uc_code, m.total_amount
            """ + from_clause + """
            ORDER BY n.marriage_date DESC, n.id DESC
            LIMIT :lim OFFSET :off
        """)
        page_params = dict(params)
        page_params["lim"] = PAGE_SIZE
        page_params["off"] = (page - 1) * PAGE_SIZE
        rows = connection.execute(rows_query, page_params).all()

    return render_template("list.html", rows=rows, matched=matched, q=search_text, page=page, pages=pages)


# report, median mahr and deferred share by district and year


def nice_ticks(top, count=4):
    # round axis steps from 0 to top
    if top <= 0:
        return [0, 1]

    rough_step = top / count

    # power of 10 matching the step size, e.g. 37000 gives 10000
    digit_count = len(str(int(rough_step)))
    magnitude = 10 ** (digit_count - 1)

    # smallest round step that is big enough
    step = None
    for multiplier in [1, 2, 2.5, 5, 10]:
        if multiplier * magnitude >= rough_step:
            step = multiplier * magnitude
            break

    ticks = []
    tick = 0
    while tick < top + step / 2:
        ticks.append(tick)
        tick = tick + step
    return ticks


def bar_path(x, y, bar_width, radius, baseline_y):
    # svg bar with rounded top corners
    parts = [
        "M" + format(x, ".1f") + "," + format(baseline_y, ".1f"),
        "V" + format(y + radius, ".1f"),
        "Q" + format(x, ".1f") + "," + format(y, ".1f") + " " + format(x + radius, ".1f") + "," + format(y, ".1f"),
        "H" + format(x + bar_width - radius, ".1f"),
        "Q" + format(x + bar_width, ".1f") + "," + format(y, ".1f") + " "
        + format(x + bar_width, ".1f") + "," + format(y + radius, ".1f"),
        "V" + format(baseline_y, ".1f"),
        "Z",
    ]
    return " ".join(parts)


def bar_chart(points, format_value, top=None, width=520, height=220):
    # positions for a bar chart drawn as svg
    left_margin = 56
    right_margin = 8
    top_margin = 12
    bottom_margin = 40
    plot_width = width - left_margin - right_margin
    plot_height = height - top_margin - bottom_margin
    baseline_y = top_margin + plot_height

    # axis top is given, or the biggest value
    if top is None:
        top = 0
        for point in points:
            if point["value"] > top:
                top = point["value"]
    ticks = nice_ticks(top)
    axis_max = ticks[-1]
    if not axis_max:
        axis_max = 1

    # equal slots, each bar about half its slot
    slot_width = plot_width / max(1, len(points))
    bar_width = min(44, slot_width * 0.56)

    bars = []
    for index in range(len(points)):
        point = points[index]

        # bar height, at least 2 so zero still shows
        bar_height = max(2, point["value"] / axis_max * plot_height)
        x = left_margin + index * slot_width + (slot_width - bar_width) / 2
        y = baseline_y - bar_height
        radius = min(4, bar_width / 2, bar_height)

        bar = dict(point)
        bar["path"] = bar_path(x, y, bar_width, radius, baseline_y)
        bar["cx"] = x + bar_width / 2
        bar["slot_x"] = left_margin + index * slot_width
        bar["slot_w"] = slot_width
        bar["label_value"] = format_value(point["value"])
        bars.append(bar)

    # grid lines with labels
    grid = []
    for tick in ticks:
        grid_y = baseline_y - tick / axis_max * plot_height
        grid.append({"y": grid_y, "label": format_value(tick)})

    chart = {
        "w": width,
        "h": height,
        "bars": bars,
        "grid": grid,
        "base_y": baseline_y,
        "top": top_margin,
        "plot_h": plot_height,
        "left": left_margin,
        "right": width - right_margin,
    }
    return chart


def short_pkr(value):
    # short labels like Rs 1.5M or Rs 250K
    if value >= 1000000:
        label = "Rs " + format(value / 1000000, ".1f") + "M"
        return label.replace(".0M", "M")
    if value >= 1000:
        return "Rs " + format(value / 1000, ".0f") + "K"
    return "Rs " + format(value, ".0f")


def percent_label(value):
    # e.g. 42.4 becomes 42%
    return format(value, ".0f") + "%"


def summarise(records):
    # count, median total and deferred share
    totals = []
    for record_row in records:
        totals.append(record_row["total"])

    sum_of_totals = 0
    sum_of_deferred = 0
    for record_row in records:
        sum_of_totals = sum_of_totals + record_row["total"]
        sum_of_deferred = sum_of_deferred + record_row["deferred"]

    median_total = 0
    if len(totals) > 0:
        median_total = median(totals)

    deferred_share = 0
    if sum_of_totals:
        deferred_share = sum_of_deferred / sum_of_totals

    return {"n": len(records), "median": median_total, "deferred_share": deferred_share}


def district_year_sort_key(group_item):
    # sort by district, then year
    district, province, year = group_item[0]
    return (district, year)


@app.get("/report")
def report():
    selected_district = to_int(request.args.get("district"))

    with engine.connect() as connection:
        # districts with records, for the filter
        district_query = text("""
            SELECT DISTINCT d.id, d.name, d.province
            FROM district d
            JOIN union_council uc ON uc.district_id = d.id
            JOIN nikahnama n ON n.union_council_id = uc.id
            ORDER BY d.name
        """)
        district_list = connection.execute(district_query).all()

        # one row per record with year and mahr amounts
        records_query = text("""
            SELECT d.id AS district_id, d.name AS district, d.province,
                   CAST(substr(n.marriage_date, 1, 4) AS INTEGER) AS year,
                   m.total_amount AS total, m.deferred_amount AS deferred
            FROM nikahnama n
            JOIN mahr m ON m.nikahnama_id = n.id
            JOIN union_council uc ON uc.id = n.union_council_id
            JOIN district d ON d.id = uc.district_id
            WHERE :sel IS NULL OR d.id = :sel
        """)
        records = connection.execute(records_query, {"sel": selected_district}).mappings().all()

    # group by district and year for the table
    by_district_and_year = {}
    for record_row in records:
        group_key = (record_row["district"], record_row["province"], record_row["year"])
        if group_key not in by_district_and_year:
            by_district_and_year[group_key] = []
        by_district_and_year[group_key].append(record_row)

    table = []
    sorted_groups = sorted(by_district_and_year.items(), key=district_year_sort_key)
    for group_key, group_records in sorted_groups:
        district, province, year = group_key
        table_row = {"district": district, "province": province, "year": year}
        table_row.update(summarise(group_records))
        table.append(table_row)

    # group by year for the charts
    by_year = {}
    for record_row in records:
        year = record_row["year"]
        if year not in by_year:
            by_year[year] = []
        by_year[year].append(record_row)

    years = []
    for year, year_records in sorted(by_year.items()):
        year_summary = {"year": year}
        year_summary.update(summarise(year_records))
        years.append(year_summary)

    # one bar per year
    median_points = []
    share_points = []
    for year_summary in years:
        median_points.append({"key": year_summary["year"], "value": year_summary["median"], "n": year_summary["n"]})
        share_percent = year_summary["deferred_share"] * 100
        share_points.append({"key": year_summary["year"], "value": share_percent, "n": year_summary["n"]})

    median_chart = bar_chart(median_points, short_pkr)
    share_chart = bar_chart(share_points, percent_label, top=100)

    return render_template(
        "report.html",
        table=table,
        overall=summarise(records),
        median_chart=median_chart,
        share_chart=share_chart,
        districts=district_list,
        sel=selected_district,
    )


# data entry form


@app.get("/new")
def new():
    # starting values for an empty form
    defaults = DefaultValues()
    defaults["registration_date"] = date.today().isoformat()
    defaults["groom_already_married"] = "no"
    defaults["w1_gender"] = "M"
    defaults["w2_gender"] = "M"
    defaults["w1_side"] = "bride"
    defaults["w2_side"] = "groom"

    # every clause starts as no
    for clause_no, condition_type, label in CONDITIONS:
        defaults["cond_" + str(clause_no) + "_granted"] = "no"

    with engine.connect() as connection:
        defaults.update(default_location(connection))
    return render_form(defaults, {})


@app.post("/new")
def create():
    # one transaction, all saved or nothing
    new_record_id = None
    with engine.begin() as connection:
        data, errors = validate(request.form, connection)
        if not errors:
            try:
                new_record_id = save(connection, data)
            except IntegrityError as error:
                # a database rule caught something the form missed
                errors = {"_form": "The database refused this record: " + str(error.orig)}

    # show the form again with the messages
    if errors:
        return render_form(request.form, errors, status=400)

    flash("Nikahnama " + data["registration_no"] + " saved.")
    return redirect(url_for("record", nid=new_record_id))


def get_person(connection, person_id):
    query = text("SELECT * FROM person WHERE id = :id")
    return connection.execute(query, {"id": person_id}).mappings().first()


@app.get("/record/<int:nid>")
def record(nid):
    with engine.connect() as connection:
        # nikahnama with its location and registrar
        nikahnama_query = text("""
            SELECT n.*, uc.name AS uc_name, uc.uc_code, d.name AS district, d.province,
                   r.full_name AS registrar_name, r.license_no
            FROM nikahnama n
            JOIN union_council uc ON uc.id = n.union_council_id
            JOIN district d ON d.id = uc.district_id
            JOIN registrar r ON r.id = n.registrar_id
            WHERE n.id = :id
        """)
        nikahnama = connection.execute(nikahnama_query, {"id": nid}).mappings().first()
        if nikahnama is None:
            abort(404)

        bride = get_person(connection, nikahnama["bride_id"])
        groom = get_person(connection, nikahnama["groom_id"])

        # witnesses in entry order
        parties_query = text("""
            SELECT p.*, np.role, np.side
            FROM nikahnama_party np
            JOIN person p ON p.id = np.person_id
            WHERE np.nikahnama_id = :id
            ORDER BY np.id
        """)
        parties = connection.execute(parties_query, {"id": nid}).mappings().all()

        mahr_query = text("SELECT * FROM mahr WHERE nikahnama_id = :id")
        mahr = connection.execute(mahr_query, {"id": nid}).mappings().first()

        # -1 matches nothing if there is no mahr
        mahr_id = -1
        if mahr:
            mahr_id = mahr["id"]
        items_query = text("SELECT * FROM mahr_item WHERE mahr_id = :m ORDER BY id")
        items = connection.execute(items_query, {"m": mahr_id}).mappings().all()

        conditions_query = text("SELECT * FROM nikahnama_condition WHERE nikahnama_id = :id ORDER BY clause_no")
        conditions = connection.execute(conditions_query, {"id": nid}).mappings().all()

    return render_template(
        "record.html",
        n=nikahnama,
        bride=bride,
        groom=groom,
        parties=parties,
        mahr=mahr,
        items=items,
        conds=conditions,
        MARITAL_STATUS=MARITAL_STATUS,
        DEFERRED_TERMS=DEFERRED_TERMS,
        ITEM_TYPES=ITEM_TYPES,
        SIDES=SIDES,
    )


@app.template_filter("pkr")
def pkr(amount):
    # e.g. 150000 becomes Rs 150,000
    if amount is None:
        return "—"
    label = "Rs " + format(float(amount), ",.2f")
    return label.replace(".00", "")


if __name__ == "__main__":
    app.run(debug=True, port=5001)
