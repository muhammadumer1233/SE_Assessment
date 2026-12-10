import re
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import text

# form choices, the saved key and the label the clerk sees
MARITAL_STATUS = {"never_married": "Never married", "widowed": "Widowed", "divorced": "Divorced"}
DEFERRED_TERMS = {"on_demand": "On demand", "on_divorce": "On divorce", "fixed_date": "Fixed date"}
ITEM_TYPES = {"cash": "Cash", "gold": "Gold", "property": "Property", "other": "Other"}
SIDES = {"bride": "Bride's side", "groom": "Groom's side"}
GENDERS = {"M": "Male", "F": "Female"}
YES_NO = {"yes", "no"}

# clauses 18 to 20 as (clause number, condition type, label)
CONDITIONS = [
    (18, "delegated_divorce", "Clause 18 – Husband has delegated the right of divorce to the wife"),
    (19, "curtailed_divorce", "Clause 19 – Husband's right of divorce is curtailed"),
    (20, "maintenance", "Clause 20 – A document about dower and maintenance was drawn up"),
]

# minimum age as (bride, groom), by province
# the 1929 act sets 16 and 18, sindh and ICT set 18 for both
MIN_AGE_DEFAULT = (16, 18)
MIN_AGE = {"Sindh": (18, 18), "ICT": (18, 18)}

# field names of each mahr item row
ITEM_COLUMNS = ["item_type", "item_description", "item_value", "item_gold_tola", "item_property_details"]


def age_on(date_of_birth, on_date):
    # full years, minus one if the birthday has not come yet
    age = on_date.year - date_of_birth.year

    birthday_not_reached = False
    if on_date.month < date_of_birth.month:
        birthday_not_reached = True
    elif on_date.month == date_of_birth.month and on_date.day < date_of_birth.day:
        birthday_not_reached = True

    if birthday_not_reached:
        age = age - 1
    return age


def format_amount(amount):
    # add thousands commas
    return format(amount, ",")


class Checker:
    # reads form fields and keeps one error per field

    def __init__(self, form):
        self.form = form
        self.errors = {}

    def raw(self, field_name):
        # trimmed value, or "" if missing
        value = self.form.get(field_name)
        if value is None:
            return ""
        return value.strip()

    def error(self, field_name, message):
        # keep only the first error for a field
        if field_name not in self.errors:
            self.errors[field_name] = message

    def text(self, field_name, label, required=True, max_len=150):
        value = self.raw(field_name)

        if value == "":
            if required:
                self.error(field_name, label + " is required.")
            return None

        if len(value) > max_len:
            self.error(field_name, label + " must be at most " + str(max_len) + " characters.")
        return value

    def cnic(self, field_name, label):
        value = self.raw(field_name)

        # remove dashes and spaces
        digits = re.sub(r"[-\s]", "", value)

        if value == "":
            self.error(field_name, label + " is required.")
        elif not re.fullmatch(r"\d{13}", digits):
            self.error(field_name, label + " must have exactly 13 digits, e.g. 35202-1234567-1.")
        return digits

    def date(self, field_name, label):
        value = self.raw(field_name)

        if value == "":
            self.error(field_name, label + " is required.")
            return None

        # dates come as yyyy-mm-dd
        try:
            parsed_date = date.fromisoformat(value)
        except ValueError:
            self.error(field_name, label + " is not a valid date.")
            return None

        if parsed_date.year < 1900:
            self.error(field_name, label + " is not a valid date.")
            return None
        return parsed_date

    def money(self, field_name, label, required=True, positive=False):
        # allow commas eg 1,50,000
        value = self.raw(field_name)
        value = value.replace(",", "")

        if value == "":
            if required:
                self.error(field_name, label + " is required.")
            return None

        # decimal keeps money exact
        try:
            amount = Decimal(value)
        except InvalidOperation:
            self.error(field_name, label + " must be a number.")
            return None

        # reject NaN and Infinity
        if not amount.is_finite():
            self.error(field_name, label + " must be a number.")
            return None

        if positive and amount <= 0:
            self.error(field_name, label + " must be more than 0.")
            return None

        if amount < 0:
            self.error(field_name, label + " cannot be negative.")
            return None

        # more than 2 decimal places gives an exponent below -2
        decimal_places_exponent = amount.as_tuple().exponent
        if decimal_places_exponent < -2:
            self.error(field_name, label + " can have at most 2 decimal places.")
            return None
        return amount

    def choice(self, field_name, label, options, required=True):
        value = self.raw(field_name)

        if value == "":
            if required:
                self.error(field_name, "Choose " + label.lower() + ".")
            return None

        if value not in options:
            self.error(field_name, label + " is not a valid choice.")
            return None
        return value

    def integer(self, field_name, label):
        value = self.raw(field_name)

        if value == "":
            self.error(field_name, "Choose " + label.lower() + ".")
            return None

        if not value.isdigit():
            self.error(field_name, label + " is not a valid choice.")
            return None
        return int(value)


