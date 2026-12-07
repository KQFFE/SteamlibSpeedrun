import argparse
import itertools
import re
import time
import requests

# --- STEAM CONFIGURATION ---
API_KEY = "SteamAPIKeyHere"  # request your personal Steam Web API key from https://steamcommunity.com
STEAM_ID = "SteamIDHere"  # check the url on your Steam profile page for your 64-bit Steam ID, or use a Steam ID finder tool online eg. https://steamid.io
STEAM_OUTPUT_FILE = "steam_owned_games.txt"
STEAM_URL = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v0001/"
EXCLUDED_KEYWORDS = ("beta", "playtest", "closed alpha", "technical test")

# --- SPEEDRUN.COM CONFIGURATION ---
SRC_API_BASE = "https://speedrun.com/api/v1"
HEADERS = {"User-Agent": "SteamSpeedrunWRFinder/1.0"}

# Set to True if you only want PC records from Speedrun.com; False for any platform
PC_ONLY = True


def parse_args():
    parser = argparse.ArgumentParser(
        description="Fetch Steam library World Records from Speedrun.com."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "-main",
        action="store_true",
        help=(
            "Only print world records from main top-level categories "
            "(saves to SteamlibSpeedruns_main.txt)."
        ),
    )
    group.add_argument(
        "-all",
        action="store_true",
        help=(
            "Print world records for both main categories and all "
            "subcategories (saves to SteamlibSpeedruns_all.txt)."
        ),
    )
    args = parser.parse_args()
    # Default to -main if neither flag is passed
    mode = "all" if args.all else "main"
    return mode


def normalize_title(title, strip_year=False):
    """Normalizes game titles for accurate local matching."""
    cleaned = title.lower()
    if strip_year:
        cleaned = re.sub(r"\(\d{4}\)", "", cleaned)
    cleaned = (
        cleaned.replace("™", "")
        .replace("®", "")
        .replace(":", " ")
        .replace("-", " ")
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def is_category_extension(game_name):
    """Returns True if the Speedrun.com board is a Category Extensions board."""
    return "category extension" in game_name.lower()


def format_time(seconds):
    """Converts raw seconds from the API into H:MM:SS.ms format."""
    if seconds is None:
        return "N/A"
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:06.3f}".rstrip("0").rstrip(".")
    return f"{minutes}:{secs:06.3f}".rstrip("0").rstrip(".")


