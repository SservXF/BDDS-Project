-- 0. Suppression des tables si elles existent déjà
DROP TABLE IF EXISTS connections;
DROP TABLE IF EXISTS stops;
-- Suppression des index si ils existent déjà
DROP INDEX IF EXISTS idx_conn_start;
DROP INDEX IF EXISTS idx_conn_end;


-- 1. Table des Arrêts
CREATE TABLE stops (
    stop_id VARCHAR(100) PRIMARY KEY,
    nom VARCHAR(255),
    lat FLOAT,
    lon FLOAT,
    commune VARCHAR(255),
    insee VARCHAR(10)
);

-- 2. Table des Liaisons
CREATE TABLE connections (
    connection_id SERIAL PRIMARY KEY,
    start_stop_id VARCHAR(100) REFERENCES stops(stop_id),
    end_stop_id VARCHAR(100) REFERENCES stops(stop_id),
    
    
    duree_minutes FLOAT,
    distance_km FLOAT
);

-- 3. Les Index
CREATE INDEX idx_conn_start ON connections(start_stop_id);
CREATE INDEX idx_conn_end ON connections(end_stop_id);