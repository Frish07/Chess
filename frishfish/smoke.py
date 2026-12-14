"""Verify the UCI contract and isolate the effect of the C++ switch."""
from contextlib import ExitStack
from pathlib import Path
import sys

import chess.engine

from compare import ROOT, engine, load_openings


def signature(client, board):
    info = client.analyse(board, chess.engine.Limit(depth=12), game=object())
    return tuple(info[key] for key in ("depth", "nodes", "score", "pv"))


def check(classic, enhanced):
    positions = load_openings(ROOT / "data/openings.pgn")
    with ExitStack() as stack:
        upstream = stack.enter_context(engine(classic))
        off = stack.enter_context(engine(enhanced))
        on = stack.enter_context(engine(enhanced, verify=True))
        assert upstream.id["name"] == "Stockfish 19", upstream.id
        assert on.id["name"].startswith("FrishFish"), on.id
        differences = 0
        for board in positions:
            control = signature(upstream, board)
            assert control == signature(off, board), board.fen()
            differences += control != signature(on, board)
        assert differences > 0, "Feature did not affect any position in the smoke book"
    print(f"UCI parity with option disabled on {len(positions)} positions, "
          f"{differences} changed searches with option enabled")


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
