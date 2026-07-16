"""APBA Baseball Tracker — a local Flask web app.

Record final scores of games you play, view the schedule, add players and
track a selected set of batting / pitching stats, and see the standings
organised into the 1972 MLB divisions.

Run with:  python app.py   then open  http://127.0.0.1:5000
"""

import csv
import io

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

import db

app = Flask(__name__)
app.secret_key = "apba-baseball-tracker-local"

db.init_db()


# --- helpers -----------------------------------------------------------------

def teams_by_division():
    """Return teams grouped as {('AL','East'): [rows], ...} in display order."""
    conn = db.get_conn()
    rows = conn.execute("SELECT * FROM teams ORDER BY league, division, name").fetchall()
    conn.close()
    groups = {}
    for r in rows:
        groups.setdefault((r["league"], r["division"]), []).append(r)
    return groups


def all_teams():
    conn = db.get_conn()
    rows = conn.execute("SELECT * FROM teams ORDER BY name").fetchall()
    conn.close()
    return rows


def _int(value, default=0):
    """Parse a non-negative int from a form field, tolerating blanks/junk.

    Returns `default` for empty or non-numeric input so a stray keystroke
    can never raise and 500 the page.
    """
    value = (value or "").strip()
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# --- standings ---------------------------------------------------------------

def compute_standings():
    """Compute W-L records per team from played games, grouped by division."""
    conn = db.get_conn()
    teams = conn.execute("SELECT * FROM teams").fetchall()
    games = conn.execute("SELECT * FROM games WHERE played = 1").fetchall()
    conn.close()

    rec = {t["id"]: {"team": t, "w": 0, "l": 0, "t": 0, "rf": 0, "ra": 0} for t in teams}

    for g in games:
        if g["home_score"] is None or g["away_score"] is None:
            continue
        h, a = g["home_team_id"], g["away_team_id"]
        hs, as_ = g["home_score"], g["away_score"]
        rec[h]["rf"] += hs
        rec[h]["ra"] += as_
        rec[a]["rf"] += as_
        rec[a]["ra"] += hs
        if hs > as_:
            rec[h]["w"] += 1
            rec[a]["l"] += 1
        elif as_ > hs:
            rec[a]["w"] += 1
            rec[h]["l"] += 1
        else:
            rec[h]["t"] += 1
            rec[a]["t"] += 1

    # group by division and sort by win pct
    groups = {}
    for r in rec.values():
        t = r["team"]
        games_played = r["w"] + r["l"]
        r["pct"] = r["w"] / games_played if games_played else 0.0
        groups.setdefault((t["league"], t["division"]), []).append(r)

    for key, rows in groups.items():
        rows.sort(key=lambda x: (-x["pct"], -x["w"], x["l"]))
        leader = rows[0]
        for r in rows:
            gb = ((leader["w"] - r["w"]) + (r["l"] - leader["l"])) / 2
            r["gb"] = gb
    return groups


@app.route("/")
def index():
    return redirect(url_for("standings"))


@app.route("/standings")
def standings():
    groups = compute_standings()
    return render_template("standings.html", groups=groups)


# --- schedule / games --------------------------------------------------------

@app.route("/schedule")
def schedule():
    status = request.args.get("status", "all")
    conn = db.get_conn()
    query = """
        SELECT g.*,
               ht.name AS home_name, ht.abbr AS home_abbr,
               at.name AS away_name, at.abbr AS away_abbr
        FROM games g
        JOIN teams ht ON ht.id = g.home_team_id
        JOIN teams at ON at.id = g.away_team_id
    """
    if status == "played":
        query += " WHERE g.played = 1"
    elif status == "upcoming":
        query += " WHERE g.played = 0"
    query += " ORDER BY g.date, g.id"
    games = conn.execute(query).fetchall()
    conn.close()
    return render_template("schedule.html", games=games, status=status)


