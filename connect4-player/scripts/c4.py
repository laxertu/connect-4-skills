#!/usr/bin/env python3
"""
Command line client for the Connect 4 API, made for AI agents: every command prints the board as text, with the
tactical facts an agent needs to choose a move. Standard library only.

    c4.py list                                 open tables waiting for a player
    c4.py create [--ai LEVEL] [--mods dual_colors] [--columns N --rows N] [--name NAME]
    c4.py join SESSION_ID [--name NAME]       take a seat; the token is saved for the next commands
    c4.py wait [--timeout SECONDS]            block until it's your turn or the game is over
    c4.py show                                current state
    c4.py move COLUMN [--no-wait]             drop a disc, then wait for your next turn
    c4.py abandon                             give up

The server is $C4_URL (default http://localhost:8000); links for people use $C4_PUBLIC_URL (default $C4_URL). The seat (session id and token) is saved in $C4_STATE
(default ~/.cache/connect4-skill/seat.json); --session and --token override it.

Exit codes: 0 ok, 1 error (message on stderr), 2 `wait` timed out (run it again).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = os.environ.get("C4_URL", "http://localhost:8000").rstrip("/")
PUBLIC_URL = os.environ.get("C4_PUBLIC_URL", URL).rstrip("/")
"""Where people open the web client: differs from URL when this runs in a container."""
STATE = Path(os.environ.get("C4_STATE", Path.home() / ".cache" / "connect4-skill" / "seat.json"))
SYMBOLS = {0: ".", 1: "R", 2: "Y", 3: "P", 4: "G"}
NAMES = {1: "red", 2: "yellow", 3: "purple", 4: "green"}
CONNECT = 4
DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))


class ApiError(Exception):
    pass


def api(method: str, path: str, body: dict | None = None, token: str | None = None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(URL + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("X-Player-Token", token)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read())
            message = detail.get("message") or detail.get("detail") or detail
        except ValueError:
            message = e.reason
        raise ApiError(f"{e.code}: {message}") from None
    except urllib.error.URLError as e:
        raise ApiError(f"Cannot reach {URL}: {e.reason}") from None
    return json.loads(raw) if raw else None


# Seat persistence

def save_seat(seat: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(seat))


def load_seat(args) -> dict:
    seat = json.loads(STATE.read_text()) if STATE.exists() else {}
    if args.session:
        seat["session_id"] = args.session
    if args.token:
        seat["token"] = args.token
    if not seat.get("session_id"):
        raise ApiError("No seat: run `join` first, or pass --session and --token")
    return seat


# Board analysis. Coordinates are (column, row) with row 0 at the BOTTOM, unlike the API's board (top row first).

class Grid:
    def __init__(self, board_top_first: list[list[int]]):
        self.rows = len(board_top_first)
        self.columns = len(board_top_first[0])
        self.cells = [[board_top_first[self.rows - 1 - r][c] for r in range(self.rows)] for c in range(self.columns)]

    def at(self, c: int, r: int) -> int:
        return self.cells[c][r] if 0 <= c < self.columns and 0 <= r < self.rows else -1

    def height(self, c: int) -> int:
        return next((r for r in range(self.rows) if self.cells[c][r] == 0), self.rows)

    def legal(self) -> list[int]:
        return [c for c in range(self.columns) if self.height(c) < self.rows]

    def wins_at(self, c: int, r: int, color: int) -> bool:
        """Would a disc of **color** at (c, r) complete four of that color?"""
        for dc, dr in DIRECTIONS:
            count = 1
            for sign in (1, -1):
                x, y = c + sign * dc, r + sign * dr
                while self.at(x, y) == color:
                    count += 1
                    x, y = x + sign * dc, y + sign * dr
            if count >= CONNECT:
                return True
        return False

    def winning_columns(self, color: int) -> list[int]:
        """Columns where dropping **color** now completes four."""
        return [c for c in self.legal() if self.wins_at(c, self.height(c), color)]

    def drop(self, c: int, color: int) -> None:
        self.cells[c][self.height(c)] = color

    def undo(self, c: int) -> None:
        self.cells[c][self.height(c) - 1] = 0


def creates_double_threat(grid: Grid, column: int, mine: int, theirs: int, my_next: int) -> bool:
    """
    After dropping **mine** in **column**, the opponent (dropping **theirs**) can't win at once, and **my_next** wins
    in two different columns: the opponent can block only one.
    """
    grid.drop(column, mine)
    try:
        return not grid.winning_columns(theirs) and len(grid.winning_columns(my_next)) >= 2
    finally:
        grid.undo(column)


def allows_double_threat(grid: Grid, column: int, mine: int, theirs: int, their_later: list[int],
                         my_next: int) -> tuple[int, int] | None:
    """
    A reply (column, color) of the opponent, dropping **theirs**, that leaves them two winning columns in a color of
    **their_later** (the colors their following turn may have), after we drop **mine** in **column**. A reply after
    which we win at once with **my_next** doesn't count.
    """
    grid.drop(column, mine)
    try:
        for reply in grid.legal():
            if grid.wins_at(reply, grid.height(reply), theirs):
                continue  # an immediate win: MUST BLOCK and AVOID cover it
            grid.drop(reply, theirs)
            try:
                if grid.winning_columns(my_next):
                    continue
                for color in their_later:
                    if len(grid.winning_columns(color)) >= 2:
                        return reply, color
            finally:
                grid.undo(reply)
        return None
    finally:
        grid.undo(column)


def analyse(state: dict, me: dict | None) -> list[str]:
    """Hints for the player to move, when it's `me`."""
    if not me or state["status"] != "playing" or state["current_player_id"] != me["id"]:
        return []
    grid = Grid(state["board"])
    other = next(p for p in state["players"] if p["id"] != me["id"])
    # Colors of the coming turns: ours now, their reply, ours after that, then theirs (not drawn yet in dual colors)
    mine, theirs = state["current_color"], other.get("next_color") or other["colors"][0]
    my_next = me.get("next_color") or mine
    their_later = list(other["colors"])
    lines = []
    wins = grid.winning_columns(mine)
    if wins:
        return [f"WIN NOW: play column {wins[0]} (completes four {NAMES[mine]})"]
    blocks = grid.winning_columns(theirs)
    if blocks:
        lines.append(f"MUST BLOCK: the opponent wins next turn with {NAMES[theirs]} at column(s) {blocks}")
    unsafe = []
    for c in grid.legal():
        r = grid.height(c) + 1  # the cell your disc would make playable
        if r < grid.rows and grid.wins_at(c, r, theirs):
            unsafe.append(c)
    if unsafe:
        lines.append(f"AVOID: playing column(s) {unsafe} lets the opponent win right above with {NAMES[theirs]}")
    if blocks:
        return lines

    doubles = [c for c in grid.legal() if c not in unsafe and creates_double_threat(grid, c, mine, theirs, my_next)]
    if doubles:
        lines.append(f"DOUBLE THREAT: play column {doubles[0]}: it leaves you two winning columns for your next turn "
                     f"({NAMES[my_next]}), and the opponent can block only one")
        return lines

    dangers = {c: found for c in grid.legal()
               if c not in unsafe and (found := allows_double_threat(grid, c, mine, theirs, their_later, my_next))}
    if dangers:
        safe = [c for c in grid.legal() if c not in dangers and c not in unsafe]
        column, (reply, color) = next(iter(dangers.items()))
        chance = f" if they draw {NAMES[color]}" if len(their_later) > 1 else ""
        example = f"e.g. after column {column}, a reply at column {reply} gives them two winning columns{chance}"
        if safe:
            lines.append(f"PREVENT A DOUBLE THREAT: play one of columns {safe}. Any other move lets the opponent set "
                         f"up two threats at once, and you can block only one ({example})")
        else:
            lines.append(f"DOUBLE THREAT COMING: whatever you play, the opponent can set up two threats at once "
                         f"({example}). Prefer the move that blocks their best line")
    return lines


