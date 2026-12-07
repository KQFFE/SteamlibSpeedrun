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
5. Fetches each matching game's per-game category leaderboard. With `-all`,
   it groups leaderboard runs by applicable subcategory values and selects
   the best PC run in each populated combination.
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
rate-limit response. `-all` usually makes one leaderboard request per category
rather than one per possible subcategory combination. For variables whose
values do not prevent runs from becoming obsolete, it requests filtered
leaderboards to avoid missing records. It downloads complete leaderboards, so
runtime and data usage still vary with the library size and leaderboard sizes.

## Errors and testing

HTTP errors are raised by the request library. If Steam returns no games, check
that the Steam ID and API key are correct and that the profile's **Game
details** privacy setting is Public. Rate limits may cause the script to wait
before retrying. If Speedrun.com rejects a value in a filtered subcategory
request, the script warns and skips it for that category. Other HTTP errors
stop the run.

Run the focused automated tests with:

```powershell
python -m unittest test_steamlib_speedruns
```

They check subcategory grouping and ranking, request counts, filtered
leaderboards, platform filtering, main-category behavior, and error
propagation. To check the full workflow, run the script and confirm that it
creates `steam_owned_games.txt` and the mode-specific records file.
