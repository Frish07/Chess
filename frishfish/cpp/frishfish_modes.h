// Copyright (C) 2026 the FrishFish contributors
// SPDX-License-Identifier: GPL-3.0-or-later

#ifndef FRISHFISH_MODES_INCLUDED
#define FRISHFISH_MODES_INCLUDED

#include <algorithm>
#include <cmath>
#include <deque>
#include <optional>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "movegen.h"
#include "position.h"
#include "types.h"

namespace Stockfish::FrishFish {

struct MateProof {
    std::vector<Move> pv;
    u64 leaves = 0;
};

struct Refutation {
    int rule50;
    int plies;
};

using Refutations = std::unordered_map<Key, Refutation>;

// OR on the attacking turn, AND on the defending turn. Cache only sound
// refutations independent of repetition claims. A draw can refute a proof in
// this history, but that refutation may not apply after a transposition.
template<typename Exhausted, typename Visit>
std::optional<MateProof> prove_mate(Position& pos,
                                   const std::vector<Move>& rootMoves,
                                   int plies,
                                   bool attacker,
                                   Exhausted& exhausted,
                                   Visit& visit,
                                   Refutations& refutations,
                                   bool& drawDependent) {
    if (exhausted())
        return std::nullopt;
    visit();

    const Key key = pos.state()->key;
    const int rule50 = pos.rule50_count();
    const auto cached = refutations.find(key);
    if (rootMoves.empty() && cached != refutations.end() && cached->second.rule50 == rule50
        && cached->second.plies >= plies)
        return std::nullopt;

    MoveList<LEGAL> legal(pos);
    if (!legal.size())
        return !attacker && pos.checkers() ? std::optional<MateProof>(MateProof{{}, 1})
                                          : std::nullopt;
    if (!plies)
        return std::nullopt;
    if (pos.is_draw(0))
    {
        drawDependent = true;
        return std::nullopt;
    }

    auto refuted = [&] {
        if (rootMoves.empty() && !drawDependent && !exhausted())
            refutations[key] = {rule50, plies};
        return std::nullopt;
    };

    std::vector<Move> moves;
    if (!rootMoves.empty())
        moves = rootMoves;
    else
        moves.assign(legal.begin(), legal.end());

    if (attacker)
        std::stable_partition(moves.begin(), moves.end(), [&pos](Move m) { return pos.gives_check(m); });

    MateProof proof;
    for (Move move : moves)
    {
        if (exhausted())
            return std::nullopt;
        if (attacker && plies == 1 && !pos.gives_check(move))
            continue;

        StateInfo state;
        pos.do_move(move, state, nullptr);
        bool childDrawDependent = false;
        auto child = prove_mate(pos, {}, plies - 1, !attacker, exhausted, visit,
                                refutations, childDrawDependent);
        pos.undo_move(move);

        if (!child)
        {
            if (!attacker)
            {
                drawDependent = childDrawDependent;
                return refuted();
            }
            drawDependent |= childDrawDependent;
            continue;
        }

        if (attacker)
        {
            child->pv.insert(child->pv.begin(), move);
            return child;
        }

        proof.leaves += child->leaves;
        if (child->pv.size() + 1 > proof.pv.size())
        {
            proof.pv = std::move(child->pv);
            proof.pv.insert(proof.pv.begin(), move);
        }
    }

    if (!attacker && proof.leaves)
        return proof;
    return refuted();
}

struct MonteCarloNode {
    struct Edge {
        Move move;
        double prior;
        MonteCarloNode* next = nullptr;
        unsigned visits = 0;
        double sum = 0;
    };

    std::vector<Edge> edges;
    unsigned visits = 0;

    MonteCarloNode(const Position& pos, const std::vector<Move>& allowed) {
        double totalPrior = 0;
        for (Move move : MoveList<LEGAL>(pos))
        {
            if (!allowed.empty() && std::find(allowed.begin(), allowed.end(), move) == allowed.end())
                continue;
            const double prior = 1.0 + pos.capture(move) + 2.0 * pos.gives_check(move)
                               + 2.0 * (move.type_of() == PROMOTION);
            edges.push_back({move, prior});
            totalPrior += prior;
        }
        for (auto& edge : edges)
            edge.prior /= totalPrior;
    }

    Edge& select() {
        const double scale = 2.0 * std::sqrt(1.0 + visits);
        const auto ucb = [scale](const Edge& edge) {
            const double value = edge.visits ? edge.sum / edge.visits : 0;
            return value + scale * edge.prior / (edge.visits + 1);
        };
        return *std::max_element(edges.begin(), edges.end(), [&](const Edge& a, const Edge& b) {
            return ucb(a) < ucb(b);
        });
    }
};

// PUCT with hand-written priors. The caller supplies the value function and
// move callbacks so the NNUE accumulator follows the simulation path.
template<typename Halt, typename Play, typename Undo, typename Eval>
double simulate(Position& pos,
                MonteCarloNode& parent,
                std::deque<MonteCarloNode>& tree,
                int depth,
                Halt& halt,
                Play& play,
                Undo& undo,
                Eval& eval) {
    if (parent.edges.empty())
        return pos.checkers() ? -1.0 : 0.0;
    if (pos.is_draw(0))
        return 0.0;
    if (!depth || halt())
        return eval(pos);

    auto& edge = parent.select();
    StateInfo state;
    play(edge.move, state);
    double value;
    if (edge.next)
        value = -simulate(pos, *edge.next, tree, depth - 1, halt, play, undo, eval);
    else
    {
        tree.emplace_back(pos, std::vector<Move>{});
        edge.next = &tree.back();
        value = edge.next->edges.empty() ? (pos.checkers() ? 1.0 : 0.0)
                                        : (pos.is_draw(0) ? 0.0 : -eval(pos));
    }
    undo(edge.move);
    ++parent.visits;
    ++edge.visits;
    edge.sum += value;
    return value;
}

struct TrapLine {
    const char* name;
    const char* fen;
    const char* move;
    const char* reply;
};

inline constexpr TrapLine TrapBook[] = {
#include "frishfish_trap_book.inc"
};

}  // namespace Stockfish::FrishFish

#endif
