
CREATE TEMP TABLE import_staging (
    stopId VARCHAR(100),
    name VARCHAR(255),
    lat FLOAT,
    lon FLOAT,
    commune VARCHAR(255),
    insee VARCHAR(10)
);


\copy import_staging FROM '../neo4j_csv/stops.csv' WITH (FORMAT CSV, HEADER, DELIMITER ',');

INSERT INTO stops (
    stop_id, 
    nom, 
    lat,
    lon,
    commune,
    insee
)
SELECT 
    stopId, 
    name, 
    lat,
    lon,
    commune,
    insee
FROM import_staging
ON CONFLICT (stop_id) DO NOTHING;

DROP TABLE import_staging;