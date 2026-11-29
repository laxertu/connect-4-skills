---
name: connect4-player
description: Play Connect 4 against a human or the computer on a connect4-api server, including the "dual colors" variant. Use when asked to play Connect 4, join or create a Connect 4 game or table, take a seat, or make moves in a Connect 4 game.
---

# Playing Connect 4

You play through `scripts/c4.py` in this skill's directory, a command line client for the Connect 4 API. It needs
only Python 3.10+. Commands below write it `scripts/c4.py`: run it by its full path (the folder of this SKILL.md, then
`scripts/c4.py`), since your shell may start elsewhere. Every command prints the board as text together with tactical hints, so always run a command
to see the current state: never assume it.

The server is `$C4_URL`, `http://localhost:8000` by default: a [connect4-api](https://github.com/laxertu/connect4-api)
server. If it can't be reached, ask the user to start it (`uv run uvicorn connect4_api.main:app` in that project, or
`docker compose up -d`) or to give you its URL. Do not start it yourself unless asked.

## Start a game

- **Against the computer:** `python scripts/c4.py create --join Gemini --ai hard`. Add `--mods dual_colors` for the
  variant (see below) and `--columns 10 --rows 9` for its suggested board. You are player 1 and move first.
- **Against a person:** `python scripts/c4.py create --join Gemini`, then tell the user the watch link it prints so
  they can join from the web client.
- **Join an existing table:** `python scripts/c4.py list`, then `python scripts/c4.py join <session id>`.

Joining saves your seat (session id and secret token), so later commands need no arguments. Never show the token.

## Game loop

1. If you haven't moved yet, `python scripts/c4.py wait`: it blocks until it's your turn (you may move first).
2. Read the board and the hint lines, choose a column (see *Choosing a move*).
3. `python scripts/c4.py move <column>`: it drops your disc, waits for the opponent's reply and prints the board when
   it's your turn again, so you don't need `wait` between moves.
4. Repeat from 2 until the output says `GAME OVER`. Then tell the user the result in one line.

Exit code 2 from `wait` or `move` means the opponent is taking long: run `python scripts/c4.py wait` and go on.
Use one command per turn: requests to you may be rate limited.

Give the user a short running commentary (your move and why, in one sentence), not the full board every turn.
If the user asks you to stop, run `python scripts/c4.py abandon`: it gives the game to the opponent.

## Reading the board

```
  0 1 2 3 4 5 6
  . . . . . . .
  . . . . . . .
  . . . . . . .
  . . . y . . .
  . . R R . . .
  . Y R Y . . .
```

- Columns are numbered on top (only the last digit is shown on boards wider than 10). The bottom line is the bottom
  of the board: a disc dropped in a column lands on the lowest empty cell (`.`).
- Letters are colors: `R` red, `Y` yellow, `P` purple, `G` green. The last disc dropped is lowercase.
- The header says which player you are `(YOU)`, your colors, and whose turn it is.

## Rules

- Players alternate dropping one disc. Four in a row (horizontal, vertical or diagonal) **of a single color** wins.
  A full board is a draw.
- Classic game: you have one color, player 1 red, player 2 yellow.
- **Dual colors** (`mods: dual_colors`): player 1 owns red and purple, player 2 yellow and green. Each turn you must
  drop the color you were given (`YOUR TURN: dropping ...`), drawn at random. Mixed colors never win: `R R P R` is
  not four in a row. Colors are drawn one turn ahead, so you always know each player's next color
  (`next turn: ...` in the header): use the opponent's next color to judge their threats, and your own next color
  to plan.

## Choosing a move

The hint lines are computed exactly, looking at most two moves ahead (yours, then the opponent's reply). Follow them in
this order:

1. `WIN NOW`: play that column.
2. `MUST BLOCK`: play that column, or one of them. If there are two, you can't stop both: still block one.
3. `DOUBLE THREAT`: play that column. It leaves you two ways to win next turn, and the opponent can block only one.
4. `PREVENT A DOUBLE THREAT`: play one of the columns it lists. Any other move lets the opponent set up two threats
   at once, which is how most games are lost: by the time `MUST BLOCK` shows two columns, it's too late.
5. `DOUBLE THREAT COMING`: no move prevents it. Block the opponent's strongest line and hope for a mistake.
6. Never play a column listed in `AVOID` unless every legal column is listed there or you are blocking or winning.

Then think about position, to steer towards your double threats and away from theirs before the hints can see them:

- Prefer central columns: they belong to the most possible lines.
- **Open twos and threes are dangerous**: two or three of a color in a row with empty, reachable cells on both sides
  (`. Y Y .`) can become two threats in one move. Cap one end of the opponent's early, and build your own.
- **Shared cells**: a cell that would complete two of the opponent's lines at once is worth taking before they do.
- Build lines of your color with empty cells you can reach, and aim for two threats at once: the opponent can only
  block one. Two threats stacked in the same column (one cell right above the other) also can't both be stopped.
- Watch the cell right above each threat: a threat is only playable once the cell below it is filled.
- In dual colors, a line only counts in one color. Threats in your color you'll drop next turn are worth the most;
  the hints already use the colors drawn so far.

When the game is over, the output names the winning line: report that, don't read it off the board.

Before you move, check the column is not full (its top cell must be `.`). If the server answers with an error
(`not your turn`, `column is full`), run `show` and choose again.
