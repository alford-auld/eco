import sys
from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx

DATA_DIR = Path("data")
GRAPH_PATH = DATA_DIR / "ecoregions_graph.graphml"

BIOME_COLORS = {
    "Tropical & Subtropical Moist Broadleaf Forests": "#1b7a2c",
    "Tropical & Subtropical Dry Broadleaf Forests": "#6db33f",
    "Tropical & Subtropical Coniferous Forests": "#3e8948",
    "Temperate Broadleaf & Mixed Forests": "#8fce00",
    "Temperate Conifer Forests": "#005e20",
    "Boreal Forests/Taiga": "#274e13",
    "Tropical & Subtropical Grasslands, Savannas & Shrublands": "#e6a817",
    "Temperate Grasslands, Savannas & Shrublands": "#d4a017",
    "Flooded Grasslands & Savannas": "#6fa8dc",
    "Montane Grasslands & Shrublands": "#b45f06",
    "Tundra": "#a4c2f4",
    "Mediterranean Forests, Woodlands & Scrub": "#cc4125",
    "Deserts & Xeric Shrublands": "#f6b26b",
    "Mangroves": "#0b5394",
    "N/A": "#999999",
}


def extract_neighborhood(G: nx.Graph, start: str, depth: int) -> nx.Graph:
    nodes = {start}
    frontier = {start}
    for _ in range(depth):
        next_frontier = set()
        for n in frontier:
            next_frontier.update(G.neighbors(n))
        next_frontier -= nodes
        nodes.update(next_frontier)
        frontier = next_frontier
    return G.subgraph(nodes).copy()


def get_node_depths(G: nx.Graph, start: str, depth: int) -> dict[str, int]:
    depths = {start: 0}
    frontier = {start}
    for d in range(1, depth + 1):
        next_frontier = set()
        for n in frontier:
            for nb in G.neighbors(n):
                if nb not in depths:
                    depths[nb] = d
                    next_frontier.add(nb)
        frontier = next_frontier
    return depths


def visualize(start_name: str, depth: int):
    G = nx.read_graphml(GRAPH_PATH)

    start_node = None
    for n, d in G.nodes(data=True):
        if d.get("eco_name", "") == start_name:
            start_node = n
            break

    if start_node is None:
        print(f"Ecoregion '{start_name}' not found.")
        print("Available matches:")
        for n, d in G.nodes(data=True):
            name = d.get("eco_name", "")
            if start_name.lower() in name.lower():
                print(f"  - {name}")
        return

    sub = extract_neighborhood(G, start_node, depth)
    node_depths = get_node_depths(G, start_node, depth)

    print(f"Subgraph: {sub.number_of_nodes()} nodes, {sub.number_of_edges()} edges (depth {depth} from '{start_name}')")

    fig, ax = plt.subplots(1, 1, figsize=(18, 14))

    pos = nx.kamada_kawai_layout(sub)

    base_size = 300
    node_sizes = []
    for n in sub.nodes:
        d = node_depths.get(n, depth)
        node_sizes.append(base_size * (depth + 1 - d))

    node_colors = []
    for n in sub.nodes:
        biome = sub.nodes[n].get("biome", "N/A")
        node_colors.append(BIOME_COLORS.get(biome, "#999999"))

    edge_colors = []
    for u, v in sub.edges:
        bu = sub.nodes[u].get("biome", "")
        bv = sub.nodes[v].get("biome", "")
        edge_colors.append("#cccccc" if bu == bv else "#ff6666")

    nx.draw_networkx_edges(sub, pos, ax=ax, edge_color=edge_colors, alpha=0.5, width=1.2)
    nx.draw_networkx_nodes(sub, pos, ax=ax, node_color=node_colors, node_size=node_sizes, edgecolors="white", linewidths=0.8)

    labels = {n: sub.nodes[n].get("eco_name", n) for n in sub.nodes}
    short_labels = {}
    for n, name in labels.items():
        d = node_depths.get(n, depth)
        if d <= 1 or len(name) <= 25:
            short_labels[n] = name
        else:
            short_labels[n] = name[:22] + "..."

    nx.draw_networkx_labels(sub, pos, labels=short_labels, ax=ax, font_size=7, font_weight="bold")

    biomes_present = sorted({sub.nodes[n].get("biome", "N/A") for n in sub.nodes})
    legend_handles = [
        plt.Line2D([0], [0], marker="o", color="w", markerfacecolor=BIOME_COLORS.get(b, "#999"), markersize=10, label=b)
        for b in biomes_present
    ]
    legend_handles.append(plt.Line2D([0], [0], color="#cccccc", linewidth=2, label="Same biome edge"))
    legend_handles.append(plt.Line2D([0], [0], color="#ff6666", linewidth=2, label="Cross-biome edge"))
    ax.legend(handles=legend_handles, loc="upper left", fontsize=8, framealpha=0.9)

    ax.set_title(f"Ecoregion neighborhood: {start_name} (depth={depth})", fontsize=14, fontweight="bold")
    ax.axis("off")
    plt.tight_layout()

    out_path = DATA_DIR / f"neighborhood_{start_name.replace(' ', '_')}_d{depth}.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    print(f"Saved to {out_path}")
    plt.show()


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "Uruguayan savanna"
    d = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    visualize(name, d)
