CREATE CONSTRAINT stop_id_unique IF NOT EXISTS
FOR (s:Stop)
REQUIRE s.stopId IS UNIQUE;

CREATE INDEX stop_name_index IF NOT EXISTS
FOR (s:Stop)
ON (s.name);



CREATE CONSTRAINT station_id_unique IF NOT EXISTS
FOR (st:Station)
REQUIRE st.stationId IS UNIQUE;

CREATE INDEX station_name IF NOT EXISTS
FOR (s:Station)
ON (s.name);



CREATE CONSTRAINT route_id_unique IF NOT EXISTS
FOR (r:Route)
REQUIRE r.routeId IS UNIQUE;

CREATE INDEX route_mode_index IF NOT EXISTS
FOR (r:Route)
ON (r.mode);

CREATE INDEX route_operator_index IF NOT EXISTS
FOR (r:Route)
ON (r.operator);



CREATE CONSTRAINT operator_name_unique IF NOT EXISTS
FOR (o:Operator)
REQUIRE o.name IS UNIQUE;



CREATE CONSTRAINT commune_insee_unique IF NOT EXISTS
FOR (c:Commune)
REQUIRE c.insee IS UNIQUE;

CREATE INDEX commune_name_index IF NOT EXISTS
FOR (c:Commune)
ON (c.name);



LOAD CSV WITH HEADERS FROM 'file:///stops.csv' AS row
MERGE (s:Stop {stopId: row.stopId})
SET
  s.name = row.name,
  s.lat  = toFloat(row.lat),
  s.lon  = toFloat(row.lon),
  s.commune = row.commune,
  s.insee = row.insee;

LOAD CSV WITH HEADERS FROM 'file:///stations.csv' AS row
MERGE (:Station {
  stationId: row.stationId,
  name: row.name,
  commune: row.commune,
  insee: row.insee,
  lat: toFloat(row.lat),
  lon: toFloat(row.lon)
});

LOAD CSV WITH HEADERS FROM 'file:///routes.csv' AS row
MERGE (r:Route {routeId: row.routeId})
SET
  r.longName = row.longName,
  r.shortName = row.shortName,
  r.mode = row.mode,
  r.operator = row.operator;

LOAD CSV WITH HEADERS FROM 'file:///operators.csv' AS row
MERGE (:Operator {name: row.name});

LOAD CSV WITH HEADERS FROM 'file:///communes.csv' AS row
MERGE (:Commune {
  name: row.commune,
  insee: row.insee
});

LOAD CSV WITH HEADERS FROM 'file:///stop_part_of_station.csv' AS row
MATCH (s:Stop {stopId: row.`:START_ID`})
MATCH (st:Station {stationId: row.`:END_ID`})
MERGE (s)-[:PART_OF]->(st);


LOAD CSV WITH HEADERS FROM 'file:///in_route.csv' AS row
MATCH (s:Stop {stopId: row.`:START_ID`})
MATCH (r:Route {routeId: row.`:END_ID`})
MERGE (s)-[rel:IN_ROUTE]->(r)
SET rel.order = toInteger(row.order);

LOAD CSV WITH HEADERS FROM 'file:///operates.csv' AS row
MATCH (o:Operator {name: row.`:START_ID`})
MATCH (r:Route {routeId: row.`:END_ID`})
MERGE (o)-[:OPERATES]->(r);

LOAD CSV WITH HEADERS FROM 'file:///located_in.csv' AS row
MATCH (s:Stop {stopId: row.`:START_ID`})
MATCH (c:Commune {name: row.`:END_ID`})
MERGE (s)-[:LOCATED_IN]->(c);

LOAD CSV WITH HEADERS FROM 'file:///next_stop.csv' AS row
MATCH (a:Stop {stopId: row.from})
MATCH (b:Stop {stopId: row.to})
MERGE (a)-[r:NEXT_STOP {routeId: row.routeId}]->(b)
SET
  r.segment_index = toInteger(row.segment_index),
  r.mode = row.mode,
  r.distance_km = toFloat(row.distance_km),
  r.time_min = toFloat(row.time_min);


LOAD CSV WITH HEADERS FROM 'file:///transfer.csv' AS row
MATCH (a:Stop {stopId: row.`:START_ID`})
MATCH (b:Stop {stopId: row.`:END_ID`})
MERGE (a)-[t:TRANSFER]->(b)
SET
  t.distance_km = toFloat(row.distance_km),
  t.time_min = toFloat(row.time_min);
