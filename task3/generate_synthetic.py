import argparse
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from sqlalchemy import text
from create_db import get_engine
from synthetic_names import FAMILY, FEMALE, MALE, CnicMaker, dob_for_age
from validation import save, validate

DATABASE_FILE = Path(__file__).parent / "nikahnama.db"

# fixed seed so the same day gives the same records
DEFAULT_SEED = 2026

# assumed gold price per tola in rupees
GOLD_RATE_PER_TOLA = 350000

# wedding places, {uc} becomes the union council and {district} the district
VENUES = [
    "Jamia Masjid, {uc}",
    "Bride's family home, {uc}",
    "Shadi Hall, {uc}",
    "Al-Noor Marquee, {uc}",
    "Royal Palm Banquet, {district}",
    "Masjid-e-Noor, {uc}",
]

# choices for the mahr
GOLD_WEIGHTS_IN_TOLA = [0.5, 1, 1.5, 2, 3, 5]
PLOT_SIZES_IN_MARLA = [3, 5, 7, 10]
# share of mahr paid at the marriage, repeats make 0.5 and 1 more likely
PAID_FRACTIONS = [0, 0.25, 0.5, 0.5, 1, 1]
# repeats make on demand the most common
DEFERRED_TERM_CHOICES = ["on_demand", "on_demand", "on_divorce", "fixed_date"]

# prefix for synthetic registration numbers
SYNTHETIC_PREFIX = "SYN-"


def format_cnic(cnic):
    # add dashes like a clerk would, e.g. 35202-1234567-1
    first_part = cnic[0:5]
    middle_part = cnic[5:12]
    last_part = cnic[12]
    return first_part + "-" + middle_part + "-" + last_part


def format_tola(tola):
    return format(tola, "g")


