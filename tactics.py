"""Position-based trap repertoire and tactical search over a persistent UCI engine."""
import argparse
import json
import os
import shutil
from collections import defaultdict

import chess
import chess.engine

# Side setting the trap, illustrative continuation (not necessarily best defence).
LINES = {
    "Легаль": (True, "e4 e5 Nf3 Nc6 Bc4 d6 Nc3 Bg4 h3 Bh5 Nxe5 Bxd1 Bxf7+ Ke7 Nd5#"),
    "Ноев ковчег": (False, "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 d6 d4 b5 Bb3 Nxd4 Nxd4 exd4 Qxd4 c5 Qd5 Be6 Qc6+ Bd7 Qd5 c4"),
    "Ласкер": (False, "d4 d5 c4 e5 dxe5 d4 e3 Bb4+ Bd2 dxe3 Bxb4 exf2+ Ke2 fxg1=N+ Rxg1 Bg4+"),
    "Слоны Горвица (Ласкер — Бауэр)": (True, "f4 d5 e3 Nf6 b3 e6 Bb2 Be7 Bd3 b6 Nc3 Bb7 Nf3 Nbd7 O-O O-O Ne2 c5 Ng3 Qc7 Ne5 Nxe5 Bxe5 Qc6 Qe2 a6 Nh5 Nxh5 Bxh7+ Kxh7 Qxh5+ Kg8 Bxg7 Kxg7 Qg4+ Kh7 Rf3 e5 Rh3+ Qh6 Rxh6+ Kxh6 Qd7"),
    "Удочка": (False, "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Ng4 h3 h5 hxg4 hxg4 Nh2 Qh4 f3 g3"),
    "Венская ловушка": (True, "e4 e5 Nc3 Nf6 f4 exf4 e5 Ng8 Nf3"),
}


def key(board):
    return tuple(board.fen().split()[:4])


BOOK = defaultdict(dict)
for name, (side, line) in LINES.items():
    position = chess.Board()
    for token in line.split():
        move = position.parse_san(token)
        BOOK[key(position)][name] = (move, position.turn == side)
        position.push(move)


def repertoire(board):
    current = BOOK.get(key(board), {})
    avoided = []
    if board.move_stack:
        prev = board.copy(stack=1)
        actual = prev.pop()
        for label, (expected, ours) in BOOK.get(key(prev), {}).items():
            if not ours and actual != expected and label not in current:
                avoided.append(label)
    return current, avoided


def motifs(board, move):
    """Geometric indicators. A target may be defended."""
    us = board.turn
    after = board.copy(stack=False)
    after.push(move)
    tags = []
    targets = after.occupied_co[not us] & ~after.pawns
    hits = set()
    for square in chess.scan_forward(after.occupied_co[us]):
        attacks = after.attacks_mask(square) & targets
        if square == move.to_square:
            if attacks.bit_count() >= 2:
                tags.append("вилка")
        else:
            attacks &= ~board.attacks_mask(square)
            if attacks and after.piece_type_at(square) in (3, 4, 5) and board.piece_at(square):
                tags.append("вскрытая атака")
        hits.update(chess.scan_forward(attacks))
    if len(hits) >= 2:
        tags.append("двойной удар")
    for sq in chess.scan_forward(after.occupied_co[not us]):
        if after.is_pinned(not us, sq) and not board.is_pinned(not us, sq):
            tags.append("связка")
    for reply in after.generate_legal_captures():
        sq = reply.to_square
        if after.piece_type_at(sq) in (2, 3, 4, 5) and (
            sq == move.to_square or not board.is_attacked_by(not us, sq)
        ):
            tags.append("под боем " + after.piece_at(sq).symbol() + " " + chess.square_name(sq))
    return sorted(set(tags))


def prove(board, plies, pv, engine, budget):
    """Return one winning strategy with ALL defences, or None if inconclusive."""
    if board.is_checkmate():
        return {} if plies % 2 == 0 else None
    if plies <= 0 or board.is_game_over() or budget[0] <= 0:
        return None
    budget[0] -= 1
    if plies % 2:
        if not pv:
            if plies == 1:
                for m in board.generate_legal_moves():
                    if board.gives_check(m):
                        child = board.copy(stack=False)
                        child.push(m)
                        if child.is_checkmate():
                            return {m.uci(): {}}
                return None
            pv = engine.analyse(board, chess.engine.Limit(nodes=25000)).get("pv", [])
        moves = pv[:1]
    else:
        if board.can_claim_draw():
            return None
        moves = list(board.legal_moves)
    tree = {}
    for m in moves:
        board.push(m)
        try:
            branch = prove(board, plies - 1, pv[1:] if pv and m == pv[0] else [], engine, budget)
        finally:
            board.pop()
        if branch is None:
            return None
        tree[m.uci()] = branch
    return tree or None


