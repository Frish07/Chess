import unittest

import chess

from tactics import analyse, motifs, prove, repertoire, start


def play(line):
    b = chess.Board()
    for token in line.split():
        b.push_san(token)
    return b


LEGAL = "e4 e5 Nf3 Nc6 Bc4 d6 Nc3 Bg4 h3 Bh5"


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = start()
        cls.addClassCleanup(cls.engine.quit)

    def test_legal(self):
        r = analyse(play(LEGAL), self.engine, 80000)
        self.assertEqual(r["san"], "Nxe5")
        self.assertEqual(r["bait"]["capture"], "Bxd1")
        self.assertIsNone(r["mate"])
        r = analyse(play(LEGAL + " Nxe5 Bxd1"), self.engine, 50000)
        self.assertEqual(r["mate"], 2)
        self.assertTrue(r["proof"])

    def test_deviation(self):
        b = play(LEGAL + " Nxe5 Nxe5")
        r = analyse(b, self.engine, 50000)
        self.assertIn("Легаль", r["deviation"])
        self.assertEqual(r["san"], "Qxh5")

    def test_book(self):
        for line, expected in [
            ("d4 d5 c4 e5 dxe5 d4 e3 Bb4+ Bd2 dxe3 Bxb4 exf2+ Ke2", "fxg1=N+"),
            ("e4 e5 Nf3 Nc6 Bb5 a6 Ba4 d6 d4 b5 Bb3 Nxd4 Nxd4 exd4 Qxd4 c5 Qd5 Be6 Qc6+ Bd7 Qd5", "c4"),
            ("f4 d5 e3 Nf6 b3 e6 Bb2 Be7 Bd3 b6 Nc3 Bb7 Nf3 Nbd7 O-O O-O Ne2 c5 Ng3 Qc7 Ne5 Nxe5 Bxe5 Qc6 Qe2 a6 Nh5 Nxh5", "Bxh7+"),
        ]:
            b = play(line)
            self.assertIn((b.parse_san(expected), True), repertoire(b)[0].values())
            self.assertEqual(analyse(b, self.engine, 150000)["san"], expected)

    def check_tree(self, b, tree, plies):
        if not tree:
            self.assertTrue(b.is_checkmate())
            return
        self.assertGreater(plies, 0)
        if b.turn:
            self.assertEqual(len(tree), 1)
        else:
            self.assertEqual(set(tree), {m.uci() for m in b.legal_moves})
        for uci, branch in tree.items():
            b.push_uci(uci)
            self.check_tree(b, branch, plies - 1)
            b.pop()

    def test_mates(self):
        for d, fen in enumerate(["8/8/Q7/8/8/8/5K2/3k4", "8/8/8/K7/8/8/1k6/4Q3",
                                 "8/8/4K3/5Q2/8/8/k7/8"], 3):
            b = chess.Board(fen + " w - - 0 1")
            r = analyse(b, self.engine, 150000)
            self.assertEqual(r["mate"], d)
            self.check_tree(b, r["proof"], d * 2 - 1)

    def test_terminal(self):
        self.assertIsNone(analyse(play("f3 e5 g4 Qh4#"), self.engine)["move"])
        self.assertIsNone(prove(chess.Board(), 1, [], self.engine, [1]))

    def test_fork(self):
        b = chess.Board("4k3/8/8/1N6/4q3/8/8/K7 w - - 0 1")
        self.assertIn("вилка", motifs(b, b.parse_san("Nd6+")))
