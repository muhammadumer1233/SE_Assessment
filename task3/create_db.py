import sys
from pathlib import Path

from sqlalchemy import create_engine, event, inspect

# project folder and schema file
PROJECT_FOLDER = Path(__file__).parent
SCHEMA_FILE = PROJECT_FOLDER / "schema.sql"
DEFAULT_DATABASE_FILE = PROJECT_FOLDER / "nikahnama.db"


def turn_on_foreign_keys(database_connection, connection_record):
    # sqlite forgets this, so set it on every connection
    database_connection.execute("PRAGMA foreign_keys = ON")


def get_engine(database_path="nikahnama.db"):
    # the engine opens connections to the database
    database_url = "sqlite:///" + str(database_path)
    engine = create_engine(database_url)

    # turn on foreign keys for each new connection
    event.listen(engine, "connect", turn_on_foreign_keys)

    return engine


def create_db(database_path="nikahnama.db"):
    # delete any old database first
    database_file = Path(database_path)
    if database_file.exists():
        database_file.unlink()

    engine = get_engine(database_path)

    # all the create table statements
    schema_text = SCHEMA_FILE.read_text()

    # executescript runs the whole file at once
    # it needs the raw sqlite connection
    raw_connection = engine.raw_connection()
    try:
        sqlite_connection = raw_connection.driver_connection
        sqlite_connection.executescript(schema_text)
        raw_connection.commit()
    finally:
        raw_connection.close()

    return engine


if __name__ == "__main__":
    # file name from the command line, or nikahnama.db
    if len(sys.argv) > 1:
        database_path = sys.argv[1]
    else:
        database_path = str(DEFAULT_DATABASE_FILE)

    engine = create_db(database_path)

    # list the new tables to confirm it worked
    table_names = inspect(engine).get_table_names()
    table_count = len(table_names)
    table_list_text = ", ".join(table_names)
    print("Created " + database_path + " with " + str(table_count) + " tables: " + table_list_text)