@app.route("/schedule/import", methods=["GET", "POST"])
def import_schedule():
    if request.method == "POST":
        file = request.files.get("csvfile")
        if not file or file.filename == "":
            flash("Please choose a CSV file to upload.", "error")
            return redirect(url_for("import_schedule"))

        conn = db.get_conn()
        team_lookup = {}
        for t in conn.execute("SELECT * FROM teams").fetchall():
            team_lookup[t["name"].lower()] = t["id"]
            team_lookup[t["abbr"].lower()] = t["id"]

        stream = io.StringIO(file.stream.read().decode("utf-8-sig"))
        reader = csv.DictReader(stream)
        added, errors = 0, []
        for i, row in enumerate(reader, start=2):  # header is line 1
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            date = row.get("date", "")
            away = row.get("away", "")
            home = row.get("home", "")
            if not (date and away and home):
                errors.append(f"Line {i}: missing date/away/home")
                continue
            aid = team_lookup.get(away.lower())
            hid = team_lookup.get(home.lower())
            if not aid:
                errors.append(f"Line {i}: unknown away team '{away}'")
                continue
            if not hid:
                errors.append(f"Line {i}: unknown home team '{home}'")
                continue
            conn.execute(
                "INSERT INTO games (date, away_team_id, home_team_id, played) "
                "VALUES (?, ?, ?, 0)",
                (date, aid, hid),
            )
            added += 1
        conn.commit()
        conn.close()

        flash(f"Imported {added} game(s).", "success")
        for e in errors[:20]:
            flash(e, "error")
        return redirect(url_for("schedule"))

    return render_template("import_schedule.html", teams=all_teams())


@app.route("/games/add", methods=["POST"])
def add_game():
    date = request.form.get("date", "").strip()
    away = _int(request.form.get("away_team_id"), 0)
    home = _int(request.form.get("home_team_id"), 0)
    if not date or not away or not home:
        flash("Date and both teams are required.", "error")
    elif away == home:
        flash("A team cannot play itself.", "error")
    else:
        conn = db.get_conn()
        conn.execute(
            "INSERT INTO games (date, away_team_id, home_team_id, played) VALUES (?, ?, ?, 0)",
            (date, away, home),
        )
        conn.commit()
        conn.close()
        flash("Game added to schedule.", "success")
    return redirect(url_for("schedule"))


@app.route("/games/<int:game_id>", methods=["GET"])
def game_detail(game_id):
    conn = db.get_conn()
    game = conn.execute(
        """SELECT g.*, ht.name AS home_name, at.name AS away_name
           FROM games g
           JOIN teams ht ON ht.id = g.home_team_id
           JOIN teams at ON at.id = g.away_team_id
           WHERE g.id = ?""",
        (game_id,),
    ).fetchone()
    if game is None:
        conn.close()
        flash("Game not found.", "error")
        return redirect(url_for("schedule"))

    # players on either team, for the stat-line forms
    players = conn.execute(
        """SELECT p.*, t.name AS team_name FROM players p
           JOIN teams t ON t.id = p.team_id
           WHERE p.team_id IN (?, ?)
           ORDER BY t.name, p.name""",
        (game["home_team_id"], game["away_team_id"]),
    ).fetchall()

    batting = conn.execute(
        """SELECT bs.*, p.name AS player_name FROM batting_stats bs
           JOIN players p ON p.id = bs.player_id
           WHERE bs.game_id = ? ORDER BY p.name""",
        (game_id,),
    ).fetchall()
    pitching = conn.execute(
        """SELECT ps.*, p.name AS player_name FROM pitching_stats ps
           JOIN players p ON p.id = ps.player_id
           WHERE ps.game_id = ? ORDER BY p.name""",
        (game_id,),
    ).fetchall()
    conn.close()

    pitching = [dict(p, ip=db.outs_to_ip(p["outs"])) for p in pitching]
    # Everyone can bat (pitchers included); only pitchers get a pitching line.
    batters = players
    pitchers = [p for p in players if p["type"] == "pitcher"]
    return render_template(
        "game_detail.html",
        game=game,
        batters=batters,
        pitchers=pitchers,
        batting=batting,
        pitching=pitching,
    )


@app.route("/games/<int:game_id>/result", methods=["POST"])
def record_result(game_id):
    away_score = request.form.get("away_score", "").strip()
    home_score = request.form.get("home_score", "").strip()
    comments = request.form.get("comments", "").strip()

    conn = db.get_conn()
    if away_score == "" or home_score == "":
        # Allow saving comments only, leaving the game unplayed.
        conn.execute("UPDATE games SET comments = ? WHERE id = ?", (comments, game_id))
        flash("Comments saved.", "success")
    elif not (away_score.isdigit() and home_score.isdigit()):
        conn.close()
        flash("Scores must be whole numbers.", "error")
        return redirect(url_for("game_detail", game_id=game_id))
    else:
        conn.execute(
            "UPDATE games SET away_score = ?, home_score = ?, comments = ?, played = 1 "
            "WHERE id = ?",
            (int(away_score), int(home_score), comments, game_id),
        )
        flash("Result recorded.", "success")
    conn.commit()
    conn.close()
    return redirect(url_for("game_detail", game_id=game_id))


