-- nikahnama registry tables, clause numbers refer to the paper form

-- enforce the links between tables
PRAGMA foreign_keys = ON;

-- a district, e.g. lahore in punjab
CREATE TABLE district (
    id       INTEGER PRIMARY KEY,
    name     VARCHAR(100) NOT NULL,
    -- pakistan's provinces and territories only
    province VARCHAR(20)  NOT NULL
             CHECK (province IN ('Punjab','Sindh','KP','Balochistan','ICT','GB','AJK')),
    -- no duplicate district in a province
    UNIQUE (name, province)
);

-- union council where marriages are registered
CREATE TABLE union_council (
    id          INTEGER PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    -- official code, e.g. LHR-UC-001
    uc_code     VARCHAR(20)  NOT NULL UNIQUE,
    -- district it belongs to
    district_id INTEGER      NOT NULL REFERENCES district(id)
);

-- nikah registrar for one union council
CREATE TABLE registrar (
    id               INTEGER PRIMARY KEY,
    full_name        VARCHAR(150) NOT NULL,
    -- exactly 13 digits
    cnic             CHAR(13)     NOT NULL UNIQUE
                     CHECK (length(cnic) = 13 AND cnic NOT GLOB '*[^0-9]*'),
    license_no       VARCHAR(50)  NOT NULL UNIQUE,
    -- union council the registrar is licensed for
    union_council_id INTEGER      NOT NULL REFERENCES union_council(id)
);

-- bride, groom or witness
-- one row per cnic, reused if they appear again
CREATE TABLE person (
    id            INTEGER PRIMARY KEY,
    full_name     VARCHAR(150) NOT NULL,
    father_name   VARCHAR(150) NOT NULL,
    -- exactly 13 digits
    cnic          CHAR(13)     NOT NULL UNIQUE
                  CHECK (length(cnic) = 13 AND cnic NOT GLOB '*[^0-9]*'),
    date_of_birth DATE         NOT NULL,
    gender        CHAR(1)      NOT NULL CHECK (gender IN ('M','F')),
    -- optional
    address       VARCHAR(300)
);

-- one registered marriage
CREATE TABLE nikahnama (
    id                         INTEGER PRIMARY KEY,
    -- unique registration number
    registration_no            VARCHAR(50)  NOT NULL UNIQUE,
    union_council_id           INTEGER      NOT NULL REFERENCES union_council(id),
    registrar_id               INTEGER      NOT NULL REFERENCES registrar(id),
    place_of_marriage          VARCHAR(300) NOT NULL,                       -- clause 1
    bride_id                   INTEGER      NOT NULL REFERENCES person(id), -- clauses 2-6
    groom_id                   INTEGER      NOT NULL REFERENCES person(id), -- clauses 2-3
    -- ages on the marriage date
    bride_age                  INTEGER      NOT NULL CHECK (bride_age > 0), -- clause 6
    groom_age                  INTEGER      NOT NULL CHECK (groom_age > 0), -- clause 3
    bride_marital_status       VARCHAR(20)  NOT NULL
                               CHECK (bride_marital_status IN ('never_married','widowed','divorced')),
    -- cannot be in the future
    marriage_date              DATE         NOT NULL CHECK (marriage_date <= CURRENT_DATE), -- clause 12
    nikah_khawan_name          VARCHAR(150) NOT NULL,                       -- clause 23
    registration_date          DATE         NOT NULL,                       -- clause 24
    registration_fee           NUMERIC(12,2) NOT NULL CHECK (registration_fee >= 0), -- clause 25
    -- booleans are 1 for yes and 0 for no
    groom_already_married      BOOLEAN      NOT NULL DEFAULT 0,             -- clause 21
    second_marriage_permission BOOLEAN,                                     -- clause 22
    permission_reference       VARCHAR(100),                                -- clause 22
    -- set automatically when saved
    created_at                 DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- bride and groom must be different people
    CHECK (bride_id <> groom_id),
    -- registration cannot be before the marriage
    CHECK (registration_date >= marriage_date),
    -- permission fields only if the groom is already married
    CHECK (groom_already_married = 1
           OR (second_marriage_permission IS NULL AND permission_reference IS NULL))
);

-- witnesses and vakils, and their side
CREATE TABLE nikahnama_party (
    id           INTEGER PRIMARY KEY,
    -- deleted along with the nikahnama
    nikahnama_id INTEGER     NOT NULL REFERENCES nikahnama(id) ON DELETE CASCADE,
    person_id    INTEGER     NOT NULL REFERENCES person(id),
    role         VARCHAR(20) NOT NULL
                 CHECK (role IN ('bride_vakil','groom_vakil','vakil_witness','nikah_witness')),
    side         VARCHAR(10) NOT NULL CHECK (side IN ('bride','groom'))
);

-- mahr (dower), one per nikahnama
CREATE TABLE mahr (
    id                 INTEGER PRIMARY KEY,
    -- only one mahr per nikahnama
    nikahnama_id       INTEGER NOT NULL UNIQUE REFERENCES nikahnama(id) ON DELETE CASCADE,
    total_amount       NUMERIC(14,2) NOT NULL CHECK (total_amount > 0),       -- clause 13
    paid_at_marriage   NUMERIC(14,2) NOT NULL CHECK (paid_at_marriage >= 0),  -- clause 15
    deferred_amount    NUMERIC(14,2) NOT NULL CHECK (deferred_amount >= 0),   -- clause 14
    -- when the deferred part is due
    deferred_terms     VARCHAR(20)
                       CHECK (deferred_terms IN ('on_demand','on_divorce','fixed_date')),
    special_conditions TEXT,                                                  -- clause 17
    -- paid cannot be more than the total
    CHECK (paid_at_marriage <= total_amount),
    -- paid plus deferred must equal the total
    CHECK (round(paid_at_marriage + deferred_amount, 2) = round(total_amount, 2))
);

-- cash, gold, property or other items in the mahr
CREATE TABLE mahr_item (
    id               INTEGER PRIMARY KEY,
    mahr_id          INTEGER       NOT NULL REFERENCES mahr(id) ON DELETE CASCADE,
    item_type        VARCHAR(20)   NOT NULL CHECK (item_type IN ('cash','gold','property','other')),
    description      VARCHAR(300),
    -- value in rupees
    value_pkr        NUMERIC(14,2) NOT NULL CHECK (value_pkr >= 0),
    -- tola, only for gold items
    gold_tola        NUMERIC(8,3)  CHECK (gold_tola IS NULL OR (item_type = 'gold' AND gold_tola > 0)),
    -- only for property items
    property_details TEXT          CHECK (property_details IS NULL OR item_type = 'property') -- clause 16
);

-- conditions such as the wife's right of divorce
CREATE TABLE nikahnama_condition (
    id             INTEGER PRIMARY KEY,
    nikahnama_id   INTEGER     NOT NULL REFERENCES nikahnama(id) ON DELETE CASCADE,
    -- clause number, e.g. 18
    clause_no      INTEGER     NOT NULL CHECK (clause_no > 0),
    condition_type VARCHAR(30) NOT NULL
                   CHECK (condition_type IN ('delegated_divorce','curtailed_divorce','maintenance','other')),
    -- 1 if granted, 0 if not
    granted        BOOLEAN     NOT NULL,
    details        TEXT
);
