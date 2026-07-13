"""Database layer for the APBA Baseball tracker.

Uses SQLite stored locally in data/baseball.db. On first run the schema is
created and the 1972 Major League teams / divisions are seeded.
"""

import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "baseball.db")

# 1972 Major League Baseball alignment (source: baseball-reference.com).
# (name, abbreviation, league, division)
TEAMS_1972 = [
    # AL East
    ("Detroit Tigers", "DET", "AL", "East"),
    ("Boston Red Sox", "BOS", "AL", "East"),
    ("Baltimore Orioles", "BAL", "AL", "East"),
    ("New York Yankees", "NYY", "AL", "East"),
    ("Cleveland Indians", "CLE", "AL", "East"),
    ("Milwaukee Brewers", "MIL", "AL", "East"),
    # AL West
    ("Oakland Athletics", "OAK", "AL", "West"),
    ("Chicago White Sox", "CHW", "AL", "West"),
    ("Minnesota Twins", "MIN", "AL", "West"),
    ("Kansas City Royals", "KCR", "AL", "West"),
    ("California Angels", "CAL", "AL", "West"),
    ("Texas Rangers", "TEX", "AL", "West"),
    # NL East
    ("Pittsburgh Pirates", "PIT", "NL", "East"),
    ("Chicago Cubs", "CHC", "NL", "East"),
    ("New York Mets", "NYM", "NL", "East"),
    ("St. Louis Cardinals", "STL", "NL", "East"),
    ("Montreal Expos", "MON", "NL", "East"),
    ("Philadelphia Phillies", "PHI", "NL", "East"),
    # NL West
    ("Cincinnati Reds", "CIN", "NL", "West"),
    ("Los Angeles Dodgers", "LAD", "NL", "West"),
    ("Houston Astros", "HOU", "NL", "West"),
    ("Atlanta Braves", "ATL", "NL", "West"),
    ("San Francisco Giants", "SFG", "NL", "West"),
    ("San Diego Padres", "SDP", "NL", "West"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS teams (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL UNIQUE,
    abbr     TEXT NOT NULL,
    league   TEXT NOT NULL,
    division TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS players (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT NOT NULL,
    team_id INTEGER,
    type    TEXT NOT NULL CHECK (type IN ('pitcher', 'batter')),
    FOREIGN KEY (team_id) REFERENCES teams(id)
);

CREATE TABLE IF NOT EXISTS games (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    date         TEXT NOT NULL,
    away_team_id INTEGER NOT NULL,
    home_team_id INTEGER NOT NULL,
    away_score   INTEGER,
    home_score   INTEGER,
    played       INTEGER NOT NULL DEFAULT 0,
    comments     TEXT DEFAULT '',
    FOREIGN KEY (away_team_id) REFERENCES teams(id),
    FOREIGN KEY (home_team_id) REFERENCES teams(id)
);

-- One row per batter appearance in a game.
CREATE TABLE IF NOT EXISTS batting_stats (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL,
    game_id   INTEGER NOT NULL,
    ab        INTEGER NOT NULL DEFAULT 0,
    r         INTEGER NOT NULL DEFAULT 0,
    h         INTEGER NOT NULL DEFAULT 0,
    rbi       INTEGER NOT NULL DEFAULT 0,
    doubles   INTEGER NOT NULL DEFAULT 0,
    triples   INTEGER NOT NULL DEFAULT 0,
    hr        INTEGER NOT NULL DEFAULT 0,
    sb        INTEGER NOT NULL DEFAULT 0,
    k         INTEGER NOT NULL DEFAULT 0,
    bb        INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (player_id) REFERENCES players(id) ON DELETE CASCADE,
    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE CASCADE
);

-- One row per pitcher appearance in a game.
-- Innings pitched are stored as OUTS (integer) so partial innings sum
-- correctly; e.g. 5.1 IP -> 16 outs. Displayed back as X.Y notation.
CREATE TABLE IF NOT EXISTS pitching_stats (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL,
    game_id   INTEGER NOT NULL,
    outs      INTEGER NOT NULL DEFAULT 0,
    er        INTEGER NOT NULL DEFAULT 0,
    r         INTEGER NOT NULL DEFAULT 0,
    h         INTEGER NOT NULL DEFAULT 0,
    k         INTEGER NOT NULL DEFAULT 0,
    bb        INTEGER NOT NULL DEFAULT 0,
    w         INTEGER NOT NULL DEFAULT 0,
    l         INTEGER NOT NULL DEFAULT 0,
    sv        INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (player_id) REFERENCES players(id) ON DELETE CASCADE,
    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE CASCADE
);
"""


def get_conn():
    """Return a SQLite connection with row access by column name."""
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create tables (if needed) and seed the 1972 teams on first run."""
    conn = get_conn()
    conn.executescript(SCHEMA)
    count = conn.execute("SELECT COUNT(*) AS n FROM teams").fetchone()["n"]
    if count == 0:
        conn.executemany(
            "INSERT INTO teams (name, abbr, league, division) VALUES (?, ?, ?, ?)",
            TEAMS_1972,
        )
    conn.commit()
    conn.close()


# --- Innings-pitched helpers -------------------------------------------------

def ip_to_outs(ip_str):
    """Convert baseball IP notation ('5.1', '5.2', '7') to a number of outs.

    The fractional part is the number of extra outs (0, 1, or 2), NOT tenths.
    """
    ip_str = str(ip_str).strip()
    if not ip_str:
        return 0
    if "." in ip_str:
        whole, frac = ip_str.split(".", 1)
        whole = int(whole or 0)
        frac = int(frac[0]) if frac else 0
    else:
        whole = int(ip_str)
        frac = 0
    if frac not in (0, 1, 2):
        raise ValueError("IP fraction must be .0, .1, or .2 (thirds of an inning)")
    return whole * 3 + frac


def outs_to_ip(outs):
    """Convert a number of outs back to IP notation string ('16' outs -> '5.1')."""
    whole, frac = divmod(int(outs), 3)
    return f"{whole}.{frac}" if frac else str(whole)
