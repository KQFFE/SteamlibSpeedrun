# Steam Library Speedrun Records

`SteamlibSpeedruns.py` checks the games in a Steam library against the
Speedrun.com game catalog, then fetches the #1 PC leaderboard run for matching
games. It saves the owned-game list and the matching records to text files in
the current working directory.

## Requirements

- Python 3
- The `requests` package
- A Steam Web API key
- A Steam profile with **Game details** set to Public
- Internet access to the Steam and Speedrun.com APIs

Install the dependency from PowerShell:

```powershell
python -m pip install requests
```

Before running the script, set `API_KEY` to your own Steam Web API key and
`STEAM_ID` to your 64-bit Steam ID in `SteamlibSpeedruns.py`. Do not publish or
commit your API key.

## Run

From the project directory:

```powershell
python .\SteamlibSpeedruns.py
```

The script accepts two mutually exclusive arguments:

| Command | Behavior | Records file |
| --- | --- | --- |
| `python .\SteamlibSpeedruns.py` | Default. Fetches records for each game's main, top-level categories. | `SteamlibSpeedruns_main.txt` |
| `python .\SteamlibSpeedruns.py -main` | Same as the default: main, top-level categories only. | `SteamlibSpeedruns_main.txt` |
| `python .\SteamlibSpeedruns.py -all` | Fetches main categories and applicable subcategory combinations. | `SteamlibSpeedruns_all.txt` |

Use the single-dash argument spelling shown above. Do not pass both `-main` and
`-all`.

## What the script does

1. Requests the owned games and playtime from Steam.
2. Excludes games whose titles contain `beta`, `playtest`, `closed alpha`, or
   `technical test`, then sorts the remaining games by title.
3. Writes the filtered library and playtime in hours to
   `steam_owned_games.txt`.
4. Looks up the PC platform and downloads Speedrun.com game data, then matches
   games by normalized title (with a fallback that ignores a year in
   parentheses).
5. Fetches the #1 PC run in each matching game's per-game categories. With
   `-all`, it also requests each combination of applicable subcategory values.
6. Writes the records in tab-aligned columns: game, category, time, and runner.

Both modes produce `steam_owned_games.txt`; the records filename depends on
the selected mode. Existing files with those names are overwritten.

## Console output and runtime

Progress messages appear in the terminal, including the selected mode,
Steam-library download, Speedrun.com catalog indexing, matching count, and
per-game category/record fetching. The record rows themselves are saved to the
records file rather than printed as a table in the terminal.

The work is network-bound. The script pauses between successful Speedrun.com
requests and waits for the server's `Retry-After` value when it receives a
rate-limit response. Runtime varies with the library size and the number of
categories and subcategory combinations; `-all` can take substantially longer
than the default mode.

## Errors and testing

HTTP errors are raised by the request library. If Steam returns no games, check
that the Steam ID and API key are correct and that the profile's **Game
details** privacy setting is Public. Rate limits may cause the script to wait
before retrying.

This project currently has no automated test suite. A basic check is to run
the script and confirm that it creates `steam_owned_games.txt` and the
mode-specific records file.