# Output

def render(state: dict, seat: dict | None = None) -> str:
    me = next((p for p in state["players"] if seat and p["id"] == seat.get("player_id")), None)
    out = [f"Session {state['id']} \"{state['name']}\"  status: {state['status']}"
           + (f"  mods: {', '.join(state['mods'])}" if state["mods"] else "")]
    for p in state["players"]:
        tag = " (YOU)" if me and p["id"] == me["id"] else ""
        colors = "/".join(f"{SYMBOLS[c]}={NAMES[c]}" for c in p["colors"])
        nxt = f", next turn: {NAMES[p['next_color']]}" if len(p["colors"]) > 1 and p.get("next_color") else ""
        out.append(f"  player {p['disc']}: {p['name']}{tag} [{p['kind']}] colors {colors}{nxt}")
    last = state.get("last_move")
    out.append("")
    out.append("  " + " ".join(str(c % 10) for c in range(state["columns"])))
    for r, row in enumerate(state["board"]):
        marks = []
        for c, cell in enumerate(row):
            s = SYMBOLS[cell]
            if last and last["column"] == c and last["row"] == r:
                s = s.lower()  # the last disc dropped is lowercase
            marks.append(s)
        out.append("  " + " ".join(marks))
    out.append("  (columns numbered at the top; discs fall to the bottom; the last disc is lowercase)")
    out.append("")
    status = state["status"]
    if status == "waiting":
        out.append("Waiting for an opponent to join.")
    elif status == "playing":
        current = next(p for p in state["players"] if p["id"] == state["current_player_id"])
        who = "YOUR TURN" if me and current["id"] == me["id"] else f"{current['name']} to move"
        out.append(f"{who}: dropping {NAMES[state['current_color']]} ({SYMBOLS[state['current_color']]}).")
        out.extend(analyse(state, me))
    elif status == "draw":
        out.append("GAME OVER: draw.")
    else:
        winner = next(p for p in state["players"] if p["id"] == state["winner_id"])
        result = "YOU WON" if me and winner["id"] == me["id"] else f"{winner['name']} won"
        how = " (opponent abandoned)" if state.get("abandoned_by_id") and state["abandoned_by_id"] != winner["id"] else ""
        out.append(f"GAME OVER: {result}{how}.")
        line = describe_line(state)
        if line:
            out.append(line)
    return "\n".join(out)


