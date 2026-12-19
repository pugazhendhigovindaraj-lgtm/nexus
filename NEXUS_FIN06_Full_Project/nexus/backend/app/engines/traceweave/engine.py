from collections import deque
from typing import Dict, List, Set
import networkx as nx
from sqlalchemy.orm import Session

from app.models.entities import Transaction, Account


def build_directed_graph(db: Session, scenario_id: str) -> nx.DiGraph:
    G = nx.DiGraph()
    accounts = db.query(Account).filter(Account.scenario_id == scenario_id).all()
    for a in accounts:
        G.add_node(
            a.id,
            bank_id=a.bank_id,
            account_category=a.account_category,
            display_name=a.display_name,
        )

    txs = db.query(Transaction).filter(Transaction.scenario_id == scenario_id).all()
    for tx in txs:
        if G.has_edge(tx.sender_id, tx.receiver_id):
            edge = G[tx.sender_id][tx.receiver_id]
            edge["total_amount"] += tx.amount
            edge["tx_count"] += 1
            edge["tx_ids"].append(tx.id)
            edge["timestamps"].append(tx.timestamp.isoformat())
        else:
            G.add_edge(
                tx.sender_id,
                tx.receiver_id,
                total_amount=tx.amount,
                tx_count=1,
                tx_ids=[tx.id],
                timestamps=[tx.timestamp.isoformat()],
                cross_bank=tx.sender_bank_id != tx.receiver_bank_id,
            )
    return G


def trace_flows(db: Session, scenario_id: str, start_account_id: str, direction: str = "forward", max_depth: int = 3) -> Dict:
    G = build_directed_graph(db, scenario_id)
    if start_account_id not in G:
        raise ValueError(f"Account '{start_account_id}' not found in scenario '{scenario_id}'")

    # Cycle-aware BFS path reconstruction
    paths: List[List[str]] = []
    visited_nodes: Set[str] = {start_account_id}
    edges_seen: List[Dict] = []
    queue = deque([(start_account_id, [start_account_id])])

    while queue:
        current, path = queue.popleft()
        if len(path) - 1 >= max_depth:
            continue

        neighbors = G.successors(current) if direction == "forward" else G.predecessors(current)
        for nxt in neighbors:
            if nxt in path:
                continue  # Cycle protection
            new_path = path + [nxt]
            paths.append(new_path)
            visited_nodes.add(nxt)
            src, dst = (current, nxt) if direction == "forward" else (nxt, current)
            edge_data = G[src][dst]
            edges_seen.append({
                "source": src,
                "target": dst,
                "total_amount": round(edge_data["total_amount"], 2),
                "tx_count": edge_data["tx_count"],
                "cross_bank": edge_data["cross_bank"],
                "tx_ids": edge_data["tx_ids"][:10],
            })
            queue.append((nxt, new_path))

    return {
        "scenario_id": scenario_id,
        "start_account_id": start_account_id,
        "direction": direction,
        "max_depth": max_depth,
        "reachable_accounts": sorted(list(visited_nodes)),
        "path_count": len(paths),
        "paths": paths[:50],
        "edges": edges_seen[:120],
    }


def compute_account_graph_metrics(G: nx.DiGraph, db: Session, scenario_id: str) -> Dict[str, Dict]:
    txs = db.query(Transaction).filter(Transaction.scenario_id == scenario_id).all()
    in_txs: Dict[str, List[Transaction]] = {}
    out_txs: Dict[str, List[Transaction]] = {}
    for tx in txs:
        in_txs.setdefault(tx.receiver_id, []).append(tx)
        out_txs.setdefault(tx.sender_id, []).append(tx)

    metrics: Dict[str, Dict] = {}
    for node_id in G.nodes():
        ins = in_txs.get(node_id, [])
        outs = out_txs.get(node_id, [])
        in_amt = sum(t.amount for t in ins)
        out_amt = sum(t.amount for t in outs)
        unique_senders = len({t.sender_id for t in ins})
        unique_receivers = len({t.receiver_id for t in outs})
        cross_bank_count = sum(1 for t in (ins + outs) if t.sender_bank_id != t.receiver_bank_id)

        # Rapid pass-through velocity: shortest delta (minutes) between an incoming and outgoing tx
        rapid_hops = 0
        for itx in ins:
            for otx in outs:
                delta_min = (otx.timestamp - itx.timestamp).total_seconds() / 60.0
                if 0 <= delta_min <= 120:
                    rapid_hops += 1

        in_out_ratio = round(in_amt / out_amt, 3) if out_amt > 0 else (99.0 if in_amt > 0 else 0.0)
        all_txs = ins + outs
        avg_amt = round(sum(t.amount for t in all_txs) / len(all_txs), 2) if all_txs else 0.0
        business_hours_tx = sum(1 for t in all_txs if 8 <= t.timestamp.hour <= 21)
        bh_ratio = round(business_hours_tx / len(all_txs), 3) if all_txs else 1.0

        metrics[node_id] = {
            "in_count": len(ins),
            "out_count": len(outs),
            "total_count": len(all_txs),
            "in_amount": round(in_amt, 2),
            "out_amount": round(out_amt, 2),
            "avg_amount": avg_amt,
            "unique_senders": unique_senders,
            "unique_receivers": unique_receivers,
            "cross_bank_count": cross_bank_count,
            "rapid_hops": rapid_hops,
            "in_out_ratio": in_out_ratio,
            "business_hours_ratio": bh_ratio,
            "tx_ids": [t.id for t in all_txs[:20]],
        }
    return metrics