class RecordMaker:

    def __init__(self, connection, seed):
        self.random_generator = random.Random(seed)
        self.today = date.today()

        # cnics already in the database, so none are reused
        query = text("SELECT cnic FROM person UNION SELECT cnic FROM registrar")
        result_rows = connection.execute(query).all()
        cnics_in_use = set()
        for row in result_rows:
            cnics_in_use.add(row[0])

        self.cnic_maker = CnicMaker(self.random_generator, taken=cnics_in_use)

    def pick(self, options):
        # random item from a list
        return self.random_generator.choice(options)

    def chance(self, probability):
        # true with the given probability
        return self.random_generator.random() < probability

    def random_number(self, lowest, highest):
        # random whole number, both ends included
        return self.random_generator.randint(lowest, highest)

    def person(self, prefix, gender, family_name, on_date, age, union_council):
        # form fields for one person
        cnic = self.cnic_maker.make(gender)

        if gender == "M":
            first_name = self.pick(MALE)
        else:
            first_name = self.pick(FEMALE)
        full_name = first_name + " " + family_name

        father_first_name = self.pick(MALE)
        father_name = father_first_name + " " + family_name

        # bride age
        date_of_birth = dob_for_age(self.random_generator, on_date, age)

        house_number = self.random_number(1, 400)
        street_number = self.random_number(1, 40)
        address = (
            "House " + str(house_number) + ", Street " + str(street_number) + ", "
            + union_council["name"] + ", " + union_council["district_name"]
        )

        fields = {}
        fields[prefix + "_full_name"] = full_name
        fields[prefix + "_father_name"] = father_name
        fields[prefix + "_cnic"] = format_cnic(cnic)
        fields[prefix + "_dob"] = date_of_birth.isoformat()
        fields[prefix + "_address"] = address
        return fields

    def make_gold_item(self, total):
        # gold weights that fit inside the total
        weights_that_fit = []
        for tola in GOLD_WEIGHTS_IN_TOLA:
            if tola * GOLD_RATE_PER_TOLA <= total:
                weights_that_fit.append(tola)

        if len(weights_that_fit) == 0:
            return None

        tola = self.pick(weights_that_fit)
        value = int(tola * GOLD_RATE_PER_TOLA)
        description = "Gold jewellery, " + format_tola(tola) + " tola"
        return ("gold", description, value, format_tola(tola), "")

    def make_property_item(self, total, union_council):
        # plot worth 200,000 or more
        highest_multiple = total // 100000
        value = self.random_number(2, highest_multiple) * 100000

        # plot in the record's own union council and district
        plot_size = self.pick(PLOT_SIZES_IN_MARLA)
        details = (
            str(plot_size) + " marla plot, " + union_council["name"] + ", "
            + union_council["district_name"]
        )
        return ("property", "Plot", value, "", details)

    def make_other_item(self, total):
        value = min(total, 10000)
        return ("other", "Holy Quran and prayer mat", value, "", "")

    def mahr(self, union_council):
        # steps of 5000
        total = self.random_number(5, 200) * 5000


        items = []
        remaining = total

        # about 35% gold, 10% a plot, 5% another gift
        kind = self.random_generator.random()
        extra_item = None
        if kind < 0.35:
            extra_item = self.make_gold_item(total)
        elif kind < 0.45 and total >= 300000:
            extra_item = self.make_property_item(total, union_council)
        elif kind < 0.50:
            extra_item = self.make_other_item(total)

        if extra_item is not None:
            items.append(extra_item)
            item_value = extra_item[2]
            remaining = remaining - item_value

        # the rest is paid in cash
        if remaining > 0:
            items.append(("cash", "Cash", remaining, "", ""))

        # paid amount, rounded to 1,000 and not above the total
        paid_fraction = self.pick(PAID_FRACTIONS)
        paid_in_thousands = round(total * paid_fraction / 1000)
        paid = min(total, paid_in_thousands * 1000)

        # due date only if something is deferred
        if paid < total:
            deferred_terms = self.pick(DEFERRED_TERM_CHOICES)
        else:
            deferred_terms = ""

        # the form sends one list per column
        item_types = []
        item_descriptions = []
        item_values = []
        item_gold_tolas = []
        item_property_details = []
        for item_type, description, value, gold_tola, property_details in items:
            item_types.append(item_type)
            item_descriptions.append(description)
            item_values.append(str(value))
            item_gold_tolas.append(gold_tola)
            item_property_details.append(property_details)

        fields = {
            "mahr_total": str(total),
            "mahr_paid": str(paid),
            "deferred_terms": deferred_terms,
            "special_conditions": "",
            "item_type": item_types,
            "item_description": item_descriptions,
            "item_value": item_values,
            "item_gold_tola": item_gold_tolas,
            "item_property_details": item_property_details,
        }
        return fields

    def second_marriage(self, fields, marriage_date, district_code):
        # clauses 21 and 22, about 3% of grooms are already married
        fields["groom_already_married"] = "no"
        if not self.chance(0.03):
            return

        fields["groom_already_married"] = "yes"

        # most have permission
        if self.chance(0.8):
            fields["second_marriage_permission"] = "yes"
            reference_number = self.random_number(1, 999)
            fields["permission_reference"] = (
                "AC/" + district_code + "/" + str(marriage_date.year) + "/" + str(reference_number).zfill(3)
            )
        else:
            fields["second_marriage_permission"] = "no"

    def witnesses(self, fields, marriage_date, union_council, bride_family, groom_family):
        # witness 1 for the bride, witness 2 for the groom
        witness_list = [(1, "bride", bride_family), (2, "groom", groom_family)]

        for witness_number, side, side_family in witness_list:
            prefix = "w" + str(witness_number)

            # half the time from the same family
            if self.chance(0.5):
                family_name = side_family
            else:
                family_name = self.pick(FAMILY)

            age = self.random_number(25, 70)
            witness_fields = self.person(prefix, "M", family_name, marriage_date, age, union_council)
            fields.update(witness_fields)

            fields[prefix + "_gender"] = "M"
            fields[prefix + "_side"] = side

    def conditions(self, fields):
        # clauses 18 to 20, mostly not granted
        if self.chance(0.15):
            fields["cond_18_granted"] = "yes"
            fields["cond_18_details"] = "Wife may divorce herself if the husband marries again without her consent"
        else:
            fields["cond_18_granted"] = "no"
            fields["cond_18_details"] = ""

        if self.chance(0.05):
            fields["cond_19_granted"] = "yes"
            fields["cond_19_details"] = "Husband will not divorce without arbitration"
        else:
            fields["cond_19_granted"] = "no"
            fields["cond_19_details"] = ""

        if self.chance(0.2):
            fields["cond_20_granted"] = "yes"
            monthly_amount = self.random_number(2, 10) * 5000
            fields["cond_20_details"] = "Monthly maintenance of Rs " + format(monthly_amount, ",")
        else:
            fields["cond_20_granted"] = "no"
            fields["cond_20_details"] = ""

    def record(self, union_council):

        # married in the last 5 years, registered within 30 days
        days_ago = self.random_number(1, 5 * 365)
        marriage_date = self.today - timedelta(days=days_ago)
        days_until_registered = self.random_number(0, 30)
        registration_date = min(self.today, marriage_date + timedelta(days=days_until_registered))

        # bride 18 to 32, groom 1 to 8 years older
        bride_age = self.random_number(18, 32)
        groom_age = bride_age + self.random_number(1, 8)

        bride_family = self.pick(FAMILY)
        groom_family = self.pick(FAMILY)

        fields = {}
        fields["province"] = "Punjab"
        fields["district_id"] = str(union_council["district_id"])
        fields["union_council_id"] = str(union_council["id"])
        fields["registrar_id"] = str(union_council["registrar_id"])
        fields["registration_date"] = registration_date.isoformat()
        fields["registration_fee"] = str(self.pick([100, 200, 200, 500, 500, 1000]))
        fields["marriage_date"] = marriage_date.isoformat()

        venue = self.pick(VENUES)
        venue = venue.replace("{uc}", union_council["name"])
        venue = venue.replace("{district}", union_council["district_name"])
        fields["place_of_marriage"] = venue

        nikah_khawan_first_name = self.pick(MALE)
        nikah_khawan_family = self.pick(FAMILY)
        fields["nikah_khawan_name"] = "Maulana " + nikah_khawan_first_name + " " + nikah_khawan_family

        # 90% never married before
        if self.chance(0.9):
            fields["bride_marital_status"] = "never_married"
        else:
            fields["bride_marital_status"] = self.pick(["divorced", "widowed"])

        bride_fields = self.person("bride", "F", bride_family, marriage_date, bride_age, union_council)
        fields.update(bride_fields)
        groom_fields = self.person("groom", "M", groom_family, marriage_date, groom_age, union_council)
        fields.update(groom_fields)

        self.second_marriage(fields, marriage_date, union_council["district_code"])
        self.witnesses(fields, marriage_date, union_council, bride_family, groom_family)
        fields.update(self.mahr(union_council))
        self.conditions(fields)
        return fields