def check_person(checker, prefix, label, gender=None):
    # reads one person's fields
    person = {}
    person["full_name"] = checker.text(prefix + "_full_name", label + "'s name")
    person["father_name"] = checker.text(prefix + "_father_name", label + "'s father's name")
    person["cnic"] = checker.cnic(prefix + "_cnic", label + "'s CNIC")
    person["date_of_birth"] = checker.date(prefix + "_dob", label + "'s date of birth")
    person["address"] = checker.text(prefix + "_address", label + "'s address", required=False, max_len=300)

    # witnesses choose a gender, bride and groom do not
    if gender is not None:
        person["gender"] = gender
    else:
        person["gender"] = checker.choice(prefix + "_gender", label + "'s gender", GENDERS)

    # used later to name the right field in messages
    person["_prefix"] = prefix
    person["_label"] = label

    date_of_birth = person["date_of_birth"]
    if date_of_birth is not None and date_of_birth > date.today():
        checker.error(prefix + "_dob", label + "'s date of birth cannot be in the future.")
    return person


def get_column_values(form, column_name):
    if hasattr(form, "getlist"):
        return form.getlist(column_name)
    return form.get(column_name, [])


def read_item_rows(form):
    # one list of values per column
    columns = []
    for column_name in ITEM_COLUMNS:
        column_values = get_column_values(form, column_name)
        columns.append(column_values)

    # use the length of the shortest column
    row_count = len(columns[0])
    for column_values in columns:
        if len(column_values) < row_count:
            row_count = len(column_values)

    # turn the columns into one dict per row
    rows = []
    for row_index in range(row_count):
        row = {}
        for column_position in range(len(ITEM_COLUMNS)):
            column_name = ITEM_COLUMNS[column_position]
            row[column_name] = columns[column_position][row_index]
        rows.append(row)
    return rows


def row_is_empty(row):
    # true if every box in the row is blank
    for value in row.values():
        if value is not None and value.strip() != "":
            return False
    return True


def check_registration(checker, data, today):
    data["registration_no"] = checker.text("registration_no", "Registration no.", max_len=50)
    data["union_council_id"] = checker.integer("union_council_id", "Union council")
    data["registrar_id"] = checker.integer("registrar_id", "Registrar")
    data["place_of_marriage"] = checker.text("place_of_marriage", "Place of marriage", max_len=300)
    data["nikah_khawan_name"] = checker.text("nikah_khawan_name", "Nikah khawan's name")
    data["registration_fee"] = checker.money("registration_fee", "Registration fee")

    marriage_date = checker.date("marriage_date", "Marriage date")
    registration_date = checker.date("registration_date", "Registration date")
    data["marriage_date"] = marriage_date
    data["registration_date"] = registration_date

    # dates cannot be in the future, and registration cannot be before marriage
    if marriage_date is not None and marriage_date > today:
        checker.error("marriage_date", "Marriage date cannot be in the future.")

    if registration_date is not None and registration_date > today:
        checker.error("registration_date", "Registration date cannot be in the future.")

    if marriage_date is not None and registration_date is not None:
        if registration_date < marriage_date:
            checker.error("registration_date", "Registration date cannot be before the marriage date.")


