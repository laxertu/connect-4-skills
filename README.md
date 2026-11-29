# Connect 4 skills

Agent skills to play Connect 4 on a [connect4-api](https://github.com/laxertu/connect4-api) server: folders with a `SKILL.md` (YAML frontmatter `name` and `description`, then instructions) and optional
scripts, in the format used by Gemini CLI and other agents.

| Skill | |
|---|---|
| [`connect4-player`](connect4-player/SKILL.md) | Play Connect 4 on a [connect4-api](https://github.com/laxertu/connect4-api) server, against a person or the computer, classic or dual colors. |

## Install in Gemini CLI

Link every skill of this repository into your user skills (`~/.gemini/skills`):

```sh
gemini skills link /path/to/connect-4-skills
```

Or make one skill available to a single project by linking its folder into the project's `.gemini/skills/`:

```sh
mkdir -p .gemini/skills && ln -s /path/to/connect-4-skills/connect4-player .gemini/skills/
```

`/skills` inside `gemini` lists the skills it found.

## connect4-player

`connect4-player/scripts/c4.py` is a standard-library command line client (Python 3.10+), usable by any agent: every
command prints the board as text with exact tactical hints (win now, must block, columns to avoid). It plays against
`$C4_URL`, `http://localhost:8000` by default, and keeps the player's seat in `$C4_STATE`
(`~/.cache/connect4-skill/seat.json` by default). `python connect4-player/scripts/c4.py --help` lists the commands.

## Tests

```sh
uv run pytest
```
