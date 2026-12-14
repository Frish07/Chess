"""Reproducible UCI matches with paired openings and fixed sample size."""
import argparse
from contextlib import contextmanager, ExitStack
import json
import math
from pathlib import Path
import platform
import random

import chess
import chess.engine
import chess.pgn

from build import ROOT, sha256


MODES = ("Classic", "Enhanced", "Tactical", "Trap", "Deep_Analysis", "Experimental", "Ultimate")


@contextmanager
def engine(path, verify=False, hash_mb=16, mode=None):
    with chess.engine.SimpleEngine.popen_uci(str(Path(path).resolve()), timeout=60) as client:
        client.configure({"Threads": 1, "Hash": hash_mb, "SyzygyPath": "<empty>"})
        option = "FrishFish Verify Fail High"
        if option in client.options:
            client.configure({option: verify})
        elif verify:
            raise ValueError(f"{path} does not expose {option}")
        if mode:
            client.configure({"FrishFish Mode": mode})
        yield client


def load_openings(path):
    openings = []
    with path.open(encoding="utf-8") as stream:
        while game := chess.pgn.read_game(stream):
            board = game.end().board()
            if game.errors or not board.is_valid() or board.chess960 or board.is_game_over():
                raise ValueError(f"Invalid opening: {game.headers}")
            openings.append(board)
    return openings


def play(engines, opening, candidate_color, limits, max_plies):
    board = opening.copy()
    token = object()
    totals = [0, 0]
    for _ in range(max_plies):
        if board.is_game_over(claim_draw=True):
            break
        side = int(board.turn == candidate_color)
        result = engines[side].play(board, limits[side], game=token,
                                    info=chess.engine.INFO_BASIC)
        totals[side] += result.info.get("nodes", 0)
        board.push(result.move)
    outcome = board.outcome(claim_draw=True)
    label = outcome.result() if outcome else "*"
    score = None if not outcome else (
        0.5 if outcome.winner is None else float(outcome.winner == candidate_color))
    game = chess.pgn.Game.from_board(board)
    game.headers["Result"] = label
    game.headers["White"] = engines[int(candidate_color)].id["name"]
    game.headers["Black"] = engines[int(not candidate_color)].id["name"]
    game.headers["Termination"] = outcome.termination.name if outcome else "ply limit"
    return score, game, totals


def elo(probability):
    if probability in (0, 1):
        # JSON has no portable representation for infinite Elo.
        return None
    return 400 * math.log10(probability / (1 - probability))


def summarize(scores, pairs):
    wdl = dict(zip(("wins", "draws", "losses"), (scores.count(x) for x in (1, .5, 0))))
    result = {"wdl": wdl, "complete_pairs": len(pairs)}
    if not scores:
        return result
    rate = {key: count / len(scores) for key, count in wdl.items()}
    result["wdl_rates"] = rate
    if len(scores) == len(pairs) * 2:
        mean = sum(pairs) / len(pairs)
        # Hoeffding interval for independent bounded opening pairs. No IID games assumption.
        radius = math.sqrt(math.log(40) / (2 * len(pairs)))
        interval = [max(0, mean - radius), min(1, mean + radius)]
        result.update(score=mean, elo=elo(mean), score_ci95_hoeffding=interval,
                      elo_ci95=[elo(x) for x in interval])
    return result


def main(args):
    openings = load_openings(args.openings)
    if not 1 <= args.pairs <= len(openings):
        raise ValueError(f"Choose between 1 and {len(openings)} opening pairs")
    if min(args.budget, args.candidate_multiplier, args.max_plies, args.hash_mb) <= 0:
        raise ValueError("Budgets, Hash and ply limit must be positive")
    random.Random(args.seed).shuffle(openings)
    openings = openings[:args.pairs]
    values = [args.budget, round(args.budget * args.candidate_multiplier)]
    if not values[1]:
        raise ValueError("Candidate budget rounds to zero")
    limits = [chess.engine.Limit(nodes=x) if args.unit == "nodes"
              else chess.engine.Limit(time=x / 1000) for x in values]
    args.out.mkdir(parents=True, exist_ok=False)
    scores, pairs, games = [], [], []
    with ExitStack() as stack:
        engines = [stack.enter_context(engine(args.baseline, hash_mb=args.hash_mb)),
                   stack.enter_context(engine(args.candidate, args.verify, args.hash_mb, args.mode))]
        meta = {"engines": [e.id for e in engines],
                "binary_sha256": [sha256(p) for p in (args.baseline, args.candidate)],
                "openings_sha256": sha256(args.openings), "seed": args.seed,
                "platform": platform.platform(), "chess_version": chess.__version__,
                "budgets": values, "unit": args.unit, "verify": args.verify,
                "mode": args.mode or "Classic", "threads": 1, "hash_mb": args.hash_mb,
                "max_plies": args.max_plies}
        with (args.out / "games.pgn").open("w", encoding="utf-8") as pgn:
            for index, opening in enumerate(openings, 1):
                pair = []
                for color in (chess.WHITE, chess.BLACK):
                    score, game, totals = play(engines, opening, color, limits, args.max_plies)
                    pair.append(score)
                    if score is not None:
                        scores.append(score)
                    games.append({"pair": index, "candidate": chess.COLOR_NAMES[color],
                                  "result": game.headers["Result"], "nodes": totals})
                    print(game, file=pgn, end="\n\n", flush=True)
                if None not in pair:
                    pairs.append(sum(pair) / 2)
                print(f"pair {index}/{args.pairs}: {pair}", flush=True)
    summary = summarize(scores, pairs) if len(scores) == len(games) else summarize(scores, [])
    report = dict(settings=meta, games=games, unfinished=len(games) - len(scores), **summary)
    report["complete_pairs"] = len(pairs)
    (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--mode", choices=MODES, help="Candidate FrishFish UCI mode")
    parser.add_argument("--pairs", type=int, default=8)
    parser.add_argument("--openings", type=Path, default=ROOT / "data/openings.pgn")
    parser.add_argument("--seed", type=int, default=190)
    parser.add_argument("--unit", choices=["nodes", "ms"], default="nodes")
    parser.add_argument("--budget", type=int, default=15000)
    parser.add_argument("--candidate-multiplier", type=float, default=1)
    parser.add_argument("--hash-mb", type=int, default=16)
    parser.add_argument("--max-plies", type=int, default=450)
    main(parser.parse_args())
