INSTALL spatial;
LOAD spatial;

DROP TABLE IF EXISTS augmentation_match;
DROP TABLE IF EXISTS charger_characteristic;
DROP TABLE IF EXISTS charger_location;
DROP TABLE IF EXISTS charging_operator;
DROP TABLE IF EXISTS geographic_region;
DROP TABLE IF EXISTS pipeline_metadata;

CREATE TABLE geographic_region (
    sa4_code VARCHAR PRIMARY KEY,
    sa4_name VARCHAR NOT NULL,
    state_code VARCHAR NOT NULL,
    state_name VARCHAR NOT NULL,
    area_sqkm DOUBLE,
    geometry_crs VARCHAR NOT NULL DEFAULT 'EPSG:7844',
    geometry GEOMETRY
);

CREATE TABLE charging_operator (
    operator_id VARCHAR PRIMARY KEY,
    operator_name VARCHAR NOT NULL UNIQUE
);

CREATE TABLE charger_location (
    location_id VARCHAR PRIMARY KEY,
    station_name VARCHAR,
    station_address VARCHAR NOT NULL,
    postcode VARCHAR,
    lga_name VARCHAR,
    latitude DOUBLE NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude DOUBLE NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    sa4_code VARCHAR,
    spatially_matched BOOLEAN NOT NULL,
    spatial_match_method VARCHAR,
    geometry_crs VARCHAR NOT NULL DEFAULT 'EPSG:7844',
    geometry GEOMETRY NOT NULL,
    FOREIGN KEY (sa4_code) REFERENCES geographic_region(sa4_code)
);

CREATE TABLE charger_characteristic (
    charger_record_id VARCHAR PRIMARY KEY,
    location_id VARCHAR NOT NULL,
    operator_id VARCHAR NOT NULL,
    source_objectid BIGINT,
    charger_type VARCHAR NOT NULL,
    number_of_plugs INTEGER NOT NULL CHECK (number_of_plugs >= 0),
    charger_rating_raw VARCHAR NOT NULL,
    rating_kw_values VARCHAR,
    rating_kw_max DOUBLE,
    rating_parse_status VARCHAR NOT NULL,
    source_program VARCHAR,
    source_row_number BIGINT NOT NULL UNIQUE,
    FOREIGN KEY (location_id) REFERENCES charger_location(location_id),
    FOREIGN KEY (operator_id) REFERENCES charging_operator(operator_id)
);

CREATE TABLE augmentation_match (
    location_id VARCHAR NOT NULL,
    augmentation_source VARCHAR NOT NULL,
    source_record_id VARCHAR,
    match_status VARCHAR NOT NULL,
    accepted BOOLEAN NOT NULL,
    match_method VARCHAR NOT NULL,
    match_score DOUBLE,
    distance_m DOUBLE,
    address_score DOUBLE,
    operator_score DOUBLE,
    name_score DOUBLE,
    postcode_exact BOOLEAN,
    candidate_count INTEGER,
    retrieved_at_utc TIMESTAMPTZ,
    external_title VARCHAR,
    external_operator_name VARCHAR,
    connector_types VARCHAR,
    current_types VARCHAR,
    number_of_points INTEGER,
    connection_quantity INTEGER,
    max_power_kw DOUBLE,
    usage_cost VARCHAR,
    data_provider VARCHAR,
    opening_hours VARCHAR,
    access_information VARCHAR,
    operator_website VARCHAR,
    payment_methods VARCHAR,
    PRIMARY KEY (location_id, augmentation_source),
    FOREIGN KEY (location_id) REFERENCES charger_location(location_id)
);

CREATE TABLE pipeline_metadata (
    metadata_key VARCHAR PRIMARY KEY,
    metadata_value VARCHAR NOT NULL
);
