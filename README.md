# ⚾ APBA Baseball Tracker

A small local web app for recording the results of the APBA card-baseball games
you play. It tracks a **schedule**, lets you **record final scores + comments**,
add **selected players** with a focused set of batting / pitching stats, and shows
**standings** organised into the **1972 MLB divisions**.

All data is stored locally in a SQLite database (`data/baseball.db`). Nothing
leaves your machine.

## What it tracks

**Pitchers:** Games, IP, ER, R, H, K, BB, W, L, SV (plus computed ERA)
**Batters:** Games, AB, R, H, RBI, 2B, 3B, HR, SB, K, BB (plus computed AVG)

You only add the players you care about — no need to enter every roster.

## Setup

Requires Python 3.9+.

```bash
cd c:\code\baseball_stats
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
python app.py
```

Then open **http://127.0.0.1:5000** in your browser.

The database and the 1972 teams are created automatically on first run.

## Using it

1. **Import** — go to *Import* and upload a CSV of games. Columns: `date,away,home`;
   team names or abbreviations both work. (You can also add single games from the
   *Schedule* page.) Provided files:
   - `data/schedule_1972.csv` — the **full 1972 regular season** (1,859 games), scraped
     from baseball-reference.com.
   - `data/postseason_1972.csv` — the 1972 ALCS, NLCS & World Series (17 games), kept
     separate so it doesn't distort the division standings. Import only if you want it.
   - `data/sample_schedule.csv` — a tiny example for testing the format.
2. **Players** — add the batters and pitchers you want to track, assign them to teams.
3. **Schedule** — click *Record* on a game to enter the final score and any comments.
   On the same page you can add per-game batting and pitching stat lines for your players.
4. **Standings** — updates automatically from recorded scores, grouped into
   AL/NL East & West with W-L, PCT, games-back, and run differential.

### Innings-pitched notation

Enter IP the baseball way: `6.1` means 6⅓ innings, `6.2` means 6⅔. Partial
innings sum correctly across a season (they are stored internally as outs).

## The 1972 league

| Division | Teams |
|----------|-------|
| AL East | Tigers, Red Sox, Orioles, Yankees, Indians, Brewers |
| AL West | Athletics, White Sox, Twins, Royals, Angels, Rangers |
| NL East | Pirates, Cubs, Mets, Cardinals, Expos, Phillies |
| NL West | Reds, Dodgers, Astros, Giants, Braves, Padres |

## Files

- `app.py` — Flask routes / web app
- `db.py` — SQLite schema, 1972 team seed, IP helpers
- `templates/` — HTML pages
- `static/style.css` — styling
- `data/baseball.db` — your data (created on first run)
- `data/sample_schedule.csv` — example import file
