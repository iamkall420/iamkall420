#!/usr/bin/env python3
"""Playable chess for the Xyvara Labs GitHub profile README.

Visitors play White by opening a prefilled issue titled ``chess|move|<uci>``
(e.g. ``chess|move|e2e4``). A GitHub Action runs this script, which applies
the visitor move, replies as Black with a simple greedy bot, stores the game
in ``chess/state.json`` and regenerates the chess section of ``README.md``
between the CHESS markers. ``chess|new`` resets the game.

Owner/repo for move links come from the GITHUB_REPOSITORY env var
(``owner/repo``) so links keep working after a username change.
"""

import json
import os
import random
import sys
from pathlib import Path
from urllib.parse import quote

import chess

ROOT = Path(__file__).resolve().parent.parent
README_PATH = ROOT / "README.md"
STATE_PATH = ROOT / "chess" / "state.json"
START_MARKER = "<!-- CHESS:START -->"
END_MARKER = "<!-- CHESS:END -->"

PIECE_GLYPHS = {
    chess.KING: ("♔", "♚"),
    chess.QUEEN: ("♕", "♛"),
    chess.ROOK: ("♖", "♜"),
    chess.BISHOP: ("♗", "♝"),
    chess.KNIGHT: ("♘", "♞"),
    chess.PAWN: ("♙", "♟"),
}
PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}


def repo_slug() -> str:
    return os.environ.get("GITHUB_REPOSITORY", "iamkall420/iamkall420")


def issue_url(title: str) -> str:
    body = (
        "Just press **Submit new issue** — do not edit the title. "
        "The bot replies automatically, then refresh the profile page."
    )
    return (
        f"https://github.com/{repo_slug()}/issues/new"
        f"?title={quote(title, safe='')}&body={quote(body, safe='')}"
    )


def fresh_state() -> dict:
    return {"fen": chess.STARTING_FEN, "history": []}


def load_state() -> dict:
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        chess.Board(state["fen"])  # validate
        state.setdefault("history", [])
        return state
    except Exception:
        return fresh_state()


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def apply_move(board: chess.Board, state: dict, move: chess.Move, by: str) -> str:
    """Push a legal move, record it in history, return its SAN."""
    san = board.san(move)
    captured = None
    if board.is_capture(move):
        if board.is_en_passant(move):
            captured = "♙" if by == "black" else "♟"
        else:
            piece = board.piece_at(move.to_square)
            if piece:
                captured = PIECE_GLYPHS[piece.piece_type][0 if piece.color else 1]
    board.push(move)
    state["history"].append(
        {"uci": move.uci(), "san": san, "by": by, "captured": captured}
    )
    state["fen"] = board.fen()
    return san


def bot_move(board: chess.Board) -> chess.Move:
    """Greedy 1-ply bot: captures, promotion, checks, centre, plus randomness."""
    best_score = None
    best_moves = []
    for move in board.legal_moves:
        score = random.uniform(0, 30)
        if board.is_capture(move):
            if board.is_en_passant(move):
                score += PIECE_VALUES[chess.PAWN]
            else:
                victim = board.piece_at(move.to_square)
                if victim:
                    score += PIECE_VALUES[victim.piece_type]
                    attacker = board.piece_at(move.from_square)
                    if attacker:  # prefer cheap attackers (MVV-LVA lite)
                        score -= PIECE_VALUES[attacker.piece_type] / 100
        if move.promotion:
            score += PIECE_VALUES[move.promotion]
        # Small centre bonus.
        score += (3.5 - abs(3.5 - chess.square_file(move.to_square))) * 2
        score += (3.5 - abs(3.5 - chess.square_rank(move.to_square))) * 2
        board.push(move)
        if board.is_checkmate():
            score += 100_000
        elif board.is_check():
            score += 50
        board.pop()
        if best_score is None or score > best_score:
            best_score, best_moves = score, [move]
        elif score == best_score:
            best_moves.append(move)
    return random.choice(best_moves)


def status_line(board: chess.Board) -> str:
    if board.is_checkmate():
        winner = "Black (the bot)" if board.turn == chess.WHITE else "White (the visitors)"
        return f"🏆 **Checkmate — {winner} wins!** Start a new game below."
    if board.is_stalemate():
        return "🤝 **Draw by stalemate.** Start a new game below."
    if board.is_insufficient_material():
        return "🤝 **Draw — insufficient material.** Start a new game below."
    if board.is_seventyfive_moves() or board.is_fivefold_repetition():
        return "🤝 **Draw.** Start a new game below."
    turn = "White — your move, visitors!" if board.turn == chess.WHITE else "Black — bot is thinking…"
    check = " ⚠️ **Check!**" if board.is_check() else ""
    return f"**{turn}**{check}"


