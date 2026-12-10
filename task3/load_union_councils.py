import csv
import random
from pathlib import Path
from sqlalchemy import text
from create_db import get_engine
from synthetic_names import FAMILY, MALE, CnicMaker

# file locations
PROJECT_FOLDER = Path(__file__).parent
UNION_COUNCILS_FOLDER = PROJECT_FOLDER / "union_councils"
DATABASE_FILE = PROJECT_FOLDER / "nikahnama.db"

# all four districts are in punjab
PROVINCE_NAME = "Punjab"

# district name, its csv file and the code used in licence numbers
DISTRICTS = [
    ("Lahore", "lahore.csv", "LHR"),
    ("Kasur", "kasur.csv", "KSR"),
    ("Nankana Sahib", "nankana_sahib.csv", "NNS"),
    ("Sheikhupura", "sheikhupura.csv", "SKP"),
]

# fixed seed 
RANDOM_SEED = 40

# tables counted before and after loading
TABLES_TO_REPORT = ["district", "union_council", "registrar"]


def count_rows(connection, table_name):
    query = text("SELECT count(*) FROM " + table_name)
    row_count = connection.execute(query).scalar()
    return row_count


def count_all_tables(connection):
    # row count of each table
    counts = {}
    for table_name in TABLES_TO_REPORT:
        counts[table_name] = count_rows(connection, table_name)
    return counts


def read_union_councils_csv(csv_file_name):
    # each row has uc_no, name and uc_code
    csv_path = UNION_COUNCILS_FOLDER / csv_file_name
    union_council_rows = []
    with open(csv_path, encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            union_council_rows.append(row)
    return union_council_rows


def add_district(connection, district_name):
    # skipped if the district is already there
    insert_query = text("INSERT OR IGNORE INTO district (name, province) VALUES (:name, :province)")
    connection.execute(insert_query, {"name": district_name, "province": PROVINCE_NAME})

    # id of the district, new or existing
    select_query = text("SELECT id FROM district WHERE name = :name AND province = :province")
    district_id = connection.execute(select_query, {"name": district_name, "province": PROVINCE_NAME}).scalar()
    return district_id


def add_union_councils(connection, union_council_rows, district_id):
    # one set of values per union council
    values_to_insert = []
    for row in union_council_rows:
        values = {
            "name": row["name"],
            "uc_code": row["uc_code"],
            "district_id": district_id,
        }
        values_to_insert.append(values)

    # skip union councils already added
    insert_query = text("""
        INSERT INTO union_council (name, uc_code, district_id)
        VALUES (:name, :uc_code, :district_id)
        ON CONFLICT (uc_code) DO NOTHING
    """)
    connection.execute(insert_query, values_to_insert)


def get_union_council_ids(connection, district_id):
    # map each uc_code to its database id
    select_query = text("SELECT uc_code, id FROM union_council WHERE district_id = :district_id")
    result_rows = connection.execute(select_query, {"district_id": district_id}).all()

    uc_code_to_id = {}
    for uc_code, union_council_id in result_rows:
        uc_code_to_id[uc_code] = union_council_id
    return uc_code_to_id


def get_cnics_in_use(connection):
    # cnics already used
    select_query = text("SELECT cnic FROM registrar UNION SELECT cnic FROM person")
    result_rows = connection.execute(select_query).all()

    cnics_in_use = set()
    for row in result_rows:
        cnics_in_use.add(row[0])
    return cnics_in_use


def add_registrars(connection, union_council_rows, uc_code_to_id, district_code, random_generator, cnic_maker):
    # one registrar per union council
    values_to_insert = []
    for row in union_council_rows:
        first_name = random_generator.choice(MALE)
        family_name = random_generator.choice(FAMILY)
        full_name = first_name + " " + family_name

        # registrars are men mostly
        cnic = cnic_maker.make("M")

        # licence number matches the uc number
        union_council_number = int(row["uc_no"])
        license_no = district_code + "-NR-" + str(union_council_number).zfill(3)

        union_council_id = uc_code_to_id[row["uc_code"]]

        values = {
            "full_name": full_name,
            "cnic": cnic,
            "license_no": license_no,
            "union_council_id": union_council_id,
        }
        values_to_insert.append(values)

    # skip registrars already added
    insert_query = text("""
        INSERT INTO registrar (full_name, cnic, license_no, union_council_id)
        VALUES (:full_name, :cnic, :license_no, :union_council_id)
        ON CONFLICT (license_no) DO NOTHING
    """)
    connection.execute(insert_query, values_to_insert)


def load(engine):
    random_generator = random.Random(RANDOM_SEED)

    with engine.begin() as connection:
        counts_before = count_all_tables(connection)

        cnics_in_use = get_cnics_in_use(connection)
        cnic_maker = CnicMaker(random_generator, taken=cnics_in_use)

        # district, then its union councils, then a registrar for each
        for district_name, csv_file_name, district_code in DISTRICTS:
            union_council_rows = read_union_councils_csv(csv_file_name)

            district_id = add_district(connection, district_name)
            add_union_councils(connection, union_council_rows, district_id)
            uc_code_to_id = get_union_council_ids(connection, district_id)
            add_registrars(connection, union_council_rows, uc_code_to_id, district_code, random_generator, cnic_maker)

            print(district_name + ", " + str(len(union_council_rows)) + " union councils")

        counts_after = count_all_tables(connection)

    for table_name in TABLES_TO_REPORT:
        before = counts_before[table_name]
        after = counts_after[table_name]
        added = after - before
        print(table_name + ": " + str(before) + " -> " + str(after) + " (+" + str(added) + ")")


if __name__ == "__main__":
    engine = get_engine(str(DATABASE_FILE))
    load(engine)
