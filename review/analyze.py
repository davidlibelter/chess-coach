"""Analyze a game move-by-move with Stockfish.

For each position we ask the engine for its evaluation once (reusing the eval of the
resulting position as the next position's eval, so it's ~one analysis per ply). A
move's "centipawn loss" is how much the evaluation dropped from the mover's point of
view — the standard way engines flag inaccuracies, mistakes, and blunders. We also
recover how long each move took from the PGN's ``[%clk]`` clock comments.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Optional

import chess
import chess.engine
import chess.pgn

from backend.config import ReviewConfig

MATE_SCORE = 100_000  # centipawn stand-in for a forced mate
ACPL_CAP = 1000       # cap per-move loss when averaging so mates don't dominate
# When measuring a move's loss, treat anything past +/-20 pawns as equally "winning"
# or "lost". This stops mate scores (and crushing-but-not-mate positions) from
# producing absurd centipawn-loss numbers like 99507. The raw eval is still kept for
# display, so a missed mate still shows "M+" -> "+4.92".
EVAL_CLAMP = 2000


@dataclass
class MoveAnalysis:
    ply: int
    move_number: int
    side: str               # "white" or "black"
    san: str
    is_user: bool
    eval_before: int        # centipawns, White's point of view
    eval_after: int
    cp_loss: int            # how much the mover lost, >= 0
    classification: str     # best | ok | inaccuracy | mistake | blunder
    best_san: Optional[str] # the engine's preferred move in that position
    clock_after: Optional[float]  # seconds left after the move
    time_spent: Optional[float]   # seconds used on the move
    # Explanation data (only filled in for bad moves to save engine time):
    best_line_san: list[str] = field(default_factory=list)   # what you should have played
    refutation_san: list[str] = field(default_factory=list)  # how the opponent punishes the move
    material_swing: int = 0       # material points you lose in the refutation line (<= 0)
    dropped_piece: Optional[str] = None  # name of the biggest piece you hang, if any
    tag: str = ""                 # allows_mate | missed_mate | hangs | loses_material | positional
    is_great: bool = False        # you found a precise / only best move
    great_gap: int = 0            # how much worse the 2nd-best move was (centipawns)


@dataclass
class GameAnalysis:
    white: str
    black: str
    user_side: Optional[str]
    result: str
    time_control: str
    url: str
    moves: list[MoveAnalysis] = field(default_factory=list)

    @property
    def user_moves(self) -> list[MoveAnalysis]:
        return [m for m in self.moves if m.is_user]


def parse_time_control(tc: str) -> tuple[Optional[float], float]:
    """Return (base_seconds, increment_seconds) from a Chess.com TimeControl header.

    Formats: "300" (5|0), "180+2" (3|2), "1/259200" (daily). Daily has no usable
    per-move base, so base is None and time stats are skipped for those.
    """
    if not tc:
        return None, 0.0
    if "/" in tc:  # daily correspondence
        return None, 0.0
    if "+" in tc:
        base, inc = tc.split("+", 1)
        return float(base), float(inc)
    return float(tc), 0.0


def classify(cp_loss: int, is_best: bool, cfg: ReviewConfig) -> str:
    if cp_loss >= cfg.blunder_cp:
        return "blunder"
    if cp_loss >= cfg.mistake_cp:
        return "mistake"
    if cp_loss >= cfg.inaccuracy_cp:
        return "inaccuracy"
    return "best" if is_best else "ok"


def _white_cp(info: dict) -> int:
    return info["score"].white().score(mate_score=MATE_SCORE)


PIECE_VALUES = {
    chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
    chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0,
}
PIECE_NAMES = {
    chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
    chess.ROOK: "rook", chess.QUEEN: "queen",
}


def _material(board: chess.Board, color: bool) -> int:
    return sum(
        PIECE_VALUES[p.piece_type]
        for p in board.piece_map().values()
        if p.color == color
    )


def _line_san(board: chess.Board, moves: list[chess.Move], limit: int) -> list[str]:
    """Render the first ``limit`` plies of a PV as SAN from ``board``."""
    out: list[str] = []
    b = board.copy(stack=False)
    for mv in moves[:limit]:
        try:
            out.append(b.san(mv))
            b.push(mv)
        except (ValueError, AssertionError):
            break
    return out


def _explain_move(
    board_after: chess.Board,
    refutation: list[chess.Move],
    mover: bool,
    eb_mover: int,
    ea_mover: int,
) -> tuple[int, Optional[str], str]:
    """Inspect the refutation line and return (material_swing, dropped_piece, tag).

    ``board_after`` is the position right after the bad move (opponent to move).
    The net material swing is measured *once the engine's whole line resolves* (so a
    mid-exchange snapshot can't report a phantom loss). The hung piece, if any, is the
    most valuable of your pieces captured on a square you never recapture on.
    """
    opp = not mover
    got_mated = ea_mover <= -(MATE_SCORE - 1000)
    had_mate = eb_mover >= MATE_SCORE - 1000
    still_mate = ea_mover >= MATE_SCORE - 1000

    # Clean-hang detection: look at the first few plies for a capture of your piece
    # on a square you don't recapture on.
    b = board_after.copy(stack=False)
    your_losses: list[tuple[int, int]] = []
    gain_squares: set[int] = set()
    for mv in refutation[:4]:
        if b.is_capture(mv):
            if b.is_en_passant(mv):
                victim_type, victim_color = chess.PAWN, not b.turn
            else:
                victim = b.piece_at(mv.to_square)
                victim_type, victim_color = victim.piece_type, victim.color
            if victim_color == mover:
                your_losses.append((mv.to_square, victim_type))
            else:
                gain_squares.add(mv.to_square)
        b.push(mv)
    uncompensated = [t for sq, t in your_losses if sq not in gain_squares]

    # Net relative material once the full line plays out (PVs end at a quiet eval).
    rel_start = _material(board_after, mover) - _material(board_after, opp)
    end = board_after.copy(stack=False)
    for mv in refutation:
        try:
            end.push(mv)
        except (ValueError, AssertionError):
            break
    material_swing = (_material(end, mover) - _material(end, opp)) - rel_start

    dropped_piece = (
        PIECE_NAMES.get(max(uncompensated, key=lambda t: PIECE_VALUES[t]))
        if uncompensated and material_swing < 0
        else None
    )

    if got_mated and not (eb_mover <= -(MATE_SCORE - 1000)):
        tag = "allows_mate"
    elif had_mate and not still_mate:
        tag = "missed_mate"
    elif material_swing <= -1:
        tag = "hangs" if dropped_piece else "loses_material"
    else:
        tag = "positional"
    return material_swing, dropped_piece, tag


def analyze_game(
    pgn_text: str,
    username: str,
    engine: chess.engine.SimpleEngine,
    cfg: ReviewConfig,
    depth: int = 16,
    movetime_ms: int = 0,
) -> GameAnalysis:
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    if game is None:
        raise ValueError("Could not parse PGN.")

    headers = game.headers
    white = headers.get("White", "?")
    black = headers.get("Black", "?")
    uname = username.lower()
    user_side = (
        "white" if white.lower() == uname
        else "black" if black.lower() == uname
        else None
    )
    base, increment = parse_time_control(headers.get("TimeControl", ""))

    limit = (
        chess.engine.Limit(time=movetime_ms / 1000.0)
        if movetime_ms > 0
        else chess.engine.Limit(depth=depth)
    )

    analysis = GameAnalysis(
        white=white,
        black=black,
        user_side=user_side,
        result=headers.get("Result", "*"),
        time_control=headers.get("TimeControl", ""),
        url=headers.get("Link", headers.get("Site", "")),
    )

    def analyse(b):
        infos = engine.analyse(b, limit, multipv=2)
        return infos if isinstance(infos, list) else [infos]

    board = game.board()
    # Evaluate the starting position once; reuse each "after" eval as the next "before".
    # multipv=2 gives us the 2nd-best move too, so we can spot precise/only moves.
    infos = analyse(board)
    eval_before = _white_cp(infos[0])
    pv_before = list(infos[0].get("pv", []))
    best_move = pv_before[0] if pv_before else None
    second_before = _white_cp(infos[1]) if len(infos) > 1 else None

    prev_clock = {"white": base, "black": base}

    def clamp(cp):
        return max(-EVAL_CLAMP, min(EVAL_CLAMP, cp))

    for node in game.mainline():
        move = node.move
        side = "white" if board.turn == chess.WHITE else "black"
        mover = board.turn
        move_number = board.fullmove_number
        san = board.san(move)
        best_san = board.san(best_move) if best_move else None
        is_best = best_move is not None and move == best_move
        # Capture what we need from the pre-move position before we push.
        best_line_san = _line_san(board, pv_before, 4)
        # How much better the best move was than the 2nd-best (mover's POV).
        if second_before is not None:
            best_m = clamp(eval_before if side == "white" else -eval_before)
            second_m = clamp(second_before if side == "white" else -second_before)
            gap = max(0, best_m - second_m)
        else:
            gap = None  # only one legal move — forced, not skillful

        board.push(move)
        infos_after = analyse(board)
        eval_after = _white_cp(infos_after[0])
        refutation_pv = list(infos_after[0].get("pv", []))

        # Loss is from the mover's perspective: White wants the eval high, Black low.
        # Clamp first so mate scores / huge edges don't blow up the loss number.
        cb = clamp(eval_before)
        ca = clamp(eval_after)
        cp_loss = max(0, cb - ca) if side == "white" else max(0, ca - cb)
        # If you played the engine's own top choice, you lost nothing by definition.
        # (Independent searches of the two positions can otherwise show phantom loss.)
        if is_best:
            cp_loss = 0
        classification = classify(cp_loss, is_best, cfg)

        # A "great move": you played the clearly-best move (others were much worse)
        # and you're not losing afterwards.
        ea_mover_c = clamp(eval_after if side == "white" else -eval_after)
        is_great = bool(
            is_best and gap is not None and gap >= cfg.great_gap_cp and ea_mover_c >= -100
        )

        clock_after = node.clock()  # seconds remaining (from [%clk]); may be None
        time_spent = None
        if clock_after is not None and prev_clock[side] is not None:
            spent = prev_clock[side] - clock_after + increment
            time_spent = spent if spent >= 0 else None
        if clock_after is not None:
            prev_clock[side] = clock_after

        record = MoveAnalysis(
            ply=len(analysis.moves) + 1,
            move_number=move_number,
            side=side,
            san=san,
            is_user=(side == user_side),
            eval_before=eval_before,
            eval_after=eval_after,
            cp_loss=cp_loss,
            classification=classification,
            best_san=best_san,
            clock_after=clock_after,
            time_spent=time_spent,
            is_great=is_great,
            great_gap=gap or 0,
        )

        # Only do the (cheap) explanation work for moves worth explaining.
        if classification in ("inaccuracy", "mistake", "blunder"):
            eb_mover = eval_before if side == "white" else -eval_before
            ea_mover = eval_after if side == "white" else -eval_after
            swing, dropped, tag = _explain_move(
                board, refutation_pv, mover, eb_mover, ea_mover
            )
            record.best_line_san = best_line_san
            record.refutation_san = _line_san(board, refutation_pv, 4)
            record.material_swing = swing
            record.dropped_piece = dropped
            record.tag = tag

        analysis.moves.append(record)

        # The resulting position becomes the next move's starting point.
        eval_before = eval_after
        pv_before = refutation_pv
        best_move = pv_before[0] if pv_before else None
        second_before = _white_cp(infos_after[1]) if len(infos_after) > 1 else None

    return analysis
