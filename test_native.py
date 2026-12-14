import unittest
import chess
from native import Search, zobrist, adjust, MATE, INF


class NativeTests(unittest.TestCase):
    def test_hash(self):
        a, b = chess.Board(), chess.Board()
        for m in "Nf3 Nf6 Nc3 Nc6".split():
            a.push_san(m)
        for m in "Nc3 Nc6 Nf3 Nf6".split():
            b.push_san(m)
        self.assertEqual(zobrist(a), zobrist(b))
        b.castling_rights = 0
        self.assertNotEqual(zobrist(a), zobrist(b))
        b = chess.Board()
        for m in "e4 a6 e5 d5".split():
            b.push_san(m)
        h = zobrist(b)
        b.ep_square = None
        self.assertNotEqual(h, zobrist(b))

    def test_search_stats(self):
        r = Search(40000).run(chess.Board(), 5)
        self.assertEqual(r["depth"], 5)
        for k in ("hits", "cutoffs", "reductions", "null_cuts", "qnodes"):
            self.assertGreater(r["stats"][k], 0)

    def test_budget(self):
        b = chess.Board()
        r = Search(100).run(b)
        self.assertTrue(1 <= r["depth"] < 6)
        reference = Search().run(b, r["depth"])
        self.assertEqual(r["pv"], reference["pv"])
        self.assertEqual(r["stats"]["nodes"], 100)
        self.assertEqual(b.fen(), chess.STARTING_FEN)
        b.parse_uci(r["move"])

    def test_terminal(self):
        b = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        self.assertEqual(Search().run(b)["result"], "1/2-1/2")
        b = chess.Board()
        for m in "f3 e5 g4".split():
            b.push_san(m)
        self.assertEqual(Search().run(b)["san"], "Qh4#")
        b.push_san("Qh4#")
        self.assertEqual(Search().run(b)["result"], "0-1")

    def test_quiescence(self):
        b = chess.Board("4k3/8/8/8/8/8/4R3/K7 b - - 0 1")
        _, pv = Search().search(b, 0, -INF, INF, 0)
        self.assertIn(pv[0], b.legal_moves)
        self.assertFalse(b.is_capture(pv[0]))

    def test_legal_trap(self):
        b = chess.Board()
        for m in "e4 e5 Nf3 Nc6 Bc4 d6 Nc3 Bg4 h3 Bh5 Nxe5 Bxd1".split():
            b.push_san(m)
        r = Search().run(b, 3)
        self.assertEqual(r["mate"], 2)
        self.assertEqual(r["san"], "Bxf7+")

    def test_mate_distance(self):
        for v in (MATE - 7, -MATE + 7, 42):
            self.assertEqual(adjust(adjust(v, 4), -4), v)
