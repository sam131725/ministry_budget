"""Charts, the graph picture and follow-up suggestions. No model calls."""
import re

import networkx as nx
import plotly.graph_objects as go

from . import db, graph_rag

# Validated categorical slots 1-3 (blue, orange, aqua), one per node type
COLORS = {"ministry": "#257de0", "department": "#f47230", "head": "#00b894"}
NAMES = {"ministry": "Ministry", "department": "Department", "head": "Account head"}
YEARS = [("2024-25", "actual", "2024-25 actual"),
         ("2025-26", "budget_estimate", "2025-26 budget"),
         ("2025-26", "revised_estimate", "2025-26 revised"),
         ("2026-27", "budget_estimate", "2026-27 budget")]


def ministries():
    """(name, total in crore), largest first."""
    return db.run_sql("SELECT ministry, ROUND(SUM(total_cr), 2) AS total FROM india_ministry_allocation "
                      "GROUP BY ministry ORDER BY total DESC")["rows"]


def _bars(labels, values, horizontal):
    x, y = (values, labels) if horizontal else (labels, values)
    value = "x" if horizontal else "y"
    figure = go.Figure(go.Bar(x=x, y=y, orientation="h" if horizontal else "v",
                              marker={"color": COLORS["ministry"], "cornerradius": 4},
                              hovertemplate=f"%{{{'y' if horizontal else 'x'}}}<br>Rs %{{{value}:,.0f}} crore<extra></extra>"))
    figure.update_layout(margin={"l": 0, "r": 10, "t": 10, "b": 0}, bargap=0.3,
                         height=max(320, 28 * len(labels)) if horizontal else 340)
    if horizontal:
        figure.update_yaxes(autorange="reversed", automargin=True)
        figure.update_xaxes(title="Rs crore, 2026-27 budget estimate", tickformat=",.0f")
    else:
        figure.update_yaxes(title="Rs crore", rangemode="tozero", tickformat=",.0f")
    return figure


def allocation_chart(rows):
    return _bars([r[0] for r in rows], [r[1] for r in rows], horizontal=True)


def trend(ministry):
    conn = db.connect()
    values = []
    for year, kind, _ in YEARS:
        values.append(conn.execute(
            "SELECT SUM(h.amount_cr) FROM india_head_expenditure h "
            "JOIN india_ministry_allocation a ON a.demand_no = h.demand_no "
            "WHERE a.ministry = ? AND h.fiscal_year = ? AND h.estimate_type = ?",
            (ministry, year, kind)).fetchone()[0] or 0)
    conn.close()
    return [y[2] for y in YEARS], values


def trend_chart(ministry):
    return _bars(*trend(ministry), horizontal=False)


def ministry_graph(ministry, heads_per_department=5):
    """The part of the knowledge graph around one ministry, as an interactive figure."""
    graph = graph_rag.build_graph()
    root = f"ministry:{ministry}"
    keep = [root]
    for department in graph.successors(root):
        heads = sorted(graph.out_edges(department, data=True), key=lambda e: e[2]["amount_cr"], reverse=True)
        keep += [department, *(head for _, head, _ in heads[:heads_per_department])]
    part = graph.subgraph(keep)
    place = nx.spring_layout(part.to_undirected(), weight=None, seed=7, iterations=200)   # same picture every time

    lines_x, lines_y = [], []
    for a, b in part.edges:
        lines_x += [place[a][0], place[b][0], None]
        lines_y += [place[a][1], place[b][1], None]
    figure = go.Figure(go.Scatter(x=lines_x, y=lines_y, mode="lines", hoverinfo="skip",
                                  line={"width": 1, "color": "#9c9c9c"}, showlegend=False))

    for kind, color in COLORS.items():
        nodes = [n for n in part if part.nodes[n]["kind"] == kind]
        if not nodes:
            continue
        hover, labels = [], []
        for node in nodes:
            data = part.nodes[node]
            if kind == "ministry":
                detail = f"{part.out_degree(node)} department(s)"
            elif kind == "department":
                detail = f"Rs {data['total_cr']:,.0f} crore (net)"
            else:   # an account head can be shared by several departments
                detail = "<br>".join(f"{part.nodes[d]['name']}: Rs {e['amount_cr']:,.0f} crore"
                                     for d, _, e in part.in_edges(node, data=True))
            hover.append(f"<b>{data['name']}</b><br>{detail}")
            name = re.sub(r"^(Department|Ministry) (of|for) ", "", data["name"]) if kind == "department" else data["name"]
            limit = 22 if kind == "head" else 40
            labels.append(name if len(name) <= limit else name[:limit - 2] + "...")
        figure.add_trace(go.Scatter(
            x=[place[n][0] for n in nodes], y=[place[n][1] for n in nodes], mode="markers+text",
            name=NAMES[kind], text=labels, textposition="top center", textfont={"size": 11}, cliponaxis=False, hovertext=hover, hoverinfo="text",
            marker={"size": {"ministry": 26, "department": 18, "head": 11}[kind], "color": color}))
    figure.update_layout(height=520, margin={"l": 0, "r": 0, "t": 10, "b": 0},
                         legend={"orientation": "h"}, dragmode="pan")
    figure.update_xaxes(visible=False, range=[-1.3, 1.3])     # room for labels at the edges
    figure.update_yaxes(visible=False)
    return figure


def follow_ups(question, reply):
    """Rule-based next questions, so they cost no API quota."""
    asked, answered = question.lower(), reply.lower()
    names = [m for m, _ in ministries()]
    found = next((m for m in names if graph_rag.short_name(m) in asked), None) \
        or next((m for m in names if graph_rag.short_name(m) in answered), None)
    if found:
        short = found.split(" of ", 1)[-1]
        options = [f"Which departments come under the {found}, and how much does each get?",
                   f"How has spending by the {found} changed since 2024-25?",
                   f"What does the budget speech say about {short}?"]
    else:
        options = ["Which five ministries have the largest allocation in 2026-27?",
                   "What is India's fiscal deficit for 2026-27?",
                   "What did the budget speech announce for infrastructure?"]
    return [o for o in options if o.lower() != asked]