def check_bride_and_groom(checker, data):
    bride = check_person(checker, "bride", "Bride", gender="F")
    groom = check_person(checker, "groom", "Groom", gender="M")
    data["bride"] = bride
    data["groom"] = groom
    data["bride_marital_status"] = checker.choice(
        "bride_marital_status", "Bride's marital status", MARITAL_STATUS
    )

    marriage_date = data["marriage_date"]

    # both must be born before the marriage
    for person in [bride, groom]:
        date_of_birth = person["date_of_birth"]
        if date_of_birth is not None and marriage_date is not None and date_of_birth >= marriage_date:
            message = person["_label"] + "'s date of birth must be before the marriage date."
            checker.error(person["_prefix"] + "_dob", message)

    # ages on the marriage date
    data["bride_age"] = None
    if bride["date_of_birth"] is not None and marriage_date is not None:
        data["bride_age"] = age_on(bride["date_of_birth"], marriage_date)

    data["groom_age"] = None
    if groom["date_of_birth"] is not None and marriage_date is not None:
        data["groom_age"] = age_on(groom["date_of_birth"], marriage_date)


def check_second_marriage(checker, data):
    # clauses 21 and 22, second marriage
    already_married = checker.choice(
        "groom_already_married", "Whether the groom is already married", YES_NO
    )
    data["groom_already_married"] = already_married == "yes"
    data["second_marriage_permission"] = None
    data["permission_reference"] = None

    # permission only matters if the groom is already married
    if already_married != "yes":
        return

    permission = checker.choice(
        "second_marriage_permission", "Whether permission was obtained", YES_NO
    )
    if permission is None:
        data["second_marriage_permission"] = None
    else:
        data["second_marriage_permission"] = permission == "yes"

    # reference needed only when permission was given
    reference_required = permission == "yes"
    data["permission_reference"] = checker.text(
        "permission_reference", "Arbitration council reference",
        required=reference_required, max_len=100,
    )


def check_witnesses(checker, data):
    # two witnesses, with fields w1_ and w2_
    data["witnesses"] = []
    for witness_number in [1, 2]:
        prefix = "w" + str(witness_number)
        label = "Witness " + str(witness_number)

        witness = check_person(checker, prefix, label)
        witness["side"] = checker.choice(prefix + "_side", label + "'s side", SIDES)
        data["witnesses"].append(witness)


def everyone_on_record(data):
    # bride, groom and both witnesses
    people = [data["bride"], data["groom"]]
    for witness in data["witnesses"]:
        people.append(witness)
    return people


def check_no_repeated_cnic(checker, data):
    # no one can appear twice on one nikahnama
    first_owner_of_cnic = {}
    for person in everyone_on_record(data):
        cnic = person["cnic"]

        # skip blank or invalid cnics
        if not cnic or len(cnic) != 13:
            continue

        if cnic in first_owner_of_cnic:
            other_person_label = first_owner_of_cnic[cnic]
            checker.error(person["_prefix"] + "_cnic", "Same CNIC as the " + other_person_label.lower() + ".")
        else:
            first_owner_of_cnic[cnic] = person["_label"]


def check_mahr(checker, data):
    # clauses 13 to 17
    total = checker.money("mahr_total", "Total mahr", positive=True)
    paid = checker.money("mahr_paid", "Mahr paid at marriage")
    data["mahr_total"] = total
    data["mahr_paid"] = paid

    # deferred is what was not paid at the marriage
    data["mahr_deferred"] = None
    if total is not None and paid is not None:
        if paid > total:
            message = (
                "Mahr paid (" + format_amount(paid) + ") cannot be more than the total mahr ("
                + format_amount(total) + ")."
            )
            checker.error("mahr_paid", message)
        else:
            data["mahr_deferred"] = total - paid

    # due date only needed if some mahr is deferred
    deferred_terms_required = bool(data["mahr_deferred"])
    data["deferred_terms"] = checker.choice(
        "deferred_terms", "When the deferred mahr is due", DEFERRED_TERMS,
        required=deferred_terms_required,
    )
    data["special_conditions"] = checker.text(
        "special_conditions", "Special conditions", required=False, max_len=2000
    )


