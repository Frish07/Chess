"""Measure move quality against labels and a higher-budget, cold UCI reference."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean

import chess
import chess.engine

from build import ROOT, sha256
from compare import MODES, engine


def position(case):
    board = chess.Board(case.get("fen", chess.STARTING_FEN))
    for move in case.get("moves", "").split():
        board.push_san(move)
    if not board.is_valid() or board.is_game_over():
        raise ValueError(f"Invalid fixture {case['id']}")
    for move in case.get("best", []):
        board.parse_uci(move)
    return board


def search(client, board, nodes, root=None, depth=None):
    info = client.analyse(board, chess.engine.Limit(nodes=nodes, depth=depth),
                          root_moves=[root] if root else None, game=object())
    score = info["score"].pov(board.turn)
    return {"move": info["pv"][0].uci(), "score_cp": score.score(), "mate": score.mate(),
            "depth": info["depth"], "nodes": info.get("nodes"), "seconds": info.get("time")}


def evaluate(engine_path, verify, oracle_path, suite, nodes, depths, oracle_nodes, mode=None):
    fixtures = json.loads(suite.read_text(encoding="utf-8"))
    results = []
    with engine(engine_path, verify, mode=mode) as candidate, engine(oracle_path) as oracle:
        for case in fixtures:
            board = position(case)
            shallow, deep = [search(candidate, board, nodes, depth=d) for d in depths]
            ref = search(oracle, board, oracle_nodes)
            played = None if deep["move"] == ref["move"] else search(
                oracle, board, oracle_nodes, root=board.parse_uci(deep["move"]))
            played = ref if played is None else played
            cp_pair = ref["score_cp"], played["score_cp"]
            loss = None if None in cp_pair else max(0, cp_pair[0] - cp_pair[1])
            mate_in = case.get("mate")
            allowed_mate = (ref["mate"] or 0) >= 0 and (played["mate"] or 0) < 0
            wobble = (abs(shallow["score_cp"] - deep["score_cp"]) if
                      shallow["score_cp"] is not None and deep["score_cp"] is not None else None)
            label = case.get("best")
            results.append({
                "id": case["id"], "category": case["category"], "shallow": shallow, "deep": deep,
                "reference": ref, "reference_for_move": played,
                "cp_loss": loss, "blunder": allowed_mate or (loss is not None and loss >= 150),
                "label_hit": deep["move"] in label if label else None,
                "mate_hit": (deep["mate"] == mate_in and played["mate"] == mate_in
                             if mate_in is not None else None),
                "reference_within_30cp": (loss <= 30 if loss is not None else
                                           ref["mate"] == played["mate"]),
                "cp_drift": wobble, "move_changed": shallow["move"] != deep["move"],
                "mate_score_changed": shallow["mate"] != deep["mate"],
            })
    return results


def summarize(results):
    groups = defaultdict(list)
    for result in results:
        groups[result["category"]].append(result)
    groups["all"] = results
    metrics = {}
    for category, rows in groups.items():
        stats = {"positions": len(rows), "blunders": sum(row["blunder"] for row in rows),
                 "move_changes": sum(row["move_changed"] for row in rows),
                 "mate_score_changes": sum(row["mate_score_changed"] for row in rows)}
        for key in ("cp_loss", "label_hit", "mate_hit", "reference_within_30cp", "cp_drift"):
            applicable = [row[key] for row in rows if row[key] is not None]
            stats[key] = {"n": len(applicable), "mean": mean(applicable) if applicable else None}
        metrics[category] = stats
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--positions", type=Path, default=ROOT / "data/positions.json")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--mode", choices=MODES, help="Candidate FrishFish UCI mode")
    parser.add_argument("--nodes", type=int, default=50000)
    parser.add_argument("--depths", nargs=2, type=int, default=[8, 16])
    parser.add_argument("--reference-nodes", type=int, default=300000)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not 0 < args.depths[0] < args.depths[1] or not 0 < args.nodes < args.reference_nodes:
        parser.error("Use increasing positive depths and a higher reference node budget")
    rows = evaluate(args.candidate, args.verify, args.reference, args.positions, args.nodes,
                    args.depths, args.reference_nodes, args.mode)
    report = {"settings": {"candidate": sha256(args.candidate), "reference": sha256(args.reference),
                           "positions_sha256": sha256(args.positions), "nodes": args.nodes,
                           "depths": args.depths, "reference_nodes": args.reference_nodes,
                           "verify": args.verify, "mode": args.mode or "Classic", "threads": 1, "hash_mb": 16},
              "metrics": summarize(rows), "positions": rows}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(json.dumps(report["metrics"], indent=2))
