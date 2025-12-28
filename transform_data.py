import argparse
import json
import math
from pathlib import Path
from typing import Optional
from urllib import request
from shapely import wkt
from shapely.ops import nearest_points
from shapely.geometry import shape, Point
import re

import pandas as pd

# =========================
# Config
# =========================

STOPS_FILE = "stops_routes.csv"
ROUTES_FILE = "routes_shapes.csv"
OUTPUT_DIR = Path("neo4j_csv")
MERGE_DISTANCE_KM = 0.12  # rayon de fusion des quais homonymes (~120 m)

STOPS_URL = (
    "https://data.iledefrance-mobilites.fr/api/explore/v2.1/catalog/datasets/"
    "arrets-lignes/exports/csv?lang=fr&timezone=Europe%2FBerlin&use_labels=true&delimiter=%3B"
)
ROUTES_URL = (
    "https://data.iledefrance-mobilites.fr/api/explore/v2.1/catalog/datasets/"
    "traces-des-lignes-de-transport-en-commun-idfm/exports/csv?"
    "lang=fr&timezone=Europe%2FBerlin&use_labels=true&delimiter=%3B"
)

OUTPUT_DIR.mkdir(exist_ok=True)

# Vitesse moyenne par mode (km/h)
MODE_SPEED = {
    "Bus": 20,
    "RapidTransit": 35,
    "Metro": 35,
    "RER": 45,
    "Tram": 25
}

# =========================
# Utils
# =========================