@app.route("/games/<int:game_id>/delete", methods=["POST"])
def delete_game(game_id):
    conn = db.get_conn()
    conn.execute("DELETE FROM batting_stats WHERE game_id = ?", (game_id,))
    conn.execute("DELETE FROM pitching_stats WHERE game_id = ?", (game_id,))
    conn.execute("DELETE FROM games WHERE id = ?", (game_id,))
    conn.commit()
    conn.close()
    flash("Game deleted.", "success")
    return redirect(url_for("schedule"))


# --- stat lines --------------------------------------------------------------

@app.route("/games/<int:game_id>/batting", methods=["POST"])
def add_batting(game_id):
    pid = _int(request.form.get("player_id"), 0)
    if not pid:
        flash("Select a batter.", "error")
        return redirect(url_for("game_detail", game_id=game_id))
    conn = db.get_conn()
    conn.execute(
        """INSERT INTO batting_stats
           (player_id, game_id, ab, r, h, rbi, doubles, triples, hr, sb, k, bb)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            pid, game_id,
            _int(request.form.get("ab")), _int(request.form.get("r")),
            _int(request.form.get("h")), _int(request.form.get("rbi")),
            _int(request.form.get("doubles")), _int(request.form.get("triples")),
            _int(request.form.get("hr")), _int(request.form.get("sb")),
            _int(request.form.get("k")), _int(request.form.get("bb")),
        ),
    )
    conn.commit()
    conn.close()
    flash("Batting line added.", "success")
    return redirect(url_for("game_detail", game_id=game_id))


@app.route("/games/<int:game_id>/pitching", methods=["POST"])
def add_pitching(game_id):
    pid = _int(request.form.get("player_id"), 0)
    if not pid:
        flash("Select a pitcher.", "error")
        return redirect(url_for("game_detail", game_id=game_id))
    try:
        outs = db.ip_to_outs(request.form.get("ip", "0"))
    except ValueError as e:
        flash(str(e), "error")
        return redirect(url_for("game_detail", game_id=game_id))
    conn = db.get_conn()
    conn.execute(
        """INSERT INTO pitching_stats
           (player_id, game_id, outs, er, r, h, k, bb, w, l, sv)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            pid, game_id, outs,
            _int(request.form.get("er")), _int(request.form.get("r")),
            _int(request.form.get("h")), _int(request.form.get("k")),
            _int(request.form.get("bb")), _int(request.form.get("w")),
            _int(request.form.get("l")), _int(request.form.get("sv")),
        ),
    )
    conn.commit()
    conn.close()
    flash("Pitching line added.", "success")
    return redirect(url_for("game_detail", game_id=game_id))


