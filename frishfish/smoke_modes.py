"""Integration and regression checks for the FrishFish UCI modes."""
import argparse
from pathlib import Path

import chess
import chess.engine

from compare import MODES, ROOT, engine, load_openings
from export_traps import export

LEGAL = "e4 e5 Nf3 Nc6 Bc4 d6 Nc3 Bg4 h3 Bh5 Nxe5"


def position(moves):
    board = chess.Board()
    for move in moves.split():
        board.push_san(move)
    return board


def run(client, mode, board, limit, root_moves=None):
    client.configure({"FrishFish Mode": mode})
    with client.analysis(board, limit, root_moves=root_moves, game=object()) as analysis:
        messages = [i["string"] for i in analysis if i.get("string", "").startswith("FrishFish")]
        move = analysis.wait().move
        assert move in board.legal_moves, (mode, board.fen(), move)
        return move, analysis.info, messages


def forced_mate(board, attacker, plies):
    """Exhaustive independent check with python-chess for the short fixture."""
    if board.is_checkmate():
        return board.turn != attacker
    if not plies or board.is_game_over(claim_draw=True):
        return False

    def continuations():
        for move in list(board.legal_moves):
            board.push(move)
            try:
                result = forced_mate(board, attacker, plies - 1)
            finally:
                board.pop()
            yield result

    return (any if board.turn == attacker else all)(continuations())


def check(binary):
    assert export() == (ROOT / "cpp/frishfish_trap_book.inc").read_text(encoding="utf-8")
    with engine(binary) as client:
        assert set(client.options["FrishFish Mode"].var) == set(MODES)
        target = position(LEGAL + " Bxd1")
        for mode in ("Tactical", "Ultimate"):
            move, info, messages = run(client, mode, target, chess.engine.Limit(depth=5))
            assert info["score"].pov(target.turn).mate() == 2, (mode, info)
            assert any("mate proof plies 3" in text for text in messages), messages
            child = target.copy()
            child.push(move)
            assert forced_mate(child, target.turn, 2)

        client.configure({"FrishFish Mate Moves": 5, "FrishFish Research Nodes": 250000})
        for fen, distance in (
            ("8/8/Q7/8/8/8/5K2/3k4 w - - 0 1", 3),
            ("8/8/8/K7/8/8/1k6/4Q3 w - - 0 1", 4),
            ("8/8/4K3/5Q2/8/8/k7/8 w - - 0 1", 5),
        ):
            _, info, messages = run(client, "Tactical", chess.Board(fen), chess.engine.Limit(depth=12))
            assert info["score"].white().mate() == distance, info
            assert any(f"mate proof plies {2 * distance - 1} " in text for text in messages), messages
        client.configure({"FrishFish Mate Moves": 3, "FrishFish Research Nodes": 12000})

        # A forced root move excludes the mate. Never return an unauthorised move,
        # even when the unrestricted position has a proof.
        other = target.parse_san("Nxd1")
        move, _, messages = run(client, "Tactical", target, chess.engine.Limit(depth=3), [other])
        assert move == other
        assert not any("mate proof plies" in text for text in messages), messages

        _, info, messages = run(client, "Tactical", chess.Board(), chess.engine.Limit(nodes=500))
        used = [int(s.split()[-1]) for s in messages if "mate proof inconclusive" in s]
        assert used and used[0] <= 100 and info["nodes"] >= used[0], messages

        before = position(LEGAL.rsplit(" ", 1)[0])
        move, _, messages = run(client, "Trap", before, chess.engine.Limit(depth=12))
        assert move == before.parse_san("Nxe5")
        assert any("trap Legal safe" in s for s in messages), messages
        excluded = before.parse_san("Be2")
        move, _, messages = run(client, "Trap", before, chess.engine.Limit(depth=8), [excluded])
        assert move == excluded
        assert any("trap Legal not selected" in s for s in messages), messages

        for reply, status in (("Nxe5", "deviated"), ("Bxd1", "accepted")):
            after = position(f"{LEGAL} {reply}")
            _, _, messages = run(client, "Trap", after, chess.engine.Limit(depth=6))
            assert any(f"trap Legal {status}" in s for s in messages), messages

        spanish = load_openings(ROOT / "data/openings.pgn")[0]
        _, _, messages = run(client, "Deep_Analysis", spanish, chess.engine.Limit(depth=12))
        assert any(s.startswith("FrishFish stability") and int(s.split()[-1]) > 0
                   for s in messages), messages

        _, _, messages = run(client, "Ultimate", spanish, chess.engine.Limit(depth=8))
        assert any(s.startswith("FrishFish stability") and s.split()[-1] == "0"
                   for s in messages), messages
        assert not any("mcts hint" in s for s in messages)

        _, info, messages = run(client, "Experimental", chess.Board(), chess.engine.Limit(nodes=5000))
        mcts = [s for s in messages if "mcts hint" in s]
        assert mcts and 0 < int(mcts[0].split()[-1]) <= 1000, messages
        assert info["nodes"] >= int(mcts[0].split()[-1])

        _, _, messages = run(client, "Classic", chess.Board(), chess.engine.Limit(depth=5))
        assert not messages, messages

    print("Five UCI modes passed, including independent mate verification, Trap safety and "
          "reply tracking, deep re-search, MCTS budget and Classic fallback.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    check(parser.parse_args().engine)