def pad_tabs(text, col_width, tab_size=8):
    """Pads text with the exact number of tabs needed to reach col_width."""
    tabs_needed = max(1, (col_width - len(text) + tab_size - 1) // tab_size)
    return text + ("\t" * tabs_needed)


def format_tab_row(
    game_col,
    cat_col,
    time_col,
    runner_col,
    game_col_width,
    cat_col_width,
    time_col_width,
    tab_size=8,
):
    """Aligns Name of game, category, time of run, and name of runner cleanly with tabs."""
    return (
        pad_tabs(game_col, game_col_width, tab_size)
        + pad_tabs(cat_col, cat_col_width, tab_size)
        + pad_tabs(time_col, time_col_width, tab_size)
        + runner_col
    )


def src_get(url, params=None):
    """Handles Speedrun.com requests with automatic 420 & 429 rate-limit backoff."""
    while True:
        resp = requests.get(url, params=params, headers=HEADERS)
        if resp.status_code in (420, 429):
            retry_after = int(resp.headers.get("Retry-After", 60))
            print(
                f"  Rate limit reached ({resp.status_code}). "
                f"Waiting {retry_after} seconds..."
            )
            time.sleep(retry_after)
            continue
        if resp.status_code == 404:
            return {"data": {}}
        resp.raise_for_status()
        time.sleep(0.65)  # Safe pace for standard endpoints (~90 req/min)
        return resp.json()


def get_pc_platform_id():
    """Fetches the exact platform ID for PC from Speedrun.com."""
    offset = 0
    while True:
        data = src_get(
            f"{SRC_API_BASE}/platforms",
            params={"max": 200, "offset": offset},
        )
        platforms = data.get("data", [])
        if not platforms:
            break
        for plat in platforms:
            if plat.get("name", "").strip().upper() == "PC":
                return plat["id"]
        offset += 200
    raise RuntimeError("Could not find PC platform ID on Speedrun.com.")


def build_src_game_index(pc_id=None):
    """Bulk-fetches Speedrun.com games (1,000 per call) into a fast local lookup dictionary."""
    exact_index = {}
    no_year_index = {}
    offset = 0

    print(
        "Downloading Speedrun.com game catalog in bulk "
        "(1,000 games per request)..."
    )
    while True:
        params = {"_bulk": "yes", "max": 1000, "offset": offset}
        if pc_id:
            params["platform"] = pc_id

        data = src_get(f"{SRC_API_BASE}/games", params=params)
        batch = data.get("data", [])
        if not batch:
            break

        for g in batch:
            name = g.get("names", {}).get("international", "")
            if not name or is_category_extension(name):
                continue

            norm = normalize_title(name)
            if norm not in exact_index:
                exact_index[norm] = g

            norm_no_year = normalize_title(name, strip_year=True)
            if norm_no_year not in no_year_index:
                no_year_index[norm_no_year] = g

        offset += len(batch)
        print(f"  Indexed {offset} Speedrun.com games...")
        if len(batch) < 1000:
            break

    return exact_index, no_year_index


def get_top_pc_run(gid, cat_id, pc_id=None, var_filters=None):
    """Queries /leaderboards/{game}/category/{category} with optional platform and subcategory variables."""
    params = {"top": 1, "embed": "players"}
    if pc_id:
        params["platform"] = pc_id
    if var_filters:
        for var_id, val_id in var_filters:
            params[f"var-{var_id}"] = val_id

    lb_resp = src_get(
        f"{SRC_API_BASE}/leaderboards/{gid}/category/{cat_id}",
        params=params,
    )
    lb_data = lb_resp.get("data", {})
    if not isinstance(lb_data, dict):
        return None

    runs = lb_data.get("runs", [])
    if not runs:
        return None

    player_map = {}
    for p in lb_data.get("players", {}).get("data", []):
        if p.get("rel") == "user":
            player_map[p["id"]] = p.get("names", {}).get("international", "Unknown")

    for entry in runs:
        if entry.get("place") != 1:
            continue

        run_obj = entry.get("run", {})
        if pc_id and run_obj.get("system", {}).get("platform") != pc_id:
            continue

        primary_time = run_obj.get("times", {}).get("primary_t")
        if primary_time is None:
            continue

        runner_names = []
        for p_ref in run_obj.get("players", []):
            if p_ref.get("rel") == "user":
                runner_names.append(player_map.get(p_ref.get("id"), "Unknown"))
            elif p_ref.get("rel") == "guest":
                runner_names.append(p_ref.get("name", "Guest"))
        runner_str = " & ".join(runner_names) if runner_names else "Unknown Runner"

        return format_time(primary_time), runner_str

    return None


def main():
    mode = parse_args()
    wr_output_file = f"SteamlibSpeedruns_{mode}.txt"
    print(f"Running in '-{mode}' mode. Output will be saved to: {wr_output_file}\n")

    # ==========================================================================
    # PHASE 1: FETCH OWNED GAMES FROM STEAM
    # ==========================================================================
    print("Phase 1: Fetching owned games from Steam Web API...")
    steam_params = {
        "key": API_KEY,
        "steamid": STEAM_ID,
        "include_appinfo": 1,
        "include_played_free_games": 1,
        "format": "json",
    }

    steam_resp = requests.get(STEAM_URL, params=steam_params)
    steam_resp.raise_for_status()

    raw_games = steam_resp.json().get("response", {}).get("games", [])
    if not raw_games:
        raise RuntimeError(
            "No games returned! Check that your Steam 'Game details' "
            "privacy setting is Public."
        )

    filtered_games = [
        g for g in raw_games
        if not any(kw in g.get("name", "").lower() for kw in EXCLUDED_KEYWORDS)
    ]
    sorted_steam_games = sorted(
        filtered_games,
        key=lambda g: g.get("name", "").lower(),
    )

    with open(STEAM_OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("Name of game, playtime (hours)\n")
        for game in sorted_steam_games:
            name = game.get("name", f"Unknown AppID {game.get('appid')}")
            hours = round(game.get("playtime_forever", 0) / 60, 1)
            f.write(f"{name}, {hours}\n")

    print(f"Saved {len(sorted_steam_games)} owned Steam games to {STEAM_OUTPUT_FILE}.\n")

    # ==========================================================================
    # PHASE 2: MATCH GAMES LOCALLY & FETCH PC WORLD RECORDS
    # ==========================================================================
    pc_id = None
    if PC_ONLY:
        print("Looking up PC platform ID on Speedrun.com...")
        pc_id = get_pc_platform_id()
        print(f"Found PC Platform ID: {pc_id}\n")

    exact_index, no_year_index = build_src_game_index(pc_id)

    matched_games = []
    for game in sorted_steam_games:
        steam_title = game.get("name", "").strip()
        if not steam_title:
            continue
        norm = normalize_title(steam_title)
        match = exact_index.get(norm) or no_year_index.get(norm)
        if match:
            matched_games.append(match)

    print(
        f"\nMatched {len(matched_games)} of your "
        f"{len(sorted_steam_games)} Steam games on Speedrun.com!"
    )
    print(f"Fetching #1 PC World Records ({mode} mode)...\n")

    # List of tuples: (game_name, category_label, formatted_time, runner_name)
    wr_rows = []

    for idx, matched_game in enumerate(matched_games, start=1):
        gid = matched_game["id"]
        official_name = matched_game["names"]["international"]
        print(
            f"[{idx}/{len(matched_games)}] Fetching categories & records: "
            f"{official_name}..."
        )

        # Fetch full-game categories and variables in one embedded call.
        game_detail = src_get(
            f"{SRC_API_BASE}/games/{gid}",
            params={"embed": "categories,variables"},
        ).get("data", {})
        categories = [
            category
            for category in game_detail.get("categories", {}).get("data", [])
            if category.get("type") == "per-game"
        ]
        all_variables = game_detail.get("variables", {}).get("data", [])

        for category in categories:
            cat_id = category["id"]
            cat_name = category["name"]

            if mode == "main":
                # Top-level category record without subcategory splits.
                result = get_top_pc_run(gid, cat_id, pc_id=pc_id)
                if result:
                    run_time, runner_str = result
                    wr_rows.append(
                        (official_name, cat_name, run_time, runner_str)
                    )
            elif mode == "all":
                # Include subcategory variables that apply to this category.
                sub_vars = [
                    variable
                    for variable in all_variables
                    if variable.get("is-subcategory") is True
                    and (
                        variable.get("category") is None
                        or variable.get("category") == cat_id
                    )
                    and variable.get("values", {}).get("values")
                ]

                if not sub_vars:
                    result = get_top_pc_run(gid, cat_id, pc_id=pc_id)
                    if result:
                        run_time, runner_str = result
                        wr_rows.append(
                            (official_name, cat_name, run_time, runner_str)
                        )
                else:
                    # Combine values for subcategories such as Ending x Mode.
                    var_value_lists = []
                    for variable in sub_vars:
                        choices = [
                            (
                                variable["id"],
                                value_id,
                                value_info.get("label", value_id),
                            )
                            for value_id, value_info in (
                                variable["values"]["values"].items()
                            )
                        ]
                        var_value_lists.append(choices)

                    for combo in itertools.product(*var_value_lists):
                        var_filters = [
                            (item[0], item[1]) for item in combo
                        ]
                        sub_labels = [item[2] for item in combo]
                        full_cat_label = (
                            f"{cat_name} ({', '.join(sub_labels)})"
                        )
                        result = get_top_pc_run(
                            gid,
                            cat_id,
                            pc_id=pc_id,
                            var_filters=var_filters,
                        )
                        if result:
                            run_time, runner_str = result
                            wr_rows.append(
                                (
                                    official_name,
                                    full_cat_label,
                                    run_time,
                                    runner_str,
                                )
                            )

    # ======================================================================
    # PHASE 3: SAVE TAB-ALIGNED WORLD RECORDS TO DOCUMENT
    # ======================================================================
    header_cols = (
        "Name of game",
        "category",
        "time of run",
        "name of runner",
    )
    all_rows = [header_cols] + wr_rows
    tab_size = 8
    max_game_len = max(len(row[0]) for row in all_rows)
    max_cat_len = max(len(row[1]) for row in all_rows)
    max_time_len = max(len(row[2]) for row in all_rows)

    # Round each longest string up to the next 8-character tab stop.
    game_col_width = ((max_game_len // tab_size) + 1) * tab_size
    cat_col_width = ((max_cat_len // tab_size) + 1) * tab_size
    time_col_width = ((max_time_len // tab_size) + 1) * tab_size

    with open(wr_output_file, "w", encoding="utf-8") as f:
        for game_col, cat_col, time_col, runner_col in all_rows:
            line = format_tab_row(
                game_col,
                cat_col,
                time_col,
                runner_col,
                game_col_width,
                cat_col_width,
                time_col_width,
                tab_size=tab_size,
            )
            f.write(line + "\n")

    print(
        f"\nDone! Saved {len(wr_rows)} PC World Records to "
        f"{wr_output_file}."
    )


if __name__ == "__main__":
    main()