def haversine(lon1, lat1, lon2, lat2):
    R = 6371  # km
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + \
        math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2

    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def download_file(url: str, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Téléchargement de {url} vers {dest}")
    request.urlretrieve(url, dest)


def resolve_data_file(cli_path: Optional[str], default_name: str, url: str, label: str) -> Path:
    path = Path(cli_path) if cli_path else Path(default_name)

    if path.exists():
        return path

    print(f"Fichier {label} introuvable à {path}, téléchargement depuis {url}")
    download_file(url, path)
    return path

def parse_shape(value):
    """Supporte WKT ou GeoJSON."""
    if not isinstance(value, str) or not value.strip():
        return None
    txt = value.strip()
    # Essai WKT direct
    try:
        return wkt.loads(txt)
    except Exception:
        pass
    # Essai GeoJSON
    try:
        obj = json.loads(txt)
        if isinstance(obj, str):
            return wkt.loads(obj)
        if isinstance(obj, dict) and obj.get("coordinates"):
            return shape(obj)
    except Exception:
        pass
    return None

def norm_name(name: str) -> str:
    if not isinstance(name, str):
        return ""
    return re.sub(r"\s+", " ", name.strip().lower())

def main():
    parser = argparse.ArgumentParser(description="Génère les CSV Neo4j pour IDFM")
    parser.add_argument("--stops", dest="stops", help="Chemin du CSV des arrêts", default=None)
    parser.add_argument("--routes", dest="routes", help="Chemin du CSV des lignes", default=None)
    args = parser.parse_args()

    stops_path = resolve_data_file(args.stops, STOPS_FILE, STOPS_URL, "stops")
    routes_path = resolve_data_file(args.routes, ROUTES_FILE, ROUTES_URL, "routes")

    stops_df = pd.read_csv(stops_path, sep=";", low_memory=False)
    routes_df = pd.read_csv(routes_path, sep=";", low_memory=False).rename(columns={"ID": "route_id"})
    stops_df["name_key"] = stops_df["stop_name"].apply(norm_name)

    # =========================
    # NODES
    # =========================

    # ================ STATIONS (fusion des quais homonymes proches)
    clusters = []
    stop_to_station = {}

    for name_key, g in stops_df.groupby("name_key"):
        for _, row in g.iterrows():
            assigned = False
            for c in clusters:
                if c["name_key"] != name_key:
                    continue
                if haversine(row.stop_lon, row.stop_lat, c["lon"], c["lat"]) <= MERGE_DISTANCE_KM:
                    # mise à jour du centroïde
                    n = c["count"] + 1
                    c["lon"] = (c["lon"] * c["count"] + row.stop_lon) / n
                    c["lat"] = (c["lat"] * c["count"] + row.stop_lat) / n
                    c["count"] = n
                    stop_to_station[row.stop_id] = c["stationId"]
                    assigned = True
                    break
            if not assigned:
                sid = f"{name_key}_{len([x for x in clusters if x['name_key']==name_key])}"
                clusters.append({
                    "stationId": sid,
                    "name": row.stop_name,
                    "name_key": name_key,
                    "lon": row.stop_lon,
                    "lat": row.stop_lat,
                    "commune": row.Nom_commune,
                    "insee": row.Code_insee,
                    "count": 1
                })
                stop_to_station[row.stop_id] = sid

    stations_nodes = pd.DataFrame(clusters)[["stationId","name","lon","lat","commune","insee"]]
    stations_nodes.to_csv(OUTPUT_DIR / "stations.csv", index=False)

    # Routes (inchangé)
    routes_nodes = (stops_df[[ "route_id","route_long_name","shortName","mode","OperatorName" ]]
        .drop_duplicates()
        .rename(columns={"route_id":"routeId","route_long_name":"longName","OperatorName":"operator"}))
    routes_nodes.to_csv(OUTPUT_DIR / "routes.csv", index=False)

    operators_nodes = routes_nodes[["operator"]].drop_duplicates().rename(columns={"operator":"name"})
    operators_nodes.to_csv(OUTPUT_DIR / "operators.csv", index=False)

    communes_nodes = stations_nodes[["commune","insee"]].drop_duplicates()
    communes_nodes.to_csv(OUTPUT_DIR / "communes.csv", index=False)

    # IN_ROUTE entre Station et Route
    in_route = (
        stops_df[["stop_id","route_id"]]
        .drop_duplicates()
        .assign(stationId=lambda df: df["stop_id"].map(stop_to_station))
        [["stationId","route_id"]]
        .drop_duplicates()
        .rename(columns={"stationId":":START_ID","route_id":":END_ID"})
    )
    in_route["order"] = in_route.groupby(":END_ID").cumcount()
    in_route[":TYPE"] = "IN_ROUTE"
    in_route.to_csv(OUTPUT_DIR / "in_route.csv", index=False)

    operates = routes_nodes.rename(columns={"operator":":START_ID","routeId":":END_ID"})[[":START_ID",":END_ID"]]
    operates[":TYPE"] = "OPERATES"
    operates.to_csv(OUTPUT_DIR / "operates.csv", index=False)

    located_in = stations_nodes.rename(columns={"stationId":":START_ID","commune":":END_ID"})[[":START_ID",":END_ID"]]
    located_in[":TYPE"] = "LOCATED_IN"
    located_in.to_csv(OUTPUT_DIR / "located_in.csv", index=False)

    # ================ NEXT_STOP (stations, aller-retour)
    routes_geom = routes_df[["route_id","Shape"]].drop_duplicates()
    routes_geom["geometry"] = routes_geom["Shape"].apply(parse_shape)
    routes_geom = routes_geom.dropna(subset=["geometry"])
    geom_by_route = dict(zip(routes_geom["route_id"], routes_geom["geometry"]))

    next_stops = []
    MIN_SEGMENT_KM = 0.0005

    for route_id, group in stops_df.groupby("route_id"):
        geom = geom_by_route.get(route_id)
        if geom is None:
            continue
        group = group.sort_values(["stop_lon","stop_lat"]).drop_duplicates(subset=["stop_lon","stop_lat"]).copy()
        group["offset"] = group.apply(lambda r: geom.project(Point(r.stop_lon, r.stop_lat)), axis=1)
        group = group.sort_values("offset").reset_index(drop=True)

        cumulative = 0.0
        for i in range(len(group)-1):
            s1, s2 = group.iloc[i], group.iloc[i+1]
            dist = haversine(s1.stop_lon, s1.stop_lat, s2.stop_lon, s2.stop_lat)
            if dist < MIN_SEGMENT_KM:
                continue
            cumulative += dist
            speed = MODE_SPEED.get(s1.mode, 20)
            a = stop_to_station[s1.stop_id]
            b = stop_to_station[s2.stop_id]
            if a == b:
                continue
            for u, v in [(a,b), (b,a)]:  # aller-retour
                next_stops.append({
                    ":START_ID": u,
                    ":END_ID": v,
                    "routeId": route_id,
                    "segment_index": i,
                    "distance_km": dist,
                    "cumulative_distance_km": cumulative,
                    "synthetic_time_min": (cumulative / speed) * 60
                })

    pd.DataFrame(next_stops).to_csv(OUTPUT_DIR / "next_stop.csv", index=False)

    # ================ TRANSFERS entre stations (proches, lignes disjointes)
    TRANSFER_DISTANCE_THRESHOLD = 0.1
    TRANSFER_PENALTY_MIN = 5

    # routes par station
    station_routes = (
        stops_df.assign(stationId=stops_df["stop_id"].map(stop_to_station))[["stationId","route_id"]]
        .drop_duplicates()
        .groupby("stationId")["route_id"].apply(set).to_dict()
    )

    stations_list = stations_nodes.to_dict(orient="records")
    transfers = []
    for i, s1 in enumerate(stations_list):
        for s2 in stations_list[i+1:]:
            dist = haversine(s1["lon"], s1["lat"], s2["lon"], s2["lat"])
            if dist > TRANSFER_DISTANCE_THRESHOLD:
                continue
            if station_routes.get(s1["stationId"], set()).intersection(station_routes.get(s2["stationId"], set())):
                continue
            transfers.append({":START_ID": s1["stationId"], ":END_ID": s2["stationId"], "distance_km": dist, "penalty_min": TRANSFER_PENALTY_MIN})
            transfers.append({":START_ID": s2["stationId"], ":END_ID": s1["stationId"], "distance_km": dist, "penalty_min": TRANSFER_PENALTY_MIN})

    pd.DataFrame(transfers).to_csv(OUTPUT_DIR / "transfer.csv", index=False)


    print("CSV Neo4j générés dans", OUTPUT_DIR)


if __name__ == "__main__":
    main()
