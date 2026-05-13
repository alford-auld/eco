import json
import zipfile
from pathlib import Path

import geopandas as gpd
import networkx as nx
import requests

DATA_DIR = Path("data")
ZIP_PATH = DATA_DIR / "Ecoregions2017.zip"
SHAPEFILE_DIR = DATA_DIR / "Ecoregions2017"
GRAPH_PATH = DATA_DIR / "ecoregions_graph.graphml"
ADJACENCY_JSON_PATH = DATA_DIR / "ecoregions_adjacency.json"

DOWNLOAD_URL = "https://storage.googleapis.com/teow2016/Ecoregions2017.zip"


def download_shapefile():
    if ZIP_PATH.exists():
        print("Shapefile zip already downloaded.")
        return
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    print("Downloading ecoregions shapefile (~150 MB)...")
    resp = requests.get(DOWNLOAD_URL, stream=True)
    resp.raise_for_status()
    total = int(resp.headers.get("content-length", 0))
    downloaded = 0
    with open(ZIP_PATH, "wb") as f:
        for chunk in resp.iter_content(chunk_size=1 << 20):
            f.write(chunk)
            downloaded += len(chunk)
            if total:
                pct = downloaded * 100 // total
                print(f"\r  {downloaded >> 20} / {total >> 20} MB ({pct}%)", end="", flush=True)
    print()


def extract_shapefile():
    if SHAPEFILE_DIR.exists():
        print("Shapefile already extracted.")
        return
    print("Extracting shapefile...")
    with zipfile.ZipFile(ZIP_PATH) as zf:
        zf.extractall(SHAPEFILE_DIR)


def load_ecoregions() -> gpd.GeoDataFrame:
    shp_files = list(SHAPEFILE_DIR.rglob("*.shp"))
    if not shp_files:
        raise FileNotFoundError(f"No .shp file found in {SHAPEFILE_DIR}")
    print(f"Loading {shp_files[0]}...")
    gdf = gpd.read_file(shp_files[0])
    print(f"Loaded {len(gdf)} ecoregion polygons.")
    return gdf


EXCLUDED_ECOREGIONS = {"Rock and Ice"}


def build_adjacency_graph(gdf: gpd.GeoDataFrame) -> nx.Graph:
    print("Repairing and simplifying geometries...")
    gdf = gdf.copy()
    gdf = gdf[~gdf["ECO_NAME"].isin(EXCLUDED_ECOREGIONS)].reset_index(drop=True)
    print(f"Dropped {len(EXCLUDED_ECOREGIONS)} excluded ecoregion(s), {len(gdf)} remaining.")
    gdf["geometry"] = gdf["geometry"].make_valid()
    gdf["geometry"] = gdf["geometry"].simplify(tolerance=0.01, preserve_topology=True)

    print("Building spatial index and computing adjacency (this may take a few minutes)...")
    sindex = gdf.sindex
    G = nx.Graph()

    for idx, row in gdf.iterrows():
        eco_name = row.get("ECO_NAME", str(idx))
        biome = row.get("BIOME_NAME", "")
        realm = row.get("REALM", "")
        eco_id = row.get("ECO_ID", idx)
        G.add_node(
            str(eco_id),
            eco_name=str(eco_name),
            biome=str(biome),
            realm=str(realm),
        )

    edges_found = 0
    n = len(gdf)
    for i in range(n):
        if (i + 1) % 50 == 0 or i == n - 1:
            print(f"\r  Processing region {i + 1}/{n} ({edges_found} edges found)", end="", flush=True)

        geom_i = gdf.geometry.iloc[i]
        eco_id_i = str(gdf.iloc[i].get("ECO_ID", i))
        candidates = sindex.query(geom_i, predicate="intersects")

        for j in candidates:
            if j <= i:
                continue
            eco_id_j = str(gdf.iloc[j].get("ECO_ID", j))
            if not G.has_edge(eco_id_i, eco_id_j):
                G.add_edge(eco_id_i, eco_id_j)
                edges_found += 1

    print()
    return G


def save_graph(G: nx.Graph):
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    nx.write_graphml(G, GRAPH_PATH)
    print(f"Saved GraphML to {GRAPH_PATH}")

    adjacency = {}
    for node in G.nodes:
        eco_name = G.nodes[node].get("eco_name", node)
        neighbors = [G.nodes[n].get("eco_name", n) for n in G.neighbors(node)]
        adjacency[eco_name] = sorted(neighbors)

    with open(ADJACENCY_JSON_PATH, "w") as f:
        json.dump(adjacency, f, indent=2, ensure_ascii=False)
    print(f"Saved adjacency JSON to {ADJACENCY_JSON_PATH}")


def print_stats(G: nx.Graph):
    print("\n=== Ecoregion Graph Stats ===")
    print(f"Nodes (ecoregions): {G.number_of_nodes()}")
    print(f"Edges (shared borders): {G.number_of_edges()}")
    print(f"Connected components: {nx.number_connected_components(G)}")
    degrees = [d for _, d in G.degree()]
    if degrees:
        print(f"Avg degree: {sum(degrees) / len(degrees):.1f}")
        max_deg_node = max(G.nodes, key=lambda n: G.degree(n))
        print(f"Most connected: {G.nodes[max_deg_node].get('eco_name', max_deg_node)} ({G.degree(max_deg_node)} neighbors)")


def main():
    download_shapefile()
    extract_shapefile()
    gdf = load_ecoregions()
    G = build_adjacency_graph(gdf)
    save_graph(G)
    print_stats(G)


if __name__ == "__main__":
    main()
