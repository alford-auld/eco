from collections import Counter
from pathlib import Path

import networkx as nx

DATA_DIR = Path("data")
GRAPH_PATH = DATA_DIR / "ecoregions_graph.graphml"


def label(G: nx.Graph, node: str) -> str:
    return G.nodes[node].get("eco_name", node)


def load_graph() -> nx.Graph:
    G = nx.read_graphml(GRAPH_PATH)
    print(f"Loaded graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges\n")
    return G


def top_n(items: list[tuple[str, float]], n: int = 10) -> list[tuple[str, float]]:
    return sorted(items, key=lambda x: x[1], reverse=True)[:n]


def print_ranked(title: str, items: list[tuple[str, float]], fmt: str = ".4f"):
    print(f"\n  {title}:")
    for i, (name, val) in enumerate(items, 1):
        print(f"    {i:>2}. {name:<55} {val:{fmt}}")


def basic_stats(G: nx.Graph):
    print("=" * 70)
    print("BASIC STATISTICS")
    print("=" * 70)
    print(f"  Nodes:              {G.number_of_nodes()}")
    print(f"  Edges:              {G.number_of_edges()}")
    print(f"  Density:            {nx.density(G):.6f}")
    print(f"  Self-loops:         {nx.number_of_selfloops(G)}")

    degrees = [d for _, d in G.degree()]
    print(f"  Degree min/avg/max: {min(degrees)} / {sum(degrees)/len(degrees):.1f} / {max(degrees)}")

    deg_counts = Counter(degrees)
    print(f"\n  Degree distribution (top 10 most common):")
    for deg, count in sorted(deg_counts.items(), key=lambda x: x[1], reverse=True)[:10]:
        bar = "█" * count
        print(f"    deg {deg:>3}: {count:>4}  {bar}")

    isolates = list(nx.isolates(G))
    print(f"\n  Isolated nodes (degree 0): {len(isolates)}")
    if isolates:
        names = [label(G, n) for n in isolates[:15]]
        print(f"    Examples: {', '.join(names)}")
        if len(isolates) > 15:
            print(f"    ... and {len(isolates) - 15} more")


def connectivity(G: nx.Graph):
    print("\n" + "=" * 70)
    print("CONNECTIVITY")
    print("=" * 70)

    components = sorted(nx.connected_components(G), key=len, reverse=True)
    print(f"  Connected components: {len(components)}")

    comp_sizes = Counter(len(c) for c in components)
    print(f"\n  Component size distribution:")
    for size, count in sorted(comp_sizes.items(), reverse=True):
        print(f"    Size {size:>4}: {count} component(s)")

    giant = G.subgraph(components[0]).copy()
    print(f"\n  --- Giant component ---")
    print(f"  Nodes: {giant.number_of_nodes()} ({giant.number_of_nodes()*100/G.number_of_nodes():.1f}% of total)")
    print(f"  Edges: {giant.number_of_edges()}")
    print(f"  Diameter: ", end="", flush=True)
    diameter = nx.diameter(giant)
    print(diameter)
    print(f"  Radius:   {nx.radius(giant)}")
    print(f"  Avg shortest path length: {nx.average_shortest_path_length(giant):.2f}")

    center = nx.center(giant)
    print(f"\n  Center nodes ({len(center)}):")
    for n in center[:20]:
        print(f"    - {label(G, n)} (degree {giant.degree(n)})")
    if len(center) > 20:
        print(f"    ... and {len(center) - 20} more")

    periphery = nx.periphery(giant)
    print(f"\n  Periphery nodes ({len(periphery)}):")
    for n in periphery[:20]:
        print(f"    - {label(G, n)} (degree {giant.degree(n)})")
    if len(periphery) > 20:
        print(f"    ... and {len(periphery) - 20} more")

    return giant


def centrality_analysis(G: nx.Graph, giant: nx.Graph):
    print("\n" + "=" * 70)
    print("CENTRALITY MEASURES (giant component)")
    print("=" * 70)

    print("\n  Computing degree centrality...")
    dc = nx.degree_centrality(giant)
    print_ranked("Degree centrality", [(label(G, n), v) for n, v in top_n(list(dc.items()))])

    print("\n  Computing betweenness centrality...")
    bc = nx.betweenness_centrality(giant)
    print_ranked("Betweenness centrality", [(label(G, n), v) for n, v in top_n(list(bc.items()))])

    print("\n  Computing closeness centrality...")
    cc = nx.closeness_centrality(giant)
    print_ranked("Closeness centrality", [(label(G, n), v) for n, v in top_n(list(cc.items()))])

    print("\n  Computing eigenvector centrality...")
    try:
        ec = nx.eigenvector_centrality(giant, max_iter=1000)
        print_ranked("Eigenvector centrality", [(label(G, n), v) for n, v in top_n(list(ec.items()))])
    except nx.PowerIterationFailedConvergence:
        print("    (did not converge)")

    print("\n  Computing PageRank...")
    pr = nx.pagerank(giant)
    print_ranked("PageRank", [(label(G, n), v) for n, v in top_n(list(pr.items()))])