def describe_line(state: dict) -> str:
    """The winning line in words, rows counted from the bottom, so nobody has to read it off the board."""
    cells = sorted((c["column"], state["rows"] - c["row"]) for c in state.get("winning_cells") or [])
    if len(cells) < 2:
        return ""
    (c0, r0), (c1, r1) = cells[0], cells[1]
    kind = {(1, 0): "horizontal", (0, 1): "vertical", (1, 1): "diagonal, rising to the right",
            (1, -1): "diagonal, falling to the right"}[(c1 - c0, r1 - r0)]
    color = state["board"][state["rows"] - r0][c0]
    where = ", ".join(f"column {c} row {r}" for c, r in cells)
    return f"Winning line: four {NAMES.get(color, color)}, {kind}: {where} (rows counted from the bottom, from 1)."


# Commands

def cmd_list(args) -> None:
    sessions = api("GET", "/sessions?status=waiting")
    if not sessions:
        print("No tables waiting. Create one with `create`.")
    for s in sessions:
        players = ", ".join(p["name"] for p in s["players"]) or "empty"
        print(f"{s['id']}  \"{s['name']}\"  players: {players}  mods: {', '.join(s['mods']) or 'classic'}")


def cmd_create(args) -> None:
    body = {"name": args.name, "mods": args.mods, "columns": args.columns, "rows": args.rows}
    session = api("POST", "/sessions", {k: v for k, v in body.items() if v is not None})
    sid = session["id"]
    print(f"Created session {sid} (watch it at {PUBLIC_URL}/#/session/{sid})")
    if args.join:
        joined = api("POST", f"/sessions/{sid}/players", {"name": args.join})
        save_seat({"session_id": sid, "token": joined["token"], "player_id": joined["player"]["id"]})
        print(f"Joined as {args.join}, player {joined['player']['disc']}.")
    if args.ai:
        api("POST", f"/sessions/{sid}/ai", {"level": args.ai})
        print(f"Added a computer opponent (level {args.ai}).")


