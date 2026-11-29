# Connect 4 skills

Agent skills to play Connect 4 on a [connect4-api](https://github.com/laxertu/connect4-api) server: folders with a `SKILL.md` (YAML frontmatter `name` and `description`, then instructions) and optional
scripts, in the format used by Gemini CLI and other agents.

| Skill | |
|---|---|
| [`connect4-player`](connect4-player/SKILL.md) | Play Connect 4 on a [connect4-api](https://github.com/laxertu/connect4-api) server, against a person or the computer, classic or dual colors. |

## Play with Docker

The image has Gemini CLI and the skills of this repository. You need a
[Gemini API key](https://aistudio.google.com/apikey) and a connect4-api server: by default the one on your machine
(`docker compose up -d` in connect4-api, port 8000).

```sh
make install                # builds the image; creates .env: set GEMINI_API_KEY in it
make play                   # Gemini plays the hard computer with dual colors; chat with it meanwhile
make uninstall              # removes the image and containers (keeps .env)
```

`make play` takes options: `LEVEL=easy|medium|hard`, `MODS=` (empty) for classic rules, `HEADLESS=1` for a one-shot
game without chat, or `PROMPT="..."` for your own request. It checks first that the API key is set and the server is
reachable. Gemini gives you the link to watch the game in the web client. `make help` lists all of this.

Without make:

```sh
cp .env.example .env        # then set GEMINI_API_KEY, and optionally GEMINI_MODEL, C4_URL
docker compose build
docker compose run --rm gemini                     # then ask, e.g. "play Connect 4 against the hard computer"
docker compose run --rm gemini -p "Play a game of Connect 4 against the hard computer and tell me the result"
```

**Tweak the skill:** `connect4-player/` is mounted into the container, so edit `SKILL.md` (or the script) and the next
run uses it, no rebuild needed. In an interactive session, `/skills reload` picks up changes too.

**What the agent may do on its own:** the image's admin policy (`docker/policies.toml`) lets Gemini activate skills
and run `python` commands, i.e. the skills' scripts, without asking, also in headless runs. Anything else, such as other
shell commands or writing files, asks first (interactive) or is refused (headless). It all runs in the container, as
a non-root user, and sees only the skills folder.

**Free tier:** every step of the agent is a request, and a free-tier API key has two limits per model (at the time of
writing, for flash models):

- **5 requests per minute.** Games are slowed down, not stopped: Gemini CLI waits and retries.
- **20 requests per day**, reset at midnight Pacific time. A game takes roughly 15 to 25 requests, so count on about one
  game a day per model. When the day's quota is gone, Gemini CLI stops with `You have exhausted your daily quota on
  this model`. Pro models have no free quota at all. Enabling billing on the key in Google AI Studio lifts these limits.

A popular model may also answer `503 high demand` for a while: try another one with `GEMINI_MODEL`.

**Choosing `GEMINI_MODEL`:** with an API key, Gemini CLI 0.71 silently replaces most flash models (`gemini-3.5-flash`,
the `flash` alias, ...) with the newest one, `gemini-3.8-flash`, so those spend `gemini-3.8-flash`'s quota whatever
you set. `gemini-3-flash-preview`, the default here, is exempt and is used as given, like models the CLI doesn't know
as flash (e.g. `gemini-3.7-flash`). To know whether a model answers and has quota left, one request is enough: see
[Check a model](#check-a-model).

**Settings** (`docker/settings.json`): Gemini API key authentication, no usage statistics, no auto-update. Gemini CLI
is pinned to a version: `docker compose build --build-arg GEMINI_CLI_VERSION=x.y.z` changes it.

| Variable | Default | |
|---|---|---|
| `GEMINI_API_KEY` | | required |
| `GEMINI_MODEL` | `gemini-3-flash-preview` | Gemini CLI's own default, `gemini-2.5-pro`, isn't available to new API keys; see *Choosing `GEMINI_MODEL`* |
| `C4_URL` | `http://host.docker.internal:8000` | the server, as the container reaches it |
| `C4_PUBLIC_URL` | `C4_URL`, or `http://localhost:8000` | the server in your browser, for game links |

### Check a model

One request, from inside the container (the key isn't printed). It answers `OK`, or the API's error: `429` for no
quota left, `503` for a model too busy right now:

```sh
docker compose run --rm -T --entrypoint python gemini -c '
import json, os, sys, urllib.request, urllib.error
model, key = sys.argv[1], os.environ["GEMINI_API_KEY"]
url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
body = json.dumps({"contents": [{"parts": [{"text": "Say ok"}]}]}).encode()
try:
    urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": "application/json"}), timeout=60)
    print(model, "OK")
except urllib.error.HTTPError as e:
    print(model, e.code, json.loads(e.read())["error"]["message"][:150])
' gemini-3-flash-preview
```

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
command prints the board as text with exact tactical hints, looking up to two moves ahead (win now, must block, double threats to make or prevent, columns to avoid). It plays against
`$C4_URL`, `http://localhost:8000` by default (links shown to people use `$C4_PUBLIC_URL`), and keeps the player's seat in `$C4_STATE`
(`~/.cache/connect4-skill/seat.json` by default). `python connect4-player/scripts/c4.py --help` lists the commands.

## Tests

```sh
uv run pytest
```

## License

[MIT](LICENSE)
