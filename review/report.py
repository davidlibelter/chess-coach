"""Turn a GameAnalysis into a readable coaching report.

Focuses on the user's moves: how accurate the game was, where the blunders/mistakes
were, and how time use correlated with them (the link back to the live time-coach).
"""
from __future__ import annotations

from statistics import mean

from .analyze import ACPL_CAP, MATE_SCORE, GameAnalysis, MoveAnalysis

_SYMBOL = {
    "blunder": "??",
    "mistake": "?",
    "inaccuracy": "?!",
    "ok": "",
    "best": "",
}


def _fmt_eval(cp: int) -> str:
    """Format a White-POV centipawn score as pawns, or mate."""
    if abs(cp) >= MATE_SCORE - 1000:
        return "M" + ("+" if cp > 0 else "-")
    return f"{cp / 100:+.2f}"


def _fmt_time(seconds: float | None) -> str:
    return "n/a" if seconds is None else f"{seconds:.1f}s"


def _acpl(moves: list[MoveAnalysis]) -> float | None:
    losses = [min(m.cp_loss, ACPL_CAP) for m in moves]
    return mean(losses) if losses else None


def explain(m: MoveAnalysis) -> str:
    """One-line, plain-language reason a move was bad, plus the better idea."""
    line = " ".join(m.refutation_san)
    best_line = " ".join(m.best_line_san) or (m.best_san or "")

    if m.tag == "allows_mate":
        text = "Walks into mate" + (f" - {line} forces it" if line else "") + "."
    elif m.tag == "missed_mate":
        # The better line here IS the mate, so fold it into the sentence.
        return f"Misses a forced mate" + (f" ({best_line})" if best_line else "") + "."
    elif m.tag in ("hangs", "loses_material"):
        if m.dropped_piece:
            text = f"Hangs the {m.dropped_piece}" + (f" - {line} wins it" if line else "") + "."
        else:
            pts = abs(m.material_swing)
            noun = "point" if pts == 1 else "points"
            text = f"Loses ~{pts} {noun} of material" + (f" - {line}" if line else "") + "."
    else:  # positional
        text = (
            f"Gives up the advantage "
            f"({_fmt_eval(m.eval_before)} -> {_fmt_eval(m.eval_after)})."
        )

    if best_line:
        text += f" Better: {best_line}."
    return text


def build_report(ga: GameAnalysis) -> str:
    side = ga.user_side or "?"
    opponent = ga.black if side == "white" else ga.white
    you = ga.white if side == "white" else ga.black

    lines: list[str] = []
    lines.append("=" * 64)
    lines.append(f"Game review - {ga.white} (W) vs {ga.black} (B)   {ga.result}")
    lines.append(f"You: {you} ({side})   Time control: {ga.time_control or 'n/a'}")
    if ga.url:
        lines.append(f"Link: {ga.url}")
    lines.append("=" * 64)

    if ga.user_side is None:
        lines.append("(Could not match your username to either side of this game.)")
        return "\n".join(lines)

    user_moves = ga.user_moves
    counts = {k: 0 for k in ("blunder", "mistake", "inaccuracy")}
    for m in user_moves:
        if m.classification in counts:
            counts[m.classification] += 1

    acpl = _acpl(user_moves)
    lines.append("")
    lines.append("YOUR SUMMARY")
    lines.append(f"  Moves played:       {len(user_moves)}")
    lines.append(f"  Avg centipawn loss: {acpl:.0f}" if acpl is not None else "  Avg centipawn loss: n/a")
    lines.append(
        f"  Blunders: {counts['blunder']}   "
        f"Mistakes: {counts['mistake']}   "
        f"Inaccuracies: {counts['inaccuracy']}"
    )

    # --- Time vs. mistakes -------------------------------------------------
    timed = [m for m in user_moves if m.time_spent is not None]
    if timed:
        bad = [m for m in timed if m.classification in ("blunder", "mistake")]
        clean = [m for m in timed if m.classification not in ("blunder", "mistake")]
        lines.append("")
        lines.append("TIME vs. MISTAKES")
        lines.append(f"  Avg time/move overall:      {mean(m.time_spent for m in timed):.1f}s")
        if clean:
            lines.append(f"  Avg time on solid moves:    {mean(m.time_spent for m in clean):.1f}s")
        if bad:
            lines.append(f"  Avg time on mistakes:       {mean(m.time_spent for m in bad):.1f}s")
            rushed = [m for m in bad if m.time_spent < 3.0]
            slow = [m for m in bad if m.time_spent >= 15.0]
            if rushed:
                lines.append(
                    f"  Rushed errors (<3s): {len(rushed)} "
                    "- slow down on critical moves."
                )
            if slow:
                lines.append(
                    f"  Slow errors (>=15s): {len(slow)} "
                    "- long thinks that still went wrong; trust your read sooner."
                )
        # The single biggest time sink.
        hog = max(timed, key=lambda m: m.time_spent)
        lines.append(
            f"  Longest think: move {hog.move_number} {hog.san} "
            f"({_fmt_time(hog.time_spent)})."
        )

    # --- Great moves (the hype) -------------------------------------------
    great = sorted(
        (m for m in user_moves if m.is_great),
        key=lambda m: m.great_gap,
        reverse=True,
    )[:5]
    if great:
        lines.append("")
        lines.append("GREAT MOVES  (you found the precise move here - nice!)")
        for m in sorted(great, key=lambda m: m.move_number):
            lines.append(
                f"  Move {m.move_number:>3} {m.san}!   "
                f"the only strong move (next best was ~{m.great_gap}cp worse)   "
                f"{_fmt_time(m.time_spent)}"
            )

    # --- Breakdown by category --------------------------------------------
    categories = [
        ("blunder", "BLUNDERS", "??"),
        ("mistake", "MISTAKES", "?"),
        ("inaccuracy", "INACCURACIES", "?!"),
    ]
    lines.append("")
    if not any(m.classification in ("blunder", "mistake", "inaccuracy") for m in user_moves):
        lines.append("BREAKDOWN: none - clean game!")
    else:
        lines.append("BREAKDOWN  (chronological, with the engine's reasoning)")
        for key, title, sym in categories:
            group = [m for m in user_moves if m.classification == key]
            if not group:
                continue
            lines.append("")
            lines.append(f"  {title} ({len(group)})")
            for m in group:
                lines.append(
                    f"    Move {m.move_number:>3} {m.san}{sym}   "
                    f"{_fmt_eval(m.eval_before)} -> {_fmt_eval(m.eval_after)}   "
                    f"lost {m.cp_loss}cp   {_fmt_time(m.time_spent)}"
                )
                lines.append(f"       {explain(m)}")

    lines.append("=" * 64)
    return "\n".join(lines)