def cmd_join(args) -> None:
    joined = api("POST", f"/sessions/{args.session_id}/players", {"name": args.name})
    save_seat({"session_id": args.session_id, "token": joined["token"], "player_id": joined["player"]["id"]})
    print(f"Joined session {args.session_id} as {args.name}, player {joined['player']['disc']}.")
    print(render(api("GET", f"/sessions/{args.session_id}"), load_seat(args)))


def cmd_show(args) -> None:
    seat = load_seat(args)
    print(render(api("GET", f"/sessions/{seat['session_id']}"), seat))


def cmd_wait(args) -> int:
    return wait_for_turn(load_seat(args), args.timeout, args.interval)


def wait_for_turn(seat: dict, timeout: float, interval: float) -> int:
    deadline = time.monotonic() + timeout
    while True:
        state = api("GET", f"/sessions/{seat['session_id']}")
        mine = state["status"] == "playing" and state["current_player_id"] == seat.get("player_id")
        if mine or state["status"] in ("won", "draw"):
            print(render(state, seat))
            return 0
        if time.monotonic() >= deadline:
            print(render(state, seat))
            print(f"\nStill not your turn after {timeout:g}s: run `wait` again.")
            return 2
        time.sleep(interval)


def cmd_move(args) -> int:
    seat = load_seat(args)
    state = api("POST", f"/sessions/{seat['session_id']}/moves", {"column": args.column}, seat.get("token"))
    if args.no_wait or state["status"] != "playing":
        print(render(state, seat))
        if state["status"] == "playing":
            print("\nNow run `wait` for your next turn.")
        return 0
    print(f"Played column {args.column}. Waiting for the opponent...\n")
    return wait_for_turn(seat, args.timeout, args.interval)


def cmd_abandon(args) -> None:
    seat = load_seat(args)
    state = api("POST", f"/sessions/{seat['session_id']}/abandon", token=seat.get("token"))
    print(render(state, seat))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--session", help="session id (default: the saved seat)")
    parser.add_argument("--token", help="player token (default: the saved seat)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="tables waiting for a player").set_defaults(func=cmd_list)

    p = sub.add_parser("create", help="create a table")
    p.add_argument("--name", default="Gemini's table")
    p.add_argument("--mods", nargs="*", help="e.g. dual_colors; none for classic rules")
    p.add_argument("--columns", type=int)
    p.add_argument("--rows", type=int)
    p.add_argument("--join", metavar="NAME", help="also take a seat with this name")
    p.add_argument("--ai", choices=["easy", "medium", "hard"], help="also seat a computer opponent")
    p.set_defaults(func=cmd_create)

    p = sub.add_parser("join", help="take a seat")
    p.add_argument("session_id")
    p.add_argument("--name", default="Gemini")
    p.set_defaults(func=cmd_join)

    sub.add_parser("show", help="current state").set_defaults(func=cmd_show)

    p = sub.add_parser("wait", help="block until it's your turn or the game is over")
    p.add_argument("--timeout", type=float, default=300)
    p.add_argument("--interval", type=float, default=1.0)
    p.set_defaults(func=cmd_wait)

    p = sub.add_parser("move", help="drop a disc, then wait for your next turn")
    p.add_argument("column", type=int)
    p.add_argument("--no-wait", action="store_true", help="return right after the move")
    p.add_argument("--timeout", type=float, default=300)
    p.add_argument("--interval", type=float, default=1.0)
    p.set_defaults(func=cmd_move)

    sub.add_parser("abandon", help="give up").set_defaults(func=cmd_abandon)

    args = parser.parse_args(argv)
    try:
        return args.func(args) or 0
    except ApiError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