class FormData(dict):

    def getlist(self, key):
        value = self.get(key, [])
        if isinstance(value, list):
            return value
        return [value]


def load_union_councils_with_registrar(connection):
    # union councils with their district and registrar
    query = text("""
        SELECT uc.id, uc.name, uc.uc_code, uc.district_id, d.name AS district_name,
               min(r.id) AS registrar_id
        FROM union_council uc
        JOIN district d ON d.id = uc.district_id
        JOIN registrar r ON r.union_council_id = uc.id
        GROUP BY uc.id
        ORDER BY uc.id
    """)
    union_councils = []
    for row in connection.execute(query):
        # district code is the start of the uc code,
        district_code = row.uc_code.split("-")[0]

        union_council = {
            "id": row.id,
            "name": row.name,
            "district_id": row.district_id,
            "district_name": row.district_name,
            "district_code": district_code,
            "registrar_id": row.registrar_id,
        }
        union_councils.append(union_council)
    return union_councils


def generate(engine, count, seed=DEFAULT_SEED):
    # saves all records together
    with engine.begin() as connection:
        union_councils = load_union_councils_with_registrar(connection)
        if len(union_councils) == 0:
            sys.exit("No union councils with a registrar. Run load_union_councils.py first.")

        record_maker = RecordMaker(connection, seed)

        # continue numbering after existing synthetic records
        count_query = text("SELECT count(*) FROM nikahnama WHERE registration_no LIKE 'SYN-%'")
        existing_count = connection.execute(count_query).scalar()

        first_number = existing_count + 1
        last_number = existing_count + count
        for record_number in range(first_number, last_number + 1):
            union_council = record_maker.pick(union_councils)
            form = FormData(record_maker.record(union_council))

            # e.g. SYN-KSR-2024-00012
            marriage_year = form["marriage_date"][0:4]
            district_code = union_council["district_code"]
            form["registration_no"] = (
                SYNTHETIC_PREFIX + district_code + "-" + marriage_year + "-" + str(record_number).zfill(5)
            )

            data, errors = validate(form, connection)
            if errors:
                sys.exit("Generated record " + str(record_number) + " failed the form checks (generator bug): " + str(errors))

            save(connection, data)

    print("Added " + str(count) + " synthetic nikahnamas.")


def remove(engine):
    with engine.begin() as connection:
        # also deletes their mahr, items, witnesses and conditions
        delete_records = text("DELETE FROM nikahnama WHERE registration_no LIKE 'SYN-%'")
        records_removed = connection.execute(delete_records).rowcount

        # then remove people not on any nikahnama
        delete_people = text("""
            DELETE FROM person WHERE id NOT IN (
                SELECT bride_id FROM nikahnama
                UNION SELECT groom_id FROM nikahnama
                UNION SELECT person_id FROM nikahnama_party)
        """)
        people_removed = connection.execute(delete_people).rowcount

    print(
        "Removed " + str(records_removed) + " synthetic nikahnamas "
        + "(with their mahr, items, witnesses and conditions) and " + str(people_removed)
        + " people. Union councils and registrars are kept."
    )


def summary(engine):
    # row count of each table
    tables = [
        "district", "union_council", "registrar", "person", "nikahnama",
        "nikahnama_party", "mahr", "mahr_item", "nikahnama_condition",
    ]
    with engine.connect() as connection:
        parts = []
        for table_name in tables:
            row_count = connection.execute(text("SELECT count(*) FROM " + table_name)).scalar()
            parts.append(table_name + " " + str(row_count))
        print("Rows now: " + ", ".join(parts))

        union_council_query = text("SELECT count(DISTINCT union_council_id) FROM nikahnama")
        union_councils_used = connection.execute(union_council_query).scalar()
        print("Records spread over " + str(union_councils_used) + " union councils.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Add synthetic Nikahnama records to nikahnama.db.")
    parser.add_argument("count", nargs="?", type=int, default=200, help="how many records to add (default 200)")
    parser.add_argument("--remove", action="store_true", help="delete all synthetic records instead")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="random seed (default 2026)")
    arguments = parser.parse_args()

    engine = get_engine(str(DATABASE_FILE))
    if arguments.remove:
        remove(engine)
    else:
        generate(engine, arguments.count, arguments.seed)
    summary(engine)
