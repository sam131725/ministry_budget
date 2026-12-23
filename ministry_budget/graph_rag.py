"""Graph RAG: a knowledge graph linking ministries, departments, account heads and speech passages.

ministry -> department -> account head (amount)        from the official tables
passage  -> ministry/department it names               from name matching, so approximate
"""
import re
from functools import lru_cache

import networkx as nx

from . import db


def short_name(name):
    return re.sub(r"^(the )?(ministry|department) (of|for) ", "", name.lower()).strip()


@lru_cache(maxsize=1)
def build_graph():
    graph = nx.DiGraph()
    rows = db.run_sql("SELECT demand_no, ministry, department, total_cr FROM india_ministry_allocation")["rows"]
    departments = {}
    for demand, ministry, department, total in rows:
        m, d = f"ministry:{ministry}", f"department:{department}"
        graph.add_node(m, kind="ministry", name=ministry)
        graph.add_node(d, kind="department", name=department, total_cr=total)
        graph.add_edge(m, d, relation="has_department")
        departments[demand] = d

    conn = db.connect()    # more rows than run_sql's cap
    heads = conn.execute(
        "SELECT demand_no, major_head, MAX(head_name), ROUND(SUM(amount_cr), 2) "
        "FROM india_head_expenditure WHERE fiscal_year='2026-27' AND estimate_type='budget_estimate' "
        "GROUP BY demand_no, major_head").fetchall()
    conn.close()
    for demand, code, name, amount in heads:
        if demand in departments:
            graph.add_node(f"head:{code}", kind="head", name=name, code=code)
            graph.add_edge(departments[demand], f"head:{code}", relation="spends_under", amount_cr=amount)

    entities = [(n, short_name(a["name"])) for n, a in graph.nodes(data=True)
                if a["kind"] in ("ministry", "department")]
    for passage in db.all_passages():
        node = f"passage:{passage['id']}"
        text = passage["text"].lower()
        for entity, alias in entities:
            if re.search(rf"\b{re.escape(alias)}\b", text):
                graph.add_node(node, kind="passage", **passage)
                graph.add_edge(node, entity, relation="mentions")
    return graph


def explore(name):
    """Return what is connected to the best matching ministry or department."""
    graph = build_graph()
    wanted = short_name(name)
    matches = sorted(
        (n for n, a in graph.nodes(data=True)
         if a["kind"] in ("ministry", "department") and wanted and wanted in short_name(a["name"])),
        key=lambda n: (len(short_name(graph.nodes[n]["name"])), graph.nodes[n]["kind"] != "ministry"))
    if not matches:
        return {"error": f"No ministry or department matches {name!r}"}

    node = matches[0]
    kind = graph.nodes[node]["kind"]
    if kind == "ministry":
        ministry, members = node, list(graph.successors(node))
    else:
        ministry = next(p for p in graph.predecessors(node) if graph.nodes[p]["kind"] == "ministry")
        members = [node]

    departments = []
    for d in members:
        heads = sorted(graph.out_edges(d, data=True), key=lambda e: e[2]["amount_cr"], reverse=True)[:5]
        departments.append({
            "department": graph.nodes[d]["name"], "total_cr": graph.nodes[d]["total_cr"],
            "largest_heads": [{
                "code": graph.nodes[h]["code"], "head": graph.nodes[h]["name"], "amount_cr": e["amount_cr"],
                "also_used_by_departments": graph.in_degree(h) - 1,
            } for _, h, e in heads]})

    passages = {p for n in [ministry, *members] for p in graph.predecessors(n)
                if graph.nodes[p]["kind"] == "passage"}
    passages = sorted(passages, key=lambda p: graph.nodes[p]["id"])[:4]
    return {"matched": graph.nodes[node]["name"], "ministry": graph.nodes[ministry]["name"],
            "year": "2026-27 budget estimates", "departments": departments,
            "speech_passages": [{k: graph.nodes[p][k] for k in ("source", "page", "text")} for p in passages],
            "other_matches": [graph.nodes[n]["name"] for n in matches[1:4]]}
