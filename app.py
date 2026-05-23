import asyncio
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import unquote_plus

import geopandas as gpd
import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from shapely.geometry import Point

DATA_DIR = Path("data")
SHAPEFILE_DIR = DATA_DIR / "Ecoregions2017"
KEEP_COLUMNS = ["ECO_NAME", "BIOME_NAME", "REALM", "COLOR", "ECO_ID", "geometry"]

ecoregions_gdf: gpd.GeoDataFrame | None = None
nominatim_lock = asyncio.Lock()
last_nominatim_call = 0.0


def load_ecoregions() -> gpd.GeoDataFrame:
    shp_files = list(SHAPEFILE_DIR.rglob("*.shp"))
    if not shp_files:
        raise FileNotFoundError(f"No .shp file found in {SHAPEFILE_DIR}")
    gdf = gpd.read_file(shp_files[0])
    gdf = gdf[KEEP_COLUMNS].copy()
    gdf["geometry"] = gdf["geometry"].make_valid()
    _ = gdf.sindex
    return gdf


@asynccontextmanager
async def lifespan(app: FastAPI):
    global ecoregions_gdf
    print("Loading ecoregion shapefile...")
    ecoregions_gdf = load_ecoregions()
    print(f"Loaded {len(ecoregions_gdf)} ecoregion polygons.")
    yield


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


def parse_google_maps_url(url: str) -> tuple[str, str]:
    match = re.search(r"/dir/(.+)", url)
    if not match:
        raise ValueError("URL does not contain a /dir/ path")
    parts = match.group(1).strip("/").split("/")
    places = [
        unquote_plus(p.replace("+", " "))
        for p in parts
        if not p.startswith("@") and not p.startswith("data=")
    ]
    if len(places) < 2:
        raise ValueError("Could not extract origin and destination from URL")
    return places[0], places[-1]


COORD_PATTERN = re.compile(r"^-?\d+\.?\d*\s*,\s*-?\d+\.?\d*$")


async def geocode(place: str) -> dict:
    if COORD_PATTERN.match(place.strip()):
        lat, lon = [float(x.strip()) for x in place.split(",")]
        return {"name": place.strip(), "lat": lat, "lon": lon}

    global last_nominatim_call
    async with nominatim_lock:
        elapsed = time.monotonic() - last_nominatim_call
        if elapsed < 1.0:
            await asyncio.sleep(1.0 - elapsed)

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": place, "format": "json", "limit": 1},
                headers={"User-Agent": "EcoRouteApp/1.0 (local use)"},
            )
            resp.raise_for_status()
            last_nominatim_call = time.monotonic()

    results = resp.json()
    if not results:
        raise ValueError(f"Could not geocode '{place}'")
    r = results[0]
    return {"name": r.get("display_name", place), "lat": float(r["lat"]), "lon": float(r["lon"])}


async def get_osrm_route(
    origin_lon: float, origin_lat: float, dest_lon: float, dest_lat: float
) -> dict:
    url = (
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{origin_lon},{origin_lat};{dest_lon},{dest_lat}"
        f"?overview=full&geometries=geojson"
    )
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, timeout=30.0)
        resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise ValueError(f"OSRM error: {data.get('code', 'unknown')}")
    return data["routes"][0]


def intersect_route_with_ecoregions(
    route_coords: list[list[float]], gdf: gpd.GeoDataFrame
) -> tuple[list[dict], list[dict]]:
    points = [Point(lon, lat) for lon, lat in route_coords]
    points_gdf = gpd.GeoDataFrame(
        {"point_idx": range(len(points))},
        geometry=points,
        crs="EPSG:4326",
    )

    joined = gpd.sjoin(points_gdf, gdf, how="left", predicate="within")
    joined = joined.sort_values("point_idx")
    joined = joined.drop_duplicates(subset="point_idx", keep="first")

    segments: list[dict] = []
    current_eco = None
    current_segment_coords: list[list[float]] = []
    current_meta: dict = {}

    for _, row in joined.iterrows():
        idx = int(row["point_idx"])
        eco = row.get("ECO_NAME")
        if isinstance(eco, float):
            eco = None

        if eco != current_eco and current_eco is not None:
            segments.append({**current_meta, "coordinates": current_segment_coords})
            current_segment_coords = []

        if eco is not None:
            current_eco = eco
            current_meta = {
                "eco_name": eco,
                "biome": row.get("BIOME_NAME", ""),
                "realm": row.get("REALM", ""),
                "color": row.get("COLOR", "#999999"),
            }
        elif current_eco is None:
            current_meta = {
                "eco_name": "Unknown",
                "biome": "",
                "realm": "",
                "color": "#999999",
            }

        current_segment_coords.append(route_coords[idx])

    if current_segment_coords:
        segments.append({**current_meta, "coordinates": current_segment_coords})

    ecoregions: list[dict] = []
    seen_sequence: list[str] = []
    order = 0
    for seg in segments:
        name = seg["eco_name"]
        if name == "Unknown":
            continue
        if not seen_sequence or seen_sequence[-1] != name:
            seen_sequence.append(name)
            order += 1
            ecoregions.append({
                "eco_name": name,
                "biome": seg["biome"],
                "realm": seg["realm"],
                "color": seg["color"],
                "order": order,
            })

    return segments, ecoregions


@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.get("/api/route")
async def route(
    origin: str | None = Query(None),
    destination: str | None = Query(None),
    url: str | None = Query(None),
):
    if url:
        try:
            origin, destination = parse_google_maps_url(url)
        except ValueError as e:
            raise HTTPException(400, str(e))

    if not origin or not destination:
        raise HTTPException(400, "Provide origin and destination, or a Google Maps URL")

    try:
        origin_geo = await geocode(origin)
        dest_geo = await geocode(destination)
    except ValueError as e:
        raise HTTPException(400, str(e))

    try:
        route_data = await get_osrm_route(
            origin_geo["lon"], origin_geo["lat"],
            dest_geo["lon"], dest_geo["lat"],
        )
    except ValueError as e:
        raise HTTPException(502, f"Routing failed: {e}")

    coords = route_data["geometry"]["coordinates"]
    distance_km = route_data["distance"] / 1000
    duration_hours = route_data["duration"] / 3600

    segments, ecoregions = intersect_route_with_ecoregions(coords, ecoregions_gdf)

    return {
        "origin": origin_geo,
        "destination": dest_geo,
        "route_distance_km": round(distance_km, 1),
        "route_duration_hours": round(duration_hours, 1),
        "segments": segments,
        "ecoregions": ecoregions,
    }


WIKI_API = "https://en.wikipedia.org/api/rest_v1/page/summary"

WIKI_TITLE_OVERRIDES = {
    "Espinal": "Argentine_Espinal",
}


@app.get("/api/ecoregion/{name}")
async def ecoregion_info(name: str):
    wiki_title = WIKI_TITLE_OVERRIDES.get(name, name).replace(" ", "_")
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{WIKI_API}/{wiki_title}",
            headers={"User-Agent": "EcoRouteApp/1.0 (local use)"},
            follow_redirects=True,
            timeout=10.0,
        )
    if resp.status_code != 200:
        raise HTTPException(404, f"No Wikipedia article found for '{name}'")
    data = resp.json()
    return {
        "title": data.get("title", name),
        "summary": data.get("extract", ""),
        "thumbnail": data.get("thumbnail", {}).get("source"),
        "image": data.get("originalimage", {}).get("source"),
        "wiki_url": data.get("content_urls", {}).get("desktop", {}).get("page"),
    }


if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
