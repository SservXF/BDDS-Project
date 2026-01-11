import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Optional
from urllib import request
from shapely import wkt
from shapely.ops import nearest_points
from shapely.geometry import shape, Point
from shapely.geometry import Point, LineString
from shapely.ops import nearest_points
import re

import pandas as pd

# =========================
# Config
# =========================

STOPS_FILE = "stops_routes.csv"
ROUTES_FILE = "routes_shapes.csv"
OUTPUT_DIR = Path("neo4j_csv")
PLATFORM_MERGE_DISTANCE_KM = 0.001  # 1 m pour fusionner les quais d'un même stop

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
    "RapidTransit": 38,
    "Metro": 32,
    "LocalTrain": 45,
    "Tramway": 22,
    "Funicular": 12,
    "RailShuttle": 40,
    "regionalRail": 50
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

def project_stop_on_line(stop_point, line):
    projected = line.project(stop_point)
    return projected


def first_not_null(series: pd.Series):
    non_null = series.dropna()
    if not non_null.empty:
        return non_null.iloc[0]
    return series.iloc[0] if len(series) else None


def merge_close_platforms(stops_df: pd.DataFrame, distance_km: float = PLATFORM_MERGE_DISTANCE_KM) -> pd.DataFrame:
    if stops_df.empty:
        return stops_df

    df = stops_df.copy().reset_index(drop=True)
    df["_group_key"] = (
        df["stop_name"].fillna("").str.strip().str.lower()
        + "|"
        + df["Code_insee"].fillna("").astype(str)
    )

    parent = list(range(len(df)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra == rb:
            return
        if ra < rb:
            parent[rb] = ra
        else:
            parent[ra] = rb

    for _, group in df.groupby("_group_key"):
        idxs = group.index.to_list()
        if len(idxs) < 2:
            continue
        for i in range(len(idxs) - 1):
            idx_i = idxs[i]
            lon_i = df.at[idx_i, "stop_lon"]
            lat_i = df.at[idx_i, "stop_lat"]
            for j in range(i + 1, len(idxs)):
                idx_j = idxs[j]
                dist = haversine(
                    lon_i,
                    lat_i,
                    df.at[idx_j, "stop_lon"],
                    df.at[idx_j, "stop_lat"]
                )
                if dist <= distance_km:
                    union(idx_i, idx_j)

    components = defaultdict(list)
    for idx in range(len(df)):
        components[find(idx)].append(idx)

    merged_quays = sum(max(0, len(members) - 1) for members in components.values())

    for members in components.values():
        canonical_id = df.loc[members, "stop_id"].iloc[0]
        mean_lat = df.loc[members, "stop_lat"].mean()
        mean_lon = df.loc[members, "stop_lon"].mean()
        for idx in members:
            df.at[idx, "stop_id"] = canonical_id
            df.at[idx, "stop_lat"] = mean_lat
            df.at[idx, "stop_lon"] = mean_lon

    if merged_quays:
        print(f"Fusion de {merged_quays} quais trop proches (< {distance_km * 1000:.0f} m)")

    return df.drop(columns="_group_key")

def main():
    parser = argparse.ArgumentParser(description="Génère les CSV Neo4j pour IDFM")
    parser.add_argument("--stops", dest="stops", help="Chemin du CSV des arrêts", default=None)
    parser.add_argument("--routes", dest="routes", help="Chemin du CSV des lignes", default=None)
    args = parser.parse_args()

    stops_path = resolve_data_file(args.stops, STOPS_FILE, STOPS_URL, "stops")
    routes_path = resolve_data_file(args.routes, ROUTES_FILE, ROUTES_URL, "routes")

    stops_df = pd.read_csv(stops_path, sep=";", low_memory=False)
    stops_df = merge_close_platforms(stops_df)
    routes_df = pd.read_csv(routes_path, sep=";", low_memory=False)

    # =========================
    # NODES
    # =========================

    # ---- Stops
    stops_nodes = (
        stops_df
        .groupby("stop_id", as_index=False)
        .agg({
            "stop_name": first_not_null,
            "stop_lat": "mean",
            "stop_lon": "mean",
            "Nom_commune": first_not_null,
            "Code_insee": first_not_null
        })
        .rename(columns={
            "stop_id": "stopId",
            "stop_name": "name",
            "stop_lat": "lat",
            "stop_lon": "lon",
            "Nom_commune": "commune",
            "Code_insee": "insee"
        })
    )

    stop_station_ids = (
        stops_nodes["name"].astype(str)
        + "_"
        + stops_nodes["insee"].fillna("").astype(str)
    )
    stop_station_map = dict(zip(stops_nodes["stopId"], stop_station_ids))

    stops_nodes.to_csv(OUTPUT_DIR / "stops.csv", index=False)

    # ---- Stations (regroupement des stops par nom + commune + insee)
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
        station_id = stop_station_map.get(s["stopId"])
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


    # ---- Mapping route -> mode (pour calcul du temps)
    route_mode = (
        stops_df[["route_id", "mode"]]
        .drop_duplicates()
        .set_index("route_id")["mode"]
        .to_dict()
    )

    # =========================
    # NEXT_STOP from shapes
    # =========================

    next_rows = []
    existing_next_edges = set()
    same_station_pairs = set()

    for _, route in routes_df.iterrows():
        route_id = route["ID"]

        if pd.isna(route["Shape"]):
            continue

        shape_json = json.loads(route["Shape"])

        if shape_json.get("type") != "MultiLineString":
            continue

        route_stops = stops_df[stops_df["route_id"] == route_id]
        if route_stops.empty:
            continue

        for branch_id, coords in enumerate(shape_json["coordinates"]):
            line = LineString(coords)

            projected_stops = []

            for _, stop in route_stops.iterrows():
                stop_point = Point(stop["stop_lon"], stop["stop_lat"])
                nearest = nearest_points(stop_point, line)[1]

                dist_km = haversine(
                    stop["stop_lon"], stop["stop_lat"],
                    nearest.x, nearest.y
                )

                if dist_km < 0.001:  # 1 mètre
                    proj = line.project(stop_point)
                    projected_stops.append({
                        "stop_id": stop["stop_id"],
                        "lat": stop["stop_lat"],
                        "lon": stop["stop_lon"],
                        "proj": proj
                    })

            if len(projected_stops) < 2:
                continue

            projected_stops.sort(key=lambda x: x["proj"])

            branch_pairs = {
                (projected_stops[idx]["stop_id"], projected_stops[idx + 1]["stop_id"])
                for idx in range(len(projected_stops) - 1)
                if projected_stops[idx]["stop_id"] != projected_stops[idx + 1]["stop_id"]
            }

            for i in range(len(projected_stops) - 1):
                a = projected_stops[i]
                b = projected_stops[i + 1]

                if a["stop_id"] == b["stop_id"]:
                    continue

                station_a = stop_station_map.get(a["stop_id"])
                station_b = stop_station_map.get(b["stop_id"])
                if station_a and station_b and station_a == station_b:
                    same_station_pairs.add(tuple(sorted((a["stop_id"], b["stop_id"]))))
                    continue

                dist = haversine(
                    a["lon"], a["lat"],
                    b["lon"], b["lat"]
                )

                mode = route_mode.get(route_id, "Bus")
                speed = MODE_SPEED.get(mode, 20)  # km/h par défaut

                synthetic_time_min = (dist / speed) * 60

                segment = {
                    "from": a["stop_id"],
                    "to": b["stop_id"],
                    "routeId": route_id,
                    "segment_index": i,
                    "mode": mode,
                    "distance_km": dist,
                    "time_min": synthetic_time_min
                }

                edge_key = (route_id, segment["from"], segment["to"])
                if edge_key in existing_next_edges:
                    continue

                next_rows.append(segment)
                existing_next_edges.add(edge_key)

                reverse_key = (route_id, segment["to"], segment["from"])
                if (segment["to"], segment["from"]) in branch_pairs and reverse_key not in existing_next_edges:
                    rev_segment = segment.copy()
                    rev_segment["from"], rev_segment["to"] = segment["to"], segment["from"]
                    next_rows.append(rev_segment)
                    existing_next_edges.add(reverse_key)

    next_stop_df = pd.DataFrame(next_rows)

    # Pour une même ligne, on ne garde qu'un NEXT_STOP par couple (from, to)
    # en conservant la distance minimale
    next_stop_df = (
        next_stop_df
        .sort_values("distance_km")
        .drop_duplicates(subset=["from", "to", "routeId"])
    )

    next_stop_df.to_csv(OUTPUT_DIR / "next_stop.csv", index=False)

    # =========================
    # TRANSFER generation
    # =========================

    TRANSFER_DISTANCE_THRESHOLD = 0.4  # km (400 mètres)
    WALK_SPEED_KMH = 5  # vitesse à pied moyenne

    transfers = []
    transfer_edges = set()

    # Préparer un mapping stop -> routes
    stop_routes = (
        stops_df[["stop_id", "route_id"]]
        .drop_duplicates()
        .groupby("stop_id")["route_id"]
        .apply(set)
        .to_dict()
    )

    stops_list = stops_nodes.to_dict(orient="records")
    stop_coords = (
        stops_nodes
        .drop_duplicates(subset="stopId", keep="first")
        .set_index("stopId")[["lat", "lon"]]
        .to_dict("index")
    )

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

            # Temps de marche en minutes
            penalty_min = (dist / WALK_SPEED_KMH) * 60

            transfers.append({
                ":START_ID": s1["stopId"],
                ":END_ID": s2["stopId"],
                "distance_km": dist,
                "time_min": penalty_min
            })

            # relation inverse (graphe orienté)
            transfers.append({
                ":START_ID": s2["stopId"],
                ":END_ID": s1["stopId"],
                "distance_km": dist,
                "time_min": penalty_min
            })

            transfer_edges.add((s1["stopId"], s2["stopId"]))
            transfer_edges.add((s2["stopId"], s1["stopId"]))

    for stop_a, stop_b in same_station_pairs:
        coords_a = stop_coords.get(stop_a)
        coords_b = stop_coords.get(stop_b)
        if not coords_a or not coords_b:
            continue

        dist = haversine(
            coords_a["lon"], coords_a["lat"],
            coords_b["lon"], coords_b["lat"]
        )

        penalty_min = (dist / WALK_SPEED_KMH) * 60

        for start_id, end_id in ((stop_a, stop_b), (stop_b, stop_a)):
            if (start_id, end_id) in transfer_edges:
                continue

            transfers.append({
                ":START_ID": start_id,
                ":END_ID": end_id,
                "distance_km": dist,
                "time_min": penalty_min
            })
            transfer_edges.add((start_id, end_id))

    transfer_df = pd.DataFrame(transfers)
    transfer_df.to_csv(OUTPUT_DIR / "transfer.csv", index=False)

    print(f"{len(transfer_df)} relations TRANSFER générées")


    print("CSV Neo4j générés dans", OUTPUT_DIR)


if __name__ == "__main__":
    main()
