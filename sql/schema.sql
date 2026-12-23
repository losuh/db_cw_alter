CREATE TABLE customers (
    id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL CHECK (length(trim(name)) BETWEEN 2 AND 100),
    phone text NOT NULL UNIQUE CHECK (phone ~ '^[+]7[0-9]{10}$'),
    blocked boolean NOT NULL DEFAULT false
);

CREATE TABLE stations (
    id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (trim(name) <> ''),
    address text NOT NULL CHECK (trim(address) <> '')
);

CREATE TABLE models (
    id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (trim(name) <> ''),
    kind text NOT NULL CHECK (kind IN ('city','electric','mountain'))
);

CREATE TABLE bikes (
    id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE CHECK (code ~ '^[A-Z0-9-]{3,20}$'),
    model_id int NOT NULL REFERENCES models ON DELETE RESTRICT ON UPDATE RESTRICT,
    station_id int REFERENCES stations ON DELETE RESTRICT ON UPDATE RESTRICT
);

CREATE TABLE tariffs (
    id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (trim(name) <> ''),
    unlock_fee int NOT NULL CHECK (unlock_fee BETWEEN 0 AND 10000),
    per_minute int NOT NULL CHECK (per_minute BETWEEN 1 AND 1000)
);

CREATE TABLE trips (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id int NOT NULL REFERENCES customers ON DELETE RESTRICT ON UPDATE RESTRICT,
    bike_id int NOT NULL REFERENCES bikes ON DELETE RESTRICT ON UPDATE RESTRICT,
    tariff_id int NOT NULL REFERENCES tariffs ON DELETE RESTRICT ON UPDATE RESTRICT,
    start_station_id int NOT NULL REFERENCES stations ON DELETE RESTRICT ON UPDATE RESTRICT,
    end_station_id int REFERENCES stations ON DELETE RESTRICT ON UPDATE RESTRICT,
    started_at timestamptz NOT NULL,
    ended_at timestamptz,
    CHECK ((ended_at IS NULL) = (end_station_id IS NULL)),
    CHECK (ended_at > started_at)
);

CREATE UNIQUE INDEX one_trip_per_bike ON trips(bike_id) WHERE ended_at IS NULL;
CREATE UNIQUE INDEX one_trip_per_customer ON trips(customer_id) WHERE ended_at IS NULL;

CREATE TABLE payments (
    trip_id bigint PRIMARY KEY REFERENCES trips ON DELETE RESTRICT ON UPDATE RESTRICT,
    amount bigint NOT NULL CHECK (amount > 0),
    paid_at timestamptz NOT NULL
);

CREATE TABLE repairs (
    id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bike_id int NOT NULL REFERENCES bikes ON DELETE RESTRICT ON UPDATE RESTRICT,
    reason text NOT NULL CHECK (length(trim(reason)) BETWEEN 3 AND 200),
    opened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    closed_at timestamptz,
    cost int CHECK (cost >= 0),
    CHECK (closed_at > opened_at),
    CHECK ((closed_at IS NULL) = (cost IS NULL))
);
CREATE UNIQUE INDEX one_repair_per_bike ON repairs(bike_id) WHERE closed_at IS NULL;

CREATE TABLE audit_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entity text NOT NULL,
    operation text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor text NOT NULL DEFAULT session_user,
    old_data jsonb,
    new_data jsonb
);