@app.route("/batting/<int:row_id>/delete", methods=["POST"])
def delete_batting(row_id):
    game_id = request.form.get("game_id")
    conn = db.get_conn()
    conn.execute("DELETE FROM batting_stats WHERE id = ?", (row_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("game_detail", game_id=game_id))


@app.route("/pitching/<int:row_id>/delete", methods=["POST"])
def delete_pitching(row_id):
    game_id = request.form.get("game_id")
    conn = db.get_conn()
    conn.execute("DELETE FROM pitching_stats WHERE id = ?", (row_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("game_detail", game_id=game_id))


# --- players -----------------------------------------------------------------

@app.route("/players")
def players():
    conn = db.get_conn()
    rows = conn.execute(
        """SELECT p.*, t.name AS team_name, t.abbr AS team_abbr
           FROM players p LEFT JOIN teams t ON t.id = p.team_id
           ORDER BY t.name, p.type, p.name"""
    ).fetchall()
    conn.close()
    return render_template("players.html", players=rows, teams=all_teams())


@app.route("/players/add", methods=["POST"])
def add_player():
    name = request.form.get("name", "").strip()
    team_id = _int(request.form.get("team_id"), 0)
    ptype = request.form.get("type", "")
    if not name or ptype not in ("pitcher", "batter"):
        flash("Name and a valid type are required.", "error")
    else:
        conn = db.get_conn()
        conn.execute(
            "INSERT INTO players (name, team_id, type) VALUES (?, ?, ?)",
            (name, team_id or None, ptype),
        )
        conn.commit()
        conn.close()
        flash(f"Added {ptype} {name}.", "success")
    return redirect(url_for("players"))


@app.route("/players/<int:player_id>/type", methods=["POST"])
def set_player_type(player_id):
    ptype = request.form.get("type", "")
    if ptype not in ("batter", "pitcher"):
        flash("Invalid player type.", "error")
    else:
        conn = db.get_conn()
        conn.execute("UPDATE players SET type = ? WHERE id = ?", (ptype, player_id))
        conn.commit()
        conn.close()
        flash(f"Role changed to {ptype}.", "success")
    return redirect(request.referrer or url_for("players"))


@app.route("/players/<int:player_id>/delete", methods=["POST"])
def delete_player(player_id):
    conn = db.get_conn()
    conn.execute("DELETE FROM players WHERE id = ?", (player_id,))
    conn.commit()
    conn.close()
    flash("Player deleted.", "success")
    return redirect(url_for("players"))


@app.route("/players/<int:player_id>")
def player_detail(player_id):
    conn = db.get_conn()
    player = conn.execute(
        """SELECT p.*, t.name AS team_name FROM players p
           LEFT JOIN teams t ON t.id = p.team_id WHERE p.id = ?""",
        (player_id,),
    ).fetchone()
    if player is None:
        conn.close()
        flash("Player not found.", "error")
        return redirect(url_for("players"))

    # Batting is tracked for everyone (pitchers bat too).
    bat_totals = dict(conn.execute(
        """SELECT COUNT(*) AS g, COALESCE(SUM(ab),0) ab, COALESCE(SUM(r),0) r,
                  COALESCE(SUM(h),0) h, COALESCE(SUM(rbi),0) rbi,
                  COALESCE(SUM(doubles),0) doubles, COALESCE(SUM(triples),0) triples,
                  COALESCE(SUM(hr),0) hr, COALESCE(SUM(sb),0) sb,
                  COALESCE(SUM(k),0) k, COALESCE(SUM(bb),0) bb
           FROM batting_stats WHERE player_id = ?""",
        (player_id,),
    ).fetchone())
    bat_totals["avg"] = (bat_totals["h"] / bat_totals["ab"]) if bat_totals["ab"] else 0.0
    bat_log = conn.execute(
        """SELECT bs.*, g.date, g.id AS game_id FROM batting_stats bs
           JOIN games g ON g.id = bs.game_id
           WHERE bs.player_id = ? ORDER BY g.date, g.id""",
        (player_id,),
    ).fetchall()

    # Pitching is tracked only for pitchers.
    pit_totals = None
    pit_log = []
    if player["type"] == "pitcher":
        pit_totals = dict(conn.execute(
            """SELECT COUNT(*) AS g, COALESCE(SUM(outs),0) outs, COALESCE(SUM(er),0) er,
                      COALESCE(SUM(r),0) r, COALESCE(SUM(h),0) h, COALESCE(SUM(k),0) k,
                      COALESCE(SUM(bb),0) bb, COALESCE(SUM(w),0) w,
                      COALESCE(SUM(l),0) l, COALESCE(SUM(sv),0) sv
               FROM pitching_stats WHERE player_id = ?""",
            (player_id,),
        ).fetchone())
        pit_totals["ip"] = db.outs_to_ip(pit_totals["outs"])
        innings = pit_totals["outs"] / 3 if pit_totals["outs"] else 0
        pit_totals["era"] = (pit_totals["er"] * 9 / innings) if innings else 0.0
        raw = conn.execute(
            """SELECT ps.*, g.date, g.id AS game_id FROM pitching_stats ps
               JOIN games g ON g.id = ps.game_id
               WHERE ps.player_id = ? ORDER BY g.date, g.id""",
            (player_id,),
        ).fetchall()
        pit_log = [dict(r, ip=db.outs_to_ip(r["outs"])) for r in raw]

    conn.close()
    return render_template(
        "player_detail.html",
        player=player,
        bat_totals=bat_totals,
        bat_log=bat_log,
        pit_totals=pit_totals,
        pit_log=pit_log,
    )


if __name__ == "__main__":
    app.run(debug=True, port=5000)
