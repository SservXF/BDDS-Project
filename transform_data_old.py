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

def main():
    parser = argparse.ArgumentParser(description="Génère les CSV Neo4j pour IDFM")
    parser.add_argument("--stops", dest="stops", help="Chemin du CSV des arrêts", default=None)
    parser.add_argument("--routes", dest="routes", help="Chemin du CSV des lignes", default=None)
    args = parser.parse_args()

    stops_path = resolve_data_file(args.stops, STOPS_FILE, STOPS_URL, "stops")
    routes_path = resolve_data_file(args.routes, ROUTES_FILE, ROUTES_URL, "routes")

    stops_df = pd.read_csv(stops_path, sep=";", low_memory=False)
    routes_df = pd.read_csv(routes_path, sep=";", low_memory=False)

    # =========================
    # NODES
    # =========================

    # ---- Stops
    stops_nodes = (
        stops_df[[
            "stop_id",
            "stop_name",
            "stop_lat",
            "stop_lon",
            "Nom_commune",
            "Code_insee"
        ]]
        .drop_duplicates()
        .rename(columns={
            "stop_id": "stopId",
            "stop_name": "name",
            "stop_lat": "lat",
            "stop_lon": "lon",
            "Nom_commune": "commune",
            "Code_insee": "insee"
        })
    )

    stops_nodes.to_csv(OUTPUT_DIR / "stops.csv", index=False)

    # ---- Stations (regroupement des stops par nom + commune)
    stations = (
        stops_nodes
        .groupby(["name", "commune", "insee"])
        .agg({
            "lat": "mean",
            "lon": "mean"
        })
        .reset_index()
    )

    stations["stationId"] = (
        stations["name"].astype(str)
        + "_"
        + stations["insee"].fillna("").astype(str)
    )

    stations.to_csv(OUTPUT_DIR / "stations.csv", index=False)

    # ---- Routes
    routes_nodes = (
        stops_df[[
            "route_id",
            "route_long_name",
            "shortName",
            "mode",
            "OperatorName"
        ]]
        .drop_duplicates()
        .rename(columns={
            "route_id": "routeId",
            "route_long_name": "longName",
            "shortName": "shortName",
            "mode": "mode",
            "OperatorName": "operator"
        })
    )

    routes_nodes.to_csv(OUTPUT_DIR / "routes.csv", index=False)

    # ---- Operators
    operators_nodes = (
        routes_nodes[["operator"]]
        .drop_duplicates()
        .rename(columns={"operator": "name"})
    )

    operators_nodes.to_csv(OUTPUT_DIR / "operators.csv", index=False)

    # ---- Communes
    communes_nodes = (
        stops_nodes[["commune", "insee"]]
        .drop_duplicates()
    )

    communes_nodes.to_csv(OUTPUT_DIR / "communes.csv", index=False)

    # =========================
    # RELATIONS
    # =========================

    # ---- Stop PART_OF Station
    stop_station = []

    for _, s in stops_nodes.iterrows():
        station_id = f"{s['name']}_{s['insee']}"
        stop_station.append({
            ":START_ID": s["stopId"],
            ":END_ID": station_id
        })

    pd.DataFrame(stop_station).to_csv(
        OUTPUT_DIR / "stop_part_of_station.csv",
        index=False
    )


    # ---- Stop IN Route
    in_route = (
        stops_df[[
            "stop_id",
            "route_id"
        ]]
        .drop_duplicates()
        .rename(columns={
            "stop_id": ":START_ID",
            "route_id": ":END_ID"
        })
    )

    in_route["order"] = (
        in_route
        .groupby(":END_ID")
        .cumcount()
    )

    in_route[":TYPE"] = "IN_ROUTE"

    in_route.to_csv(OUTPUT_DIR / "in_route.csv", index=False)

    # ---- Operator OPERATES Route
    operates = (
        routes_nodes
        .rename(columns={
            "operator": ":START_ID",
            "routeId": ":END_ID"
        })[[":START_ID", ":END_ID"]]
    )

    operates[":TYPE"] = "OPERATES"
    operates.to_csv(OUTPUT_DIR / "operates.csv", index=False)

    # ---- Stop LOCATED_IN Commune
    located_in = (
        stops_nodes
        .rename(columns={
            "stopId": ":START_ID",
            "commune": ":END_ID"
        })[[":START_ID", ":END_ID"]]
    )

    located_in[":TYPE"] = "LOCATED_IN"
    located_in.to_csv(OUTPUT_DIR / "located_in.csv", index=False)

    # =========================
    # NEXT_STOP from shapes
    # =========================

    next_stops = []

    for route_id, group in stops_df.groupby("route_id"):
        group = group.sort_values(["stop_lat", "stop_lon"])

        cumulative_dist = 0.0

        for i in range(len(group) - 1):
            s1 = group.iloc[i]
            s2 = group.iloc[i + 1]

            dist = haversine(
                s1["stop_lon"], s1["stop_lat"],
                s2["stop_lon"], s2["stop_lat"]
            )

            cumulative_dist += dist

            speed = MODE_SPEED.get(s1["mode"], 20)

            next_stops.append({
                ":START_ID": s1["stop_id"],
                ":END_ID": s2["stop_id"],
                "routeId": route_id,
                "segment_index": i,
                "distance_km": dist,
                "cumulative_distance_km": cumulative_dist,
                "synthetic_time_min": (cumulative_dist / speed) * 60
            })

    next_stop_df = pd.DataFrame(next_stops)
    next_stop_df.to_csv(OUTPUT_DIR / "next_stop.csv", index=False)

    # =========================
    # TRANSFER generation
    # =========================

    TRANSFER_DISTANCE_THRESHOLD = 0.2  # km (200 mètres)
    TRANSFER_PENALTY_MIN = 5  # minutes

    transfers = []

    # Préparer un mapping stop -> routes
    stop_routes = (
        stops_df[["stop_id", "route_id"]]
        .drop_duplicates()
        .groupby("stop_id")["route_id"]
        .apply(set)
        .to_dict()
    )

    stops_list = stops_nodes.to_dict(orient="records")

    for i, s1 in enumerate(stops_list):
        for s2 in stops_list[i + 1:]:

            # Distance géographique
            dist = haversine(
                s1["lon"], s1["lat"],
                s2["lon"], s2["lat"]
            )

            if dist > TRANSFER_DISTANCE_THRESHOLD:
                continue

            routes1 = stop_routes.get(s1["stopId"], set())
            routes2 = stop_routes.get(s2["stopId"], set())

            # Pas de transfert si mêmes lignes
            if routes1.intersection(routes2):
                continue

            transfers.append({
                ":START_ID": s1["stopId"],
                ":END_ID": s2["stopId"],
                "distance_km": dist,
                "penalty_min": TRANSFER_PENALTY_MIN
            })

            # relation inverse (graphe orienté)
            transfers.append({
                ":START_ID": s2["stopId"],
                ":END_ID": s1["stopId"],
                "distance_km": dist,
                "penalty_min": TRANSFER_PENALTY_MIN
            })

    transfer_df = pd.DataFrame(transfers)
    transfer_df.to_csv(OUTPUT_DIR / "transfer.csv", index=False)

    print(f"{len(transfer_df)} relations TRANSFER générées")


    print("CSV Neo4j générés dans", OUTPUT_DIR)


if __name__ == "__main__":
    main()