def clustering_analysis(G: nx.Graph, giant: nx.Graph):
    print("\n" + "=" * 70)
    print("CLUSTERING")
    print("=" * 70)

    avg_clustering = nx.average_clustering(giant)
    print(f"  Average clustering coefficient: {avg_clustering:.4f}")
    print(f"  Transitivity:                   {nx.transitivity(giant):.4f}")

    clust = nx.clustering(giant)
    print_ranked(
        "Highest clustering coefficient (degree >= 3)",
        [(label(G, n), v) for n, v in top_n([(n, v) for n, v in clust.items() if giant.degree(n) >= 3])],
    )


def biome_realm_analysis(G: nx.Graph):
    print("\n" + "=" * 70)
    print("BIOME & REALM STRUCTURE")
    print("=" * 70)

    biome_counts = Counter(G.nodes[n].get("biome", "?") for n in G.nodes)
    print(f"\n  Biomes ({len(biome_counts)}):")
    for biome, count in biome_counts.most_common():
        print(f"    {count:>4}  {biome}")

    realm_counts = Counter(G.nodes[n].get("realm", "?") for n in G.nodes)
    print(f"\n  Realms ({len(realm_counts)}):")
    for realm, count in realm_counts.most_common():
        print(f"    {count:>4}  {realm}")

    cross_biome = 0
    cross_realm = 0
    for u, v in G.edges():
        if G.nodes[u].get("biome") != G.nodes[v].get("biome"):
            cross_biome += 1
        if G.nodes[u].get("realm") != G.nodes[v].get("realm"):
            cross_realm += 1

    print(f"\n  Cross-biome edges: {cross_biome} / {G.number_of_edges()} ({cross_biome*100/G.number_of_edges():.1f}%)")
    print(f"  Cross-realm edges: {cross_realm} / {G.number_of_edges()} ({cross_realm*100/G.number_of_edges():.1f}%)")

    biome_subgraphs = {}
    for n in G.nodes:
        b = G.nodes[n].get("biome", "?")
        biome_subgraphs.setdefault(b, []).append(n)

    print(f"\n  Biome subgraph stats:")
    print(f"    {'Biome':<50} {'Nodes':>5} {'Edges':>5} {'Density':>8} {'Components':>10}")
    for biome, nodes in sorted(biome_subgraphs.items(), key=lambda x: len(x[1]), reverse=True):
        sg = G.subgraph(nodes)
        print(
            f"    {biome:<50} {sg.number_of_nodes():>5} {sg.number_of_edges():>5}"
            f" {nx.density(sg):>8.4f} {nx.number_connected_components(sg):>10}"
        )


def bridges_and_cuts(G: nx.Graph, giant: nx.Graph):
    print("\n" + "=" * 70)
    print("BRIDGES & ARTICULATION POINTS (giant component)")
    print("=" * 70)

    bridges = list(nx.bridges(giant))
    print(f"  Bridges (edges whose removal disconnects): {len(bridges)}")
    for u, v in bridges[:15]:
        print(f"    {label(G, u)}  <-->  {label(G, v)}")
    if len(bridges) > 15:
        print(f"    ... and {len(bridges) - 15} more")

    aps = list(nx.articulation_points(giant))
    print(f"\n  Articulation points (nodes whose removal disconnects): {len(aps)}")
    aps_sorted = sorted(aps, key=lambda n: giant.degree(n), reverse=True)
    for n in aps_sorted[:15]:
        print(f"    - {label(G, n)} (degree {giant.degree(n)})")
    if len(aps) > 15:
        print(f"    ... and {len(aps) - 15} more")


def community_detection(G: nx.Graph, giant: nx.Graph):
    print("\n" + "=" * 70)
    print("COMMUNITY DETECTION (giant component, Louvain)")
    print("=" * 70)

    communities = nx.community.louvain_communities(giant, seed=42)
    print(f"  Communities found: {len(communities)}")
    modularity = nx.community.modularity(giant, communities)
    print(f"  Modularity: {modularity:.4f}")

    print(f"\n  Top communities by size:")
    for i, comm in enumerate(sorted(communities, key=len, reverse=True)[:10], 1):
        biomes = Counter(G.nodes[n].get("biome", "?") for n in comm)
        realms = Counter(G.nodes[n].get("realm", "?") for n in comm)
        top_biome = biomes.most_common(1)[0][0]
        top_realm = realms.most_common(1)[0][0]
        print(f"    Community {i}: {len(comm)} nodes, dominant biome: {top_biome}, dominant realm: {top_realm}")


def main():
    G = load_graph()
    basic_stats(G)
    giant = connectivity(G)
    centrality_analysis(G, giant)
    clustering_analysis(G, giant)
    biome_realm_analysis(G)
    bridges_and_cuts(G, giant)
    community_detection(G, giant)
    print("\n" + "=" * 70)
    print("DONE")
    print("=" * 70)


if __name__ == "__main__":
    main()
