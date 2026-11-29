"""The Gemini skill's client: its hints must be right, an agent follows them blindly."""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "connect4-player" / "scripts" / "c4.py"
spec = importlib.util.spec_from_file_location("c4_skill", SCRIPT)
c4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c4)

ME = {"id": "me", "disc": 1, "name": "Gemini", "kind": "human", "colors": [1], "next_color": 1}
THEM = {"id": "them", "disc": 2, "name": "bob", "kind": "human", "colors": [2], "next_color": 2}
SEAT = {"player_id": "me"}


def board(picture: str) -> list[list[int]]:
    symbols = {".": 0, "R": 1, "Y": 2, "P": 3, "G": 4}
    return [[symbols[s] for s in line.split()] for line in picture.strip().splitlines()]


def state(picture: str, current_color: int = 1, me=ME, them=THEM, **extra) -> dict:
    grid = board(picture)
    return {"id": "s", "name": "t", "status": "playing", "mods": [], "players": [me, them], "board": grid,
            "rows": len(grid), "columns": len(grid[0]), "current_player_id": "me",
            "current_color": current_color, "last_move": None, "winner_id": None, **extra}


def hints(s: dict) -> list[str]:
    return c4.analyse(s, s["players"][0])


def test_win_and_block():
    s = state("""
        . . . . . . .
        . . . . . . .
        . . . . . . .
        . . . . . . Y
        . . . . . . Y
        R R R . . . Y
    """)
    assert hints(s) == ["WIN NOW: play column 3 (completes four red)"]  # winning makes the rest irrelevant
    s["board"][5][2] = 2  # R R Y _: no win any more
    assert hints(s) == ["MUST BLOCK: the opponent wins next turn with yellow at column(s) [6]"]


def test_avoid_giving_the_cell_above():
    # Yellow has three on the second row: the cell (3, row 1) becomes playable once column 3 is filled
    s = state("""
        . . . . . . .
        . . . . . . .
        . . . . . . .
        . . . . . . .
        Y Y Y . . . .
        R R R . R Y .
    """, current_color=1)
    assert hints(s)[0].startswith("WIN NOW: play column 3")  # R R R _ R
    s["board"][5][2] = 2  # R R Y _ R: no win for red, and red at column 3 would let yellow complete Y Y Y _
    assert hints(s) == ["AVOID: playing column(s) [3] lets the opponent win right above with yellow"]


def test_dual_colors_lines_need_one_color_and_use_the_opponent_next_color():
    me = {**ME, "colors": [1, 3], "next_color": 3}
    them = {**THEM, "colors": [2, 4], "next_color": 4}
    s = state("""
        . . . . . . .
        . . . . . . .
        . . . . . . .
        . . . . . . .
        . . . . . . .
        R R P . Y Y Y
    """, current_color=1, me=me, them=them)
    # Red can't complete R R P; yellow threatens column 3, but the opponent's next color is green
    assert c4.analyse(s, me) == []
    s["players"][1] = {**them, "next_color": 2}
    assert c4.analyse(s, me) == ["MUST BLOCK: the opponent wins next turn with yellow at column(s) [3]"]


def test_no_hints_when_it_is_not_my_turn():
    s = state(". . . .\n. . . .\n. . . .\nR R R .", current_player_id="them")
    assert c4.analyse(s, ME) == []


def test_render_marks_the_last_disc_and_the_result():
    s = state(". . . .\n. . . .\n. . . .\nR . . Y", status="won", winner_id="them",
              last_move={"column": 3, "row": 3})
    text = c4.render(s, SEAT)
    assert "  R . . y" in text
    assert "GAME OVER: bob won." in text


EMPTY_ABOVE = ". . . . . . .\n" * 5


def test_prevent_an_open_pair_from_becoming_an_open_three():
    # Y Y on the bottom row with room on both sides: unless red caps one end, yellow makes _ Y Y Y _ and wins
    s = state(EMPTY_ABOVE + ". . Y Y . . .")
    assert hints(s) == ["PREVENT A DOUBLE THREAT: play one of columns [1, 4]. Any other move lets the opponent set up "
                        "two threats at once, and you can block only one (e.g. after column 0, a reply at column 4 "
                        "gives them two winning columns)"]


def test_create_a_double_threat():
    s = state(EMPTY_ABOVE + ". R R . . . Y")
    assert hints(s) == ["DOUBLE THREAT: play column 3: it leaves you two winning columns for your next turn (red), "
                        "and the opponent can block only one"]


def test_dual_colors_double_threats_depend_on_the_colors_drawn():
    me = {**ME, "colors": [1, 3], "next_color": 1}
    them = {**THEM, "colors": [2, 4], "next_color": 2}
    s = state(EMPTY_ABOVE + ". . Y Y . . .", current_color=3, me=me, them=them)
    assert c4.analyse(s, me)[0].endswith("gives them two winning columns if they draw yellow)")
    # Their reply is green: it can't extend the yellow pair
    s["players"][1] = {**them, "next_color": 4}
    assert c4.analyse(s, me) == []


def test_render_describes_the_winning_line():
    s = state("""
        . . . . . . .
        . . . . . . .
        . . . . . . .
        . . . . . . .
        . . Y Y Y Y .
        . . R R R Y .
    """, status="won", winner_id="them", winning_cells=[{"column": c, "row": 4} for c in (2, 3, 4, 5)])
    assert ("Winning line: four yellow, horizontal: column 2 row 2, column 3 row 2, column 4 row 2, column 5 row 2 "
            "(rows counted from the bottom, from 1).") in c4.render(s, SEAT)
    s["winning_cells"] = [{"column": c, "row": 5 - c} for c in range(4)]
    assert "diagonal, rising to the right: column 0 row 1, column 1 row 2" in c4.describe_line(s)