def check_one_item(row):
    # own checker per row, so errors can get the row number
    row_checker = Checker(row)

    item_type = row_checker.choice("item_type", "Item type", ITEM_TYPES)
    item = {}
    item["item_type"] = item_type
    item["description"] = row_checker.text("item_description", "Description", required=False, max_len=300)
    item["value_pkr"] = row_checker.money("item_value", "Value")
    item["gold_tola"] = None
    item["property_details"] = None

    # gold weight only for gold items
    if item_type == "gold":
        item["gold_tola"] = row_checker.money("item_gold_tola", "Gold (tola)", positive=True)
    elif row_checker.raw("item_gold_tola") != "":
        row_checker.error("item_gold_tola", "Gold weight is only for gold items.")

    # property details only for property items
    if item_type == "property":
        item["property_details"] = row_checker.text("item_property_details", "Property details", max_len=2000)
    elif row_checker.raw("item_property_details") != "":
        row_checker.error("item_property_details", "Property details are only for property items.")

    return item, row_checker.errors


def check_mahr_items(checker, data, form):
    data["items"] = []
    rows = read_item_rows(form)

    for row_index in range(len(rows)):
        row = rows[row_index]

        # skip blank rows
        if row_is_empty(row):
            continue

        item, row_errors = check_one_item(row)

        # add the row number
        for field_name in row_errors:
            checker.error(field_name + "_" + str(row_index), row_errors[field_name])

        data["items"].append(item)

    if len(data["items"]) == 0:
        checker.error("mahr_items", "Add at least one mahr item (cash, gold, property or other).")
        return

    # items must add up to the total mahr
    total = data["mahr_total"]
    if total is None:
        return

    item_sum = 0
    for item in data["items"]:
        if item["value_pkr"] is None:
            return
        item_sum = item_sum + item["value_pkr"]

    if item_sum != total:
        message = (
            "Mahr items add up to " + format_amount(item_sum)
            + " but the total mahr is " + format_amount(total) + "."
        )
        checker.error("mahr_items", message)


def check_conditions(checker, data):
    # clauses 18 to 20
    data["conditions"] = []
    for clause_no, condition_type, label in CONDITIONS:
        granted_answer = checker.choice("cond_" + str(clause_no) + "_granted", label, YES_NO)
        details = checker.text("cond_" + str(clause_no) + "_details", "Details", required=False, max_len=2000)

        condition = {
            "clause_no": clause_no,
            "condition_type": condition_type,
            "granted": granted_answer == "yes",
            "details": details,
        }
        data["conditions"].append(condition)


def check_registration_no_is_new(checker, data, connection):
    registration_no = data["registration_no"]
    if not registration_no or "registration_no" in checker.errors:
        return

    query = text("SELECT 1 FROM nikahnama WHERE registration_no = :registration_no")
    existing = connection.execute(query, {"registration_no": registration_no}).first()
    if existing is not None:
        checker.error("registration_no", "This registration no. is already used.")


def check_union_council(checker, data, connection):
    # returns the province or none if not found
    if not data["union_council_id"]:
        return None

    query = text("""
        SELECT d.id AS district_id, d.province
        FROM union_council uc
        JOIN district d ON d.id = uc.district_id
        WHERE uc.id = :id
    """)
    row = connection.execute(query, {"id": data["union_council_id"]}).first()

    if row is None:
        checker.error("union_council_id", "Union council not found.")
        return None

    # district and province must match the chosen union council
    chosen_district = checker.raw("district_id")
    if chosen_district != "" and chosen_district != str(row.district_id):
        checker.error("union_council_id", "This union council is not in the chosen district.")

    chosen_province = checker.raw("province")
    if chosen_province != "" and chosen_province != row.province:
        checker.error("union_council_id", "This union council is not in the chosen province.")

    return row.province


