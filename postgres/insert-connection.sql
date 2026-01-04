
CREATE TEMP TABLE import_staging (
    from_stop text,
    to_stop text,
    route_id text,
    segment_index int,
    transport_mode text,
    distance_km float,
    synthetic_time_min float
);


\copy import_staging FROM 'neo4j_csv/next_stop.csv' WITH (FORMAT CSV, HEADER, DELIMITER ',');

INSERT INTO connections (
    start_stop_id, 
    end_stop_id, 
    duree_minutes,
    distance_km
)
SELECT 
    from_stop,              
    to_stop,                
    synthetic_time_min,    
    distance_km
FROM import_staging;

DROP TABLE import_staging;