def bait(board, move, engine, nodes):
    """Measure how costly a tempting capture is compared with best defence."""
    child = board.copy()
    child.push(move)
    captures = [m for m in child.generate_legal_captures()
                if child.piece_type_at(m.to_square) in (2, 3, 4, 5)
                and (m.to_square == move.to_square or
                     not board.is_attacked_by(child.turn, m.to_square))]
    if not captures or child.is_game_over():
        return None
    limit = chess.engine.Limit(nodes=max(2000, nodes // 10))
    defence = engine.analyse(child, limit)
    value = lambda i: i["score"].pov(child.turn).score(mate_score=100000)
    for capture in sorted(captures, key=lambda m: -child.piece_type_at(m.to_square))[:2]:
        if capture == defence["pv"][0]:
            continue
        taken = engine.analyse(child, limit, root_moves=[capture])
        if value(defence) - value(taken) >= 150:
            return {"defence": child.san(defence["pv"][0]),
                    "capture": child.san(capture),
                    "punishment": child.variation_san(taken["pv"]),
                    "score_after_capture": str(taken["score"].pov(board.turn))}
    return None


def analyse(board, engine, nodes=500000, tolerance=12):
    if not board.is_valid() or nodes < 1000 or tolerance < 0:
        raise ValueError("Invalid position, node budget or tolerance")
    book, avoided = repertoire(board)
    result = {"deviation": avoided, "lines": list(book)}
    if board.is_game_over():
        return dict(result, move=None, result=board.result())
    limit = chess.engine.Limit(nodes=nodes)
    main = engine.analyse(board, limit)
    candidates = engine.analyse(board, chess.engine.Limit(nodes=nodes // 2), multipv=4)
    preferred = {m for m, ours in book.values() if ours}
    pool = {info["pv"][0] for info in candidates} | preferred | {main["pv"][0]}
    # Compare under one shared search. Keep the deeper PV if it found a win.
    ranked = engine.analyse(board, limit, root_moves=sorted(pool, key=str), multipv=len(pool))
    score = lambda info: info["score"].pov(board.turn)
    best = main
    trap = None
    mates = [i for i in [main, *ranked] if (score(i).mate() or 0) > 0]
    if mates:
        best = min(mates, key=lambda i: score(i).mate())
    elif score(main).is_mate():
        best = max([main, *ranked], key=score)
    elif not score(ranked[0]).is_mate():
        near = [i for i in ranked if not score(i).is_mate()
                and score(ranked[0]).score() - score(i).score() <= tolerance]
        for item in near:
            candidate = item["pv"][0]
            lure = bait(board, candidate, engine, nodes)
            if lure or candidate in preferred:
                best, trap = item, lure
                break
    result["bait"] = trap
    pv = best["pv"]
    move = pv[0]
    distance = score(best).mate()
    result.update(move=move.uci(), san=board.san(move), cp=score(best).score(),
                  mate=distance, pv=board.variation_san(pv), motifs=motifs(board, move),
                  plan=[n for n, (m, ours) in book.items() if ours and m == move],
                  alternatives=[(board.san(i["pv"][0]), str(score(i))) for i in ranked])
    if distance and 1 <= distance <= 5:
        result["proof"] = prove(board.copy(), 2 * distance - 1, pv, engine, [250])
    return result


def start():
    path = os.getenv("STOCKFISH") or shutil.which("stockfish") or "/usr/games/stockfish"
    engine = chess.engine.SimpleEngine.popen_uci(path, timeout=120)
    engine.configure({"Threads": int(os.getenv("THREADS", "1")), "Hash": 128})
    return engine


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=["native", "stockfish"], default="stockfish")
    parser.add_argument("--depth", type=int, default=5, help="native search depth in plies")
    parser.add_argument("--fen", default=chess.STARTING_FEN)
    parser.add_argument("--moves", nargs="*", default=[])
    parser.add_argument("--nodes", type=int, default=500000)
    parser.add_argument("--tolerance", type=int, default=12)
    args = parser.parse_args()
    board = chess.Board(args.fen)
    for token in args.moves:
        board.push_san(token)
    if args.engine == "native":
        from native import Search

        result = Search(args.nodes).run(board, args.depth)
        book, avoided = repertoire(board)
        result.update(lines=list(book), deviation=avoided)
        if result["move"]:
            chosen = chess.Move.from_uci(result["move"])
            result.update(motifs=motifs(board, chosen),
                          plan=[n for n, (m, ours) in book.items() if ours and chosen == m])
    else:
        with start() as engine:
            result = analyse(board, engine, args.nodes, args.tolerance)
    print(json.dumps(result, ensure_ascii=False, indent=2))