def check_registrar(checker, data, connection):
    if not data["registrar_id"] or not data["union_council_id"]:
        return

    query = text("SELECT union_council_id FROM registrar WHERE id = :id")
    row = connection.execute(query, {"id": data["registrar_id"]}).first()

    if row is None:
        checker.error("registrar_id", "Registrar not found.")
    elif row.union_council_id != data["union_council_id"]:
        checker.error("registrar_id", "This registrar is not licensed for the chosen union council.")


def check_minimum_ages(checker, data, province):
    if not province:
        return

    # province minimum ages
    if province in MIN_AGE:
        min_bride_age, min_groom_age = MIN_AGE[province]
    else:
        min_bride_age, min_groom_age = MIN_AGE_DEFAULT

    bride_age = data["bride_age"]
    if bride_age is not None and bride_age < min_bride_age:
        message = (
            "Bride is " + str(bride_age) + " on the marriage date; "
            + "the minimum in " + province + " is " + str(min_bride_age) + "."
        )
        checker.error("bride_dob", message)

    groom_age = data["groom_age"]
    if groom_age is not None and groom_age < min_groom_age:
        message = (
            "Groom is " + str(groom_age) + " on the marriage date; "
            + "the minimum in " + province + " is " + str(min_groom_age) + "."
        )
        checker.error("groom_dob", message)


def check_cnics_match_saved_people(checker, data, connection):
    # a saved cnic must belong to the same person
    query = text("SELECT full_name, gender FROM person WHERE cnic = :cnic")

    for person in everyone_on_record(data):
        field_name = person["_prefix"] + "_cnic"
        if not person["cnic"] or field_name in checker.errors:
            continue

        saved_person = connection.execute(query, {"cnic": person["cnic"]}).first()
        if saved_person is None:
            continue

        # compare names ignoring capital letters
        if person["full_name"]:
            saved_name = saved_person.full_name.casefold()
            entered_name = person["full_name"].casefold()
            if saved_name != entered_name:
                checker.error(field_name, "This CNIC is already registered to " + saved_person.full_name + ".")
                continue

        if person["gender"] and saved_person.gender != person["gender"]:
            checker.error(field_name, "This CNIC is already registered to a person of the other gender.")


def validate(form, conn):
    # checks the whole form and returns errors
    checker = Checker(form)
    today = date.today()
    data = {}

    # checks on the form only
    check_registration(checker, data, today)
    check_bride_and_groom(checker, data)
    check_second_marriage(checker, data)
    check_witnesses(checker, data)
    check_no_repeated_cnic(checker, data)
    check_mahr(checker, data)
    check_mahr_items(checker, data, form)
    check_conditions(checker, data)

    # checks against the database
    check_registration_no_is_new(checker, data, conn)
    province = check_union_council(checker, data, conn)
    check_registrar(checker, data, conn)
    check_minimum_ages(checker, data, province)
    check_cnics_match_saved_people(checker, data, conn)

    return data, checker.errors


def to_number(amount):
    # decimal to float for sqlite
    if amount is None:
        return None
    return float(amount)


def yes_no_to_int(value):
    # true or false to 1 or 0
    if value is None:
        return None
    return int(value)


def get_or_add_person(connection, person):
    # reuse the person with this cnic, or add a new one
    find_query = text("SELECT id FROM person WHERE cnic = :cnic")
    existing = connection.execute(find_query, {"cnic": person["cnic"]}).first()
    if existing is not None:
        return existing.id

    insert_query = text("""
        INSERT INTO person (full_name, father_name, cnic, date_of_birth, gender, address)
        VALUES (:full_name, :father_name, :cnic, :date_of_birth, :gender, :address)
    """)
    values = {
        "full_name": person["full_name"],
        "father_name": person["father_name"],
        "cnic": person["cnic"],
        "date_of_birth": person["date_of_birth"].isoformat(),
        "gender": person["gender"],
        "address": person["address"],
    }
    result = connection.execute(insert_query, values)
    return result.lastrowid


