# vibe-eco-regions

Ecoregion analysis and exploration tools built on the [WWF Ecoregions 2017](https://ecoregions.appspot.com/) dataset.

## Ecoregion Route Explorer

A local web app that shows which ecoregions a driving route passes through.

### Running

```bash
uv run python app.py
# Open http://127.0.0.1:8000
```

### Usage

Provide a route in any of these ways:

- **City names** — type origin and destination (e.g., "Berlin" and "Rome")
- **Coordinates** — type lat/lon pairs (e.g., "48.8566, 2.3522")
- **Click on the map** — click the pin button next to an input, then click the map
- **Google Maps URL** — paste a directions URL (e.g., `https://www.google.com/maps/dir/Paris/Madrid/`)

The app geocodes via Nominatim, routes via OSRM, and intersects the route with ecoregion polygons. No API keys needed.

## Graph Pipeline

Build an adjacency graph of ecoregions from the shapefile:

```bash
uv run python main.py
```

Downloads the shapefile (~150 MB), computes which ecoregions share borders, and saves the graph to `data/ecoregions_graph.graphml` and `data/ecoregions_adjacency.json`.

## Analysis

Run graph analytics (centrality, clustering, community detection, bridges):

```bash
uv run python analyze.py
```

## Visualization

Visualize the neighborhood of a specific ecoregion:

```bash
uv run python visualize.py "Uruguayan savanna" 3
```

Arguments: ecoregion name and BFS depth (default: 3).

## Setup

Requires Python 3.12+. Install dependencies:

```bash
uv sync
```