def board_table(board: chess.Board, state: dict) -> str:
    last_squares = set()
    if state["history"]:
        last = chess.Move.from_uci(state["history"][-1]["uci"])
        last_squares = {last.from_square, last.to_square}
    lines = ["|   | a | b | c | d | e | f | g | h |   |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for rank in range(7, -1, -1):
        cells = [f"**{rank + 1}**"]
        for file in range(8):
            square = chess.square(file, rank)
            piece = board.piece_at(square)
            if piece:
                glyph = PIECE_GLYPHS[piece.piece_type][0 if piece.color else 1]
            else:
                glyph = "·"
            if square in last_squares:
                glyph = f"**{glyph}**"
            cells.append(glyph)
        cells.append(f"**{rank + 1}**")
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("|   | a | b | c | d | e | f | g | h |   |")
    return "\n".join(lines)


def move_links(board: chess.Board) -> str:
    if board.is_game_over() or board.turn != chess.WHITE:
        return ""
    grouped = {}
    for move in board.legal_moves:
        grouped.setdefault(chess.square_name(move.from_square), []).append(move)
    parts = []
    for from_square in sorted(grouped):
        links = []
        for move in sorted(grouped[from_square], key=lambda m: m.uci()):
            links.append(f"[{board.san(move)}]({issue_url('chess|move|' + move.uci())})")
        parts.append(f"**{from_square}:** " + " · ".join(links))
    return "\n\n".join(parts)


def history_line(state: dict) -> str:
    history = state["history"]
    if not history:
        return "_No moves yet — White to play. e4 is a classic._"
    pairs = []
    for i in range(0, len(history), 2):
        white = history[i]["san"]
        black = history[i + 1]["san"] if i + 1 < len(history) else "…"
        pairs.append(f"{i // 2 + 1}. {white} {black}")
    return " ".join(pairs[-8:])


def captured_line(state: dict) -> str:
    by_white = "".join(h["captured"] for h in state["history"]
                       if h["by"] == "white" and h["captured"])
    by_black = "".join(h["captured"] for h in state["history"]
                       if h["by"] == "black" and h["captured"])
    if not by_white and not by_black:
        return ""
    return (f"\n\nCaptured by White: {by_white or '—'}"
            f" &nbsp;·&nbsp; Captured by Black: {by_black or '—'}")


def render_section(board: chess.Board, state: dict) -> str:
    reset = issue_url("chess|new")
    section = f"""{START_MARKER}
## ♟️ Play Chess Against the Bot

You play **White**, the Xyvara bot replies as **Black** automatically.
Click a move below, press **Submit new issue** (don't edit the title),
wait a few seconds, then refresh this page. Anyone can make the next move —
it's a community game.

{status_line(board)}

<div align="center">

{board_table(board, state)}

</div>

**Last moves:** {history_line(state)}{captured_line(state)}
"""
    links = move_links(board)
    if links:
        section += f"\n**Your move — click one:**\n\n{links}\n"
    section += f"\n[↺ Start a new game]({reset})\n{END_MARKER}"
    return section


def update_readme(board: chess.Board, state: dict) -> None:
    section = render_section(board, state)
    readme = README_PATH.read_text(encoding="utf-8") if README_PATH.exists() else ""
    if START_MARKER in readme and END_MARKER in readme:
        before, rest = readme.split(START_MARKER, 1)
        _, after = rest.split(END_MARKER, 1)
        readme = before + section + after
    else:
        readme = readme.rstrip() + "\n\n" + section + "\n"
    README_PATH.write_text(readme, encoding="utf-8")


def emit(message: str) -> None:
    print(message)
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as fh:
            fh.write(f"message={message}\n")


def main() -> int:
    title = (sys.argv[1] if len(sys.argv) > 1
             else os.environ.get("ISSUE_TITLE", "")).strip()
    state = load_state()
    board = chess.Board(state["fen"])

    if title == "chess|new":
        state = fresh_state()
        board = chess.Board()
        message = "♟️ New game started. White to move — good luck!"
    elif title.startswith("chess|move|"):
        uci = title.split("|", 2)[2].strip().lower()
        if board.is_game_over():
            message = "This game is over — start a new game from the profile README."
        elif board.turn != chess.WHITE:
            message = "It's not White's turn right now. Refresh the profile and try again."
        else:
            try:
                move = chess.Move.from_uci(uci)
            except ValueError:
                move = None
            if move is None or move not in board.legal_moves:
                message = (f"⚠️ `{uci}` is not a legal move in the current position. "
                           "Refresh the profile README and pick a move from the list.")
            else:
                san = apply_move(board, state, move, "white")
                message = f"♟️ White played **{san}**."
                if board.is_checkmate():
                    message += " Checkmate — visitors win! 🏆"
                elif board.is_game_over():
                    message += " Game drawn. 🤝"
                else:
                    reply = bot_move(board)
                    reply_san = apply_move(board, state, reply, "black")
                    message += f" Bot replied **{reply_san}**."
                    if board.is_checkmate():
                        message += " Checkmate — the bot wins! 🏆"
                    elif board.is_game_over():
                        message += " Game drawn. 🤝"
                    elif board.is_check():
                        message += " Check — your move!"
                    else:
                        message += " Your move!"
    else:
        message = "Not a chess command. Use the move links on the profile README."

    save_state(state)
    update_readme(board, state)
    emit(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