def save(conn, data):
    # saves one record to every table
    bride_id = get_or_add_person(conn, data["bride"])
    groom_id = get_or_add_person(conn, data["groom"])

    # main nikahnama row
    nikahnama_query = text("""
        INSERT INTO nikahnama (
            registration_no, union_council_id, registrar_id, place_of_marriage,
            bride_id, groom_id, bride_age, groom_age, bride_marital_status,
            marriage_date, nikah_khawan_name, registration_date, registration_fee,
            groom_already_married, second_marriage_permission, permission_reference)
        VALUES (
            :registration_no, :union_council_id, :registrar_id, :place_of_marriage,
            :bride_id, :groom_id, :bride_age, :groom_age, :bride_marital_status,
            :marriage_date, :nikah_khawan_name, :registration_date, :registration_fee,
            :groom_already_married, :second_marriage_permission, :permission_reference)
    """)
    nikahnama_values = {
        "registration_no": data["registration_no"],
        "union_council_id": data["union_council_id"],
        "registrar_id": data["registrar_id"],
        "place_of_marriage": data["place_of_marriage"],
        "bride_id": bride_id,
        "groom_id": groom_id,
        "bride_age": data["bride_age"],
        "groom_age": data["groom_age"],
        "bride_marital_status": data["bride_marital_status"],
        "marriage_date": data["marriage_date"].isoformat(),
        "nikah_khawan_name": data["nikah_khawan_name"],
        "registration_date": data["registration_date"].isoformat(),
        "registration_fee": to_number(data["registration_fee"]),
        "groom_already_married": yes_no_to_int(data["groom_already_married"]),
        "second_marriage_permission": yes_no_to_int(data["second_marriage_permission"]),
        "permission_reference": data["permission_reference"],
    }
    result = conn.execute(nikahnama_query, nikahnama_values)
    nikahnama_id = result.lastrowid

    # witnesses
    witness_query = text("""
        INSERT INTO nikahnama_party (nikahnama_id, person_id, role, side)
        VALUES (:nikahnama_id, :person_id, 'nikah_witness', :side)
    """)
    for witness in data["witnesses"]:
        witness_person_id = get_or_add_person(conn, witness)
        witness_values = {
            "nikahnama_id": nikahnama_id,
            "person_id": witness_person_id,
            "side": witness["side"],
        }
        conn.execute(witness_query, witness_values)

    # mahr totals
    mahr_query = text("""
        INSERT INTO mahr (nikahnama_id, total_amount, paid_at_marriage, deferred_amount,
                          deferred_terms, special_conditions)
        VALUES (:nikahnama_id, :total_amount, :paid_at_marriage, :deferred_amount,
                :deferred_terms, :special_conditions)
    """)
    mahr_values = {
        "nikahnama_id": nikahnama_id,
        "total_amount": to_number(data["mahr_total"]),
        "paid_at_marriage": to_number(data["mahr_paid"]),
        "deferred_amount": to_number(data["mahr_deferred"]),
        "deferred_terms": data["deferred_terms"],
        "special_conditions": data["special_conditions"],
    }
    result = conn.execute(mahr_query, mahr_values)
    mahr_id = result.lastrowid

    # mahr items
    item_query = text("""
        INSERT INTO mahr_item (mahr_id, item_type, description, value_pkr, gold_tola, property_details)
        VALUES (:mahr_id, :item_type, :description, :value_pkr, :gold_tola, :property_details)
    """)
    for item in data["items"]:
        item_values = {
            "mahr_id": mahr_id,
            "item_type": item["item_type"],
            "description": item["description"],
            "value_pkr": to_number(item["value_pkr"]),
            "gold_tola": to_number(item["gold_tola"]),
            "property_details": item["property_details"],
        }
        conn.execute(item_query, item_values)

    # clauses 18 to 20
    condition_query = text("""
        INSERT INTO nikahnama_condition (nikahnama_id, clause_no, condition_type, granted, details)
        VALUES (:nikahnama_id, :clause_no, :condition_type, :granted, :details)
    """)
    for condition in data["conditions"]:
        condition_values = {
            "nikahnama_id": nikahnama_id,
            "clause_no": condition["clause_no"],
            "condition_type": condition["condition_type"],
            "granted": yes_no_to_int(condition["granted"]),
            "details": condition["details"],
        }
        conn.execute(condition_query, condition_values)

    return nikahnama_id
