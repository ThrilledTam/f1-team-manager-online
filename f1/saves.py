"""Career saves — JSON files in saves/.

The save document is the career dict itself (see models.py): the exact same
document could later be stored in Firebase Firestore or Supabase without
changing its shape. No external database is used in v0.

Durability warning (also in the README): on Render free tier the server
filesystem is wiped on restart/sleep, so saves/ is best-effort. The durable
backup is Export (download the JSON) / Import (upload it back).
"""
import copy
import json
import os
import uuid
from datetime import datetime, timezone

SAVE_VERSION = 28  # v1.0.3: custom-names list grows to 242;
# migration appends any listed queued/pool names missing from an
# older career (never duplicating a name already present), so old
# careers gain the new drivers and the 80-season max. v1.0.2: EPSCI removed (prize money only);
# FIA announcements (default empty), bot drop memory on teams
# (bot_dropped, default empty), standings frozen-frame team on
# drivers (standings_team_id, backfilled from current/last team),
# Racing Point joins the stored pool. v1.0.1: team colours
# reverted to pre-v1.0.0
# (except Ford / Hispano-Suiza / Bugatti, which keep the v1.0.0
# colours); old saves without career_type are Stock only when the
# untouched 2026 grid proves it, else Modified. v1.0.0: bot traits
# revamped (one Primary +
# Auxiliary traits, per-trait levels — existing saves re-randomise),
# too-dark team colours brightened (existing careers recoloured),
# car perf ceiling 400 -> 500 (perf clamped), research gross pools,
# team notices trimmed to the latest 5 per team, lobby career
# setup fields (career_type / career_year / voting_on, defaults
# Modified / 2026 / On for old saves). v0.9.7: relation counter-proposals (edited +
# original terms on relation_proposals) + driver-initiated secret
# meetings (driver_meeting_requests / driver_meeting_cooldowns) +
# anti-rust tracking (seatless_seasons on every driver) + cheats
# bot-vote edits (cheat_bot_votes). v0.9.5: variable season length (season_length,
# next_season_length, calendar_vote) + bot team traits/aggression +
# the Team Traits toggle + relation-quality tracking (donations,
# tie start) + supply-offer rejection cooldowns + winter-break
# approach state (wb_phase/acceptances/picks/approach_paid) +
# reg_unadapted_initial. v0.9.1: the "Custom Team Retirements" toggle
# (custom_team_retirements, default OFF) + the stored pool grows
# 14 -> 19 (five more car companies) + the BMW / Maserati /
# Bentley colours are spaced out. v0.9.0: stored teams (the 14-team
# pool outside the grid) + joining/leaving state (cheat grid queue,
# leave-roll guard) + the manager assistant paid-round key + debt
# interest state (in_debt, debt_interest_last_race) + is_custom on
# teams. v0.8.5: manager assistant toggle on every team +
# celebration rounds_left (transient, never saved) on every team,
# default empty; private — stripped from the broadcast state, only
# ever sent to the owning team). v0.7.3: F2 promotions reworked (a
# T&R driver still racing in F2 keeps their F2 tally in the plain
# fields and their F1 results in f1_* fields — f2_tr + f1_points /
# f1_wins / f1_podiums / f1_best_pos / f1_best_finish_round; the
# v0.7.1 frozen-departure tally (f2_left + frozen values) is
# DROPPED on load) + gender ("M" / "F", backfilled from the five
# real female drivers, everyone else "M"). v0.7.2: season snapshots
# carry relationship data (supplier /
# supplied teams per year, captured at the rollover); the retirement
# formula is reworked (chance from age 30, gentler ramp,
# position-based decreases, NO maximum age). v0.7.1: random driver
# illness / injury (ill_* fields on every driver — default: no driver
# ill) + the slot a driver last held on a team (last_slot, for the
# winter-break re-sign offer). v0.7.0: hidden team reputation
# (team_rep on every team, 50.0 for migrated saves) + season
# snapshots (one per completed season, rebuilt from last_season /
# race_history for old saves) for the clickable champion years.
# v0.6.6: team relationships, second pass — the research cap is
# REMOVED entirely (setting, enforcement, bot cap); WANTED works for
# customer teams too; the junior income share (15% of race prize to
# the parent) + parent promotion/swap of junior drivers + the 3-round
# contract-break notice (break_notice on teams). v0.8.0: donation
# requests are REMOVED entirely (donation_requests on the career is
# dropped on load). v9 saves load fine: the removed cap fields are
# dropped on load and the new fields backfill to their defaults.
# v0.6: team relationships (supplier / customer / junior contracts,
# WANTED drivers) — new fields on teams (relation_years, wanted)
# + career-level relation_proposals; old saves backfill the 2026
# relations from the grid. v0.5: career GP totals (gp_starts /
# gp_wins on drivers) for the driver development contribution.
# v0.4.2: Driver Academy (academy_team_id on drivers,
# ai_academy_signed on teams), exponential T&R / academy fines
# instead of a hard T&R cap, table-driven rating growth (grow_rating
# replaces DSUS). v0.4: standings sort (best finish + earliest
# round), F2 standings, constructors' wins, Test & Reserve drivers,
# winter break 3-round offer flow, regulation adaptation/research
# model. v0.3: champion history pre-filled 2000–2025 + appended per
# in-game season (age / trophies / winning team); no upfront signing
# cost, break-cost formula, contract choice. v0.2.1: per-team points
# (team_points) + last team (last_team_id) on drivers. v0.2:
# prev_driver_order (standings carry-over). v0.1: results stages,
# circuit per round, full GP history.


def _season_from_history(doc, year):
    """Best-effort rebuild of one season's final standings from
    race_history (the race tables are the only record once the
    season's points have been reset). Qual head-to-head is rebuilt
    from the qual tables too. Returns {year, drivers, teams} in
    final order, or None when there is no race history for that
    year. v0.7.0: a race pos can be the string 'DNF' — only numeric
    positions count toward wins / podiums / best finish / finish
    sums (a DNF still banks its 0 points for driver and team).
    Without that guard the rebuild crashes on any season with a DNF
    (TypeError comparing 'DNF' to an int)."""
    entries = [e for e in doc.get("race_history") or []
               if e.get("year") == year and e.get("race")]
    if not entries:
        return None
    drivers = {d["id"]: d for d in doc.get("drivers") or []}
    teams = {t["id"]: t for t in doc.get("teams") or []}
    dstat = {}
    tstat = {}
    qual_h2h = {}
    for e in entries:
        rnd = e.get("round") or 99
        for row in e.get("race") or []:
            did, tid, pos = row.get("driver_id"), row.get("team_id"), row.get("pos")
            pts = row.get("points") or 0
            if did and did in drivers and pos is not None:
                s = dstat.setdefault(did, {"points": 0, "wins": 0, "podiums": 0,
                                           "best_pos": None, "best_round": None,
                                           "finish_sum": 0, "finish_count": 0})
                s["points"] += pts
                # v0.4.1: the team the driver raced for — from the race
                # rows, not the driver's current team_id (a driver who
                # left at contract end, e.g. Piastri, has team_id None
                # in the save, but still raced for the team last
                # season). Overwritten per row, so it ends as the team
                # of their last race of the season.
                if tid:
                    s["team_id"] = tid
                if pos == 1:
                    s["wins"] += 1
                if isinstance(pos, int):
                    if pos <= 3:
                        s["podiums"] += 1
                    if s["best_pos"] is None or pos < s["best_pos"]:
                        s["best_pos"] = pos
                        s["best_round"] = rnd
                    s["finish_sum"] += pos
                    s["finish_count"] += 1
            if tid and tid in teams and pos is not None:
                s = tstat.setdefault(tid, {"points": 0, "wins": 0,
                                           "best_pos": None, "best_round": None})
                s["points"] += pts
                if pos == 1:
                    s["wins"] += 1
                if isinstance(pos, int):
                    if s["best_pos"] is None or pos < s["best_pos"]:
                        s["best_pos"] = pos
                        s["best_round"] = rnd
        # Qualifying head-to-head, from the qual table of this round.
        by_team = {}
        for row in e.get("qual") or []:
            if row.get("driver_id") and row.get("team_id") and row.get("pos") is not None:
                by_team.setdefault(row["team_id"], []).append(row)
        for rows in by_team.values():
            if len(rows) >= 2:
                best = min(rows, key=lambda r: r["pos"])
                qual_h2h[best["driver_id"]] = qual_h2h.get(best["driver_id"], 0) + 1
    prev_d = {did: i for i, did in enumerate(doc.get("prev_driver_order") or [])}

    def dkey(item):
        did, s = item
        return (-s["points"], -s["wins"],
                s["best_pos"] if s["best_pos"] is not None else 99,
                s["best_round"] if s["best_round"] is not None else 99,
                prev_d.get(did, len(prev_d)),
                drivers[did].get("name", ""))

    drv_list = []
    for did, s in sorted(dstat.items(), key=dkey):
        d = drivers[did]
        team = teams.get(s.get("team_id")) or {}
        drv_list.append({
            "id": did, "name": d["name"],
            "team": team.get("name", ""), "team_id": s.get("team_id"),
            "points": s["points"], "wins": s["wins"],
            "podiums": s["podiums"], "best_pos": s["best_pos"],
            "qual_h2h": qual_h2h.get(did, 0),
            "avg_finish": round(s["finish_sum"] / s["finish_count"], 1)
                          if s["finish_count"] else None,
        })

    def tkey(item):
        tid, s = item
        return (-s["points"], -s["wins"],
                s["best_pos"] if s["best_pos"] is not None else 99,
                s["best_round"] if s["best_round"] is not None else 99,
                teams[tid].get("name", ""))

    team_list = [{"id": tid, "name": teams[tid]["name"],
                  "points": s["points"], "wins": s["wins"],
                  "best_pos": s["best_pos"]}
                 for tid, s in sorted(tstat.items(), key=tkey)]
    return {"year": year, "drivers": drv_list, "teams": team_list}


def _reconstruct_last_season(doc):
    """Best-effort last-season snapshot for a v5 winter-break save,
    rebuilt from race_history (the season just finished is year - 1).
    The v0.3 end_of_season already reset every driver's points to 0,
    so the race tables are the only record of the final standings.
    See _season_from_history."""
    return _season_from_history(doc, (doc.get("year") or 1) - 1)


def migrate_save(doc):
    """Fill in v0.1 fields missing from a v0 save (version 1), so old saves
    still load. Rounds played under v0 have no circuit and no full qual/race
    tables in history — those entries keep their top3 and show as
    'Round N' with no tables to revisit."""
    if not isinstance(doc, dict):
        return doc
    _incoming_version = doc.get("version") or 0
    doc.setdefault("results_vote", [])
    doc.setdefault("results_stage", None)
    # v0.2: standings carry-over — old saves open in tie-break order.
    doc.setdefault("prev_driver_order", [])
    # v0.2: constructor points banked from departed drivers.
    for team in doc.get("teams") or []:
        team.setdefault("points_kept", 0)
    # v0.2.1: per-team points + last team on every driver. Old saves
    # have neither: a driver's championship points are the best
    # available stand-in for points scored for their current team,
    # and their last team is their current team (free agents have none).
    for d in doc.get("drivers") or []:
        if "team_points" not in d:
            d["team_points"] = d.get("points", 0) if d.get("status") == "f1" else 0
        d.setdefault("last_team_id", d.get("team_id"))
        # v0.7.1: illness / injury state (default: no driver ill, no
        # substitute) and the slot the driver last held on a team
        # (default: unknown — the winter-break re-sign offer
        # defaults to Seat 1).
        d.setdefault("ill_until_round", None)
        d.setdefault("ill_label", None)
        d.setdefault("ill_seat", None)
        d.setdefault("ill_sub_id", None)
        d.setdefault("ill_sub_for", None)
        d.setdefault("ill_sub_from", None)
        d.setdefault("last_slot", None)
        # v0.7.3: the F2 rework — a driver still racing in F2 while
        # holding an F1 T&R contract (f2_tr) and their separate F1
        # tally (f1_* fields, default 0 / None), plus gender ("M" /
        # "F" — the five real female drivers, everyone else "M").
        # The v0.7.1 frozen-departure tally (f2_left + frozen
        # values) is DROPPED: a driver who left F2 for F1 under the
        # old rule keeps their plain fields as their F1 tally and
        # is simply no longer in F2 (f2_tr stays False).
        d.pop("f2_left", None)
        d.pop("f2_points", None)
        d.pop("f2_wins", None)
        d.pop("f2_best_pos", None)
        d.pop("f2_best_finish_round", None)
        d.setdefault("f2_tr", False)
        d.setdefault("f1_points", 0)
        d.setdefault("f1_wins", 0)
        d.setdefault("f1_podiums", 0)
        d.setdefault("f1_best_pos", None)
        d.setdefault("f1_best_finish_round", None)
        from .models import FEMALE_DRIVERS
        d.setdefault("gender",
                     "F" if d.get("name") in FEMALE_DRIVERS else "M")
        # v0.7.5: the cheats-menu 'Retire at season end' toggle
        # (default OFF — only settable while the master is on).
        d.setdefault("retire_at_season_end", False)
        # v0.8.0: driver happiness + loyalty, per (driver, team)
        # relation. Older saves have none: every current relation
        # starts neutral (happiness 3.0) with medium loyalty (3.0 —
        # these drivers have tenure at their teams already, so they
        # do not start at the fresh-signing 1.0). A driver with no
        # current team keeps an empty relation map and sits at
        # neutral until signed. The "current" value is the value for
        # the driver's current team (or, for a free agent, the last
        # team they were at).
        d.setdefault("happiness", 3.0)
        d.setdefault("loyalty", 3.0)
        d.setdefault("happiness_by_team", {})
        d.setdefault("loyalty_by_team", {})
        d.setdefault("tuning_against_streak", 0)
        d.setdefault("tr_bench_races", 0)
        d.setdefault("activity_round", None)
        _rel_team = (d.get("team_id")
                     if d.get("status") in ("f1", "tr")
                     else d.get("academy_team_id"))
        if _rel_team:
            d["happiness_by_team"].setdefault(_rel_team, 3.0)
            d["loyalty_by_team"].setdefault(_rel_team, 3.0)
            d["happiness"] = d["happiness_by_team"][_rel_team]
            d["loyalty"] = d["loyalty_by_team"][_rel_team]
        elif d.get("last_team_id") and d["last_team_id"] in d.get("happiness_by_team", {}):
            d["happiness"] = d["happiness_by_team"][d["last_team_id"]]
            d["loyalty"] = d["loyalty_by_team"].get(d["last_team_id"], 3.0)
    # v0.3: champion history. A save from before v0.3 has none, or only
    # in-game rows (v0.2 appended {year, driver, team, points} per
    # completed season). Either way it gains the real 2000–2025 table
    # (v0.9.3 extended it down to 2000 — existing saves pick the
    # 2000–2009 rows up here) for any year it does not already have,
    # keeping any in-game rows (e.g. a simulated 2026) in place,
    # sorted by year. Rows that predate the new fields show "—" for
    # age / trophies / winning team in the UI.
    from .data import CHAMPION_HISTORY_2000_2025
    existing = doc.get("champion_history") or []
    have_years = {r.get("year") for r in existing}
    merged = ([dict(r) for r in CHAMPION_HISTORY_2000_2025
               if r["year"] not in have_years]
              + [dict(r) for r in existing])
    for r in merged:
        r.setdefault("age", None)
        r.setdefault("trophies", None)
        r.setdefault("winning_team", None)
    merged.sort(key=lambda r: r.get("year") or 0)
    doc["champion_history"] = merged
    # v0.3: race-history top-3 entries gain team_id (for the grid's
    # team colours). Old entries resolve it from the team name.
    by_name = {t.get("name"): t.get("id") for t in doc.get("teams") or []}
    for entry in doc.get("race_history") or []:
        for item in entry.get("top3") or []:
            if "team_id" not in item:
                item["team_id"] = by_name.get(item.get("team"))
    # v0.4: standings tie-break tracking (best finish + the round it
    # was achieved, podiums, qualifying head-to-head, finishing
    # positions) on every driver; regulation state + season wins on
    # every team. T&R drivers are just a driver status ('tr') — no
    # separate migration needed.
    for d in doc.get("drivers") or []:
        d.setdefault("best_finish_round", None)
        d.setdefault("season_podiums", 0)
        d.setdefault("season_qual_h2h", 0)
        d.setdefault("finish_sum", 0)
        d.setdefault("finish_count", 0)
    # v0.4.4: F1 starts this season (the standings rule — a driver who
    # raced in F1 stays registered even with 0 points). Old saves have
    # no f1_races, so backfill it from finish_count for every driver
    # who was NOT racing F2 (their finishes came from F1 races);
    # F2 drivers start at 0, and a promoted F2 driver is reset to 0
    # on signing anyway (game._sign_driver_common).
    for d in doc.get("drivers") or []:
        d.setdefault("f1_races",
                     d.get("finish_count", 0) if d.get("status") != "f2" else 0)
    # v0.5: career GP totals (the development contribution). Old
    # saves have no gp_starts / gp_wins — backfill them from the
    # start-of-2026 table by name (data.CAREER_STATS); drivers not
    # in the table (juniors, F2, fictional) get (0, 0). Races already
    # played in the save are NOT added on top: the table is the
    # pre-career total, and the in-save f1_races count is the
    # this-season tally, so a migrated driver's totals are the table
    # values plus whatever they race from here on.
    from .data import CAREER_STATS
    for d in doc.get("drivers") or []:
        starts, wins = CAREER_STATS.get(d.get("name"), (0, 0))
        d.setdefault("gp_starts", starts)
        d.setdefault("gp_wins", wins)
    # v0.4.2: Driver Academy affiliation on every driver (None =
    # no academy) and the bot academy quota on every team. Existing
    # saves migrate with empty academies and their current T&R state
    # untouched — the 2026-start T&R / academy assignments only
    # apply to NEW careers (build_new_career).
    for d in doc.get("drivers") or []:
        d.setdefault("academy_team_id", None)
    for team in doc.get("teams") or []:
        team.setdefault("ai_academy_signed", False)
    # v0.6: team relationships. Old saves (v8 and earlier) have the
    # grid's supplier data but no contract state: backfill
    # supplier_id / sup_stage from the 2026 grid by team name (a
    # custom team is not in the grid and stays independent),
    # relation_years = 2 for a supplied team (the 2026 starting
    # deal), 0 otherwise, and the new fields default to empty. A
    # save that already has relation state (v9) is left untouched —
    # setdefault only fills what is missing.
    from .data import GRID_2026
    from .game import RELATION_START_YEARS
    grid_by_name = {t.get("name"): t for t in GRID_2026.get("teams") or []}
    teams_by_name = {t.get("name"): t for t in doc.get("teams") or []}
    _grid_names = set(grid_by_name)
    for team in doc.get("teams") or []:
        grid = grid_by_name.get(team.get("name")) or {}
        if team.get("supplier_id") is None and grid.get("supplier"):
            sup = teams_by_name.get(grid["supplier"])
            if sup:
                team["supplier_id"] = sup.get("id")
                team["supplier_name"] = grid["supplier"]
        if "sup_stage" not in team:
            team["sup_stage"] = int(grid.get("sup_stage") or 0)
        team.setdefault("relation_years",
                        RELATION_START_YEARS if team.get("sup_stage") else 0)
        # v0.6.6: the research cap is removed entirely — a v9 save
        # may still carry research_cap / research_spent_season; drop
        # them on load so no stale cap can ever be read again.
        team.pop("research_cap", None)
        team.pop("research_spent_season", None)
        team.setdefault("wanted", [])
        # v0.7.0: hidden team reputation — every team starts at 50
        # in a fresh career; older saves backfill to the neutral 50
        # (there is no history to learn it from).
        team.setdefault("team_rep", 50.0)
        # v0.7.4: per-team Notes — older saves backfill to an empty
        # list (no notes yet).
        team.setdefault("notes", [])
        # v0.6.6: the junior income share (last race / this season,
        # paid and received) and the pending contract-break notice.
        team.setdefault("break_notice", None)
        team.setdefault("junior_share_last_race", 0.0)
        team.setdefault("junior_share_season", 0.0)
        team.setdefault("junior_share_received_last_race", 0.0)
        team.setdefault("junior_share_received_season", 0.0)
        # v0.8.3: once-per-season activity uses — an older save has
        # none recorded, so every activity is available.
        team.setdefault("activities_used", [])
        # v0.8.5: the manager assistant toggle — an older save has
        # none recorded, so it starts OFF (no charges, no auto-moves).
        team.setdefault("manager_assistant", False)
        # v0.9.0: the assistant's paid-round key (None = no round
        # paid yet), the debt flag + last-race interest, and whether
        # the team is fully custom (a team not in the 2026 grid is
        # custom — that is how an old save's custom team is
        # recognised; new custom teams are flagged at creation).
        team.setdefault("assistant_paid_key", None)
        team.setdefault("in_debt", False)
        team.setdefault("debt_interest_last_race", 0.0)
        team.setdefault("is_custom", team.get("name") not in _grid_names)
    # v0.9.0: the stored-teams pool — an older save has none, so it
    # gains the 19-team pool (4 former teams + 15 car companies),
    # minus any name already on the grid (a custom team could share
    # a stored team's name). A save that already has stored teams
    # keeps them (a team that left stays stored).
    if "stored_teams" not in doc:
        from .data import STORED_TEAMS_2026
        from .game import CUSTOM_TEAM_MONEY, CUSTOM_TEAM_REL
        from .models import make_team
        on_grid = {t.get("name") for t in doc.get("teams") or []}
        doc["stored_teams"] = []
        for entry in STORED_TEAMS_2026:
            if entry["name"] in on_grid:
                continue
            stored = make_team({
                "name": entry["name"], "colour": entry["colour"],
                "money": CUSTOM_TEAM_MONEY, "c_wins": entry["c_wins"],
                "perf": 150.0, "rel": CUSTOM_TEAM_REL,
                "supplier": None, "sup_stage": 0,
            })
            stored["team_rep"] = 50.0
            doc["stored_teams"].append(stored)
    # v0.9.0: the cheats grid queue + the leave-roll guard (empty /
    # None for an older save) and the queued pop-ups (transient —
    # never saved, dropped on load like the celebration).
    doc.setdefault("cheat_grid_queue", [])
    doc.setdefault("leave_roll_done", None)
    doc.pop("pending_popups", None)
    doc.setdefault("relation_proposals", [])
    # v0.9.1 (4): the "Custom Team Retirements" toggle — an older
    # save has none recorded, so it starts OFF (the automatic
    # team-leaving roll runs, as before).
    doc.setdefault("custom_team_retirements", False)
    # v0.9.1 (3/5): the stored pool grows 14 -> 19 and three
    # colours change. A save that already has stored teams gains
    # the five new companies (appended, in pool order) and the new
    # BMW / Maserati / Bentley colours — but ONLY where the stored
    # colour is still the OLD pool colour, so a team that left the
    # grid keeps the colour it raced with.
    if "stored_teams" in doc:
        from .data import STORED_TEAMS_2026
        from .game import CUSTOM_TEAM_MONEY, CUSTOM_TEAM_REL
        from .models import make_team
        _v091_old_colours = {"BMW": "#0066B1", "Maserati": "#0E4C92",
                             "Bentley": "#1F3A5F"}
        _v091_new_colours = {e["name"]: e["colour"]
                             for e in STORED_TEAMS_2026}
        _have = {t.get("name") for t in doc["stored_teams"]}
        _on_grid = {t.get("name") for t in doc.get("teams") or []}
        for t in doc["stored_teams"]:
            _old = _v091_old_colours.get(t.get("name"))
            if _old and t.get("colour") == _old:
                t["colour"] = _v091_new_colours[t["name"]]
        for entry in STORED_TEAMS_2026:
            if entry["name"] in _have or entry["name"] in _on_grid:
                continue
            stored = make_team({
                "name": entry["name"], "colour": entry["colour"],
                "money": CUSTOM_TEAM_MONEY, "c_wins": entry["c_wins"],
                "perf": 150.0, "rel": CUSTOM_TEAM_REL,
                "supplier": None, "sup_stage": 0,
            })
            stored["team_rep"] = 50.0
            doc["stored_teams"].append(stored)
    # v0.6.6: pending donation requests between supplied teams.
    # v0.8.2: the championship celebration is transient (derived at
    # race end, shown once on the dashboard) — it is never saved.
    # An old save carrying one (e.g. exported mid-dashboard) imports
    # cleanly without it.
    doc.pop("celebration", None)
    # v0.8.0: donation requests are REMOVED entirely (the cousin
    # drained the Mercedes bot dry) — an old save carrying pending
    # requests imports cleanly, the field is dropped.
    doc.pop("donation_requests", None)
    # v0.8.0: secret meetings, media rumours, driver messages and
    # team notices — empty for an older save (nothing to backfill).
    doc.setdefault("meetings", [])
    doc.setdefault("meeting_cooldowns", {})
    doc.setdefault("media_rumours", [])
    doc.setdefault("driver_messages", [])
    doc.setdefault("team_notices", [])
    # v0.8.1: transfers are structured dicts now (see game.
    # log_transfer) so the UI can show when each move happened and
    # style the names. Old saves carry plain strings — wrap them
    # (no date known, so no round label) and drop any junior-share
    # payment lines (those are no longer transfers at all).
    doc["transfers"] = [
        {"text": t, "year": None, "round": None, "label": None}
        if isinstance(t, str) else t
        for t in (doc.get("transfers") or [])
        if not (isinstance(t, str) and "junior share" in t)
        and not (isinstance(t, dict)
                 and "junior share" in (t.get("text") or ""))]
    # v0.7.5: the cheats-menu master toggle (default OFF).
    doc.setdefault("custom_retirements", False)
    for team in doc.get("teams") or []:
        team.setdefault("reg_total", 0.0)
        team.setdefault("reg_adapted", 0.0)
        team.setdefault("reg_unadapted", 0.0)
        team.setdefault("reg_pending", False)
        team.setdefault("season_wins", 0)
        team.setdefault("best_finish_round", None)
    # v0.4: constructors' carry-over order, the last-season snapshot
    # (winter-break review + offer resolution order), and the
    # winter-break flow state.
    doc.setdefault("prev_team_order", [])
    doc.setdefault("wb_round", 0)
    doc.setdefault("wb_offers", {})
    doc.setdefault("wb_ready", [])
    doc.setdefault("wb_done", False)
    doc.setdefault("pending_reg_year", None)
    doc.setdefault("pending_reg_kind", None)
    if "last_season" not in doc or doc.get("last_season") is None:
        doc["last_season"] = _reconstruct_last_season(doc)
    if doc.get("phase") == "winter_break" and not doc.get("wb_done"):
        # A v5 winter-break save enters the new 3-round offer flow at
        # round 1 (its reg change was already applied under v0.3, so
        # reg_pending stays False and no reg change is applied again
        # when the break ends). Bot offers for round 1 are generated
        # when the career starts (server.py start_career), after the
        # humans have picked their teams — never at load, when every
        # team is still flagged AI (v0.4.1).
        if not doc.get("wb_round"):
            doc["wb_round"] = 1
        doc.setdefault("wb_offers", {})
        doc.setdefault("wb_ready", [])
        if not doc.get("prev_team_order") and doc.get("last_season"):
            doc["prev_team_order"] = [t["id"] for t in doc["last_season"]["teams"]]
    # v0.7.0: season snapshots — one per completed season, for the
    # clickable champion years. A save that already has them is left
    # alone; an older save rebuilds them from the data it has: the
    # season just finished from last_season, earlier seasons from
    # race_history (reconstructed, DNF rows included). Seasons are
    # appended in year order, so the champion table can index them.
    if "season_snapshots" not in doc:
        from .game import season_snapshot
        snaps = []
        ls = doc.get("last_season")
        if ls:
            snaps.append(season_snapshot(ls))
        done_years = {s["year"] for s in snaps}
        for y in sorted({e.get("year") for e in doc.get("race_history") or []
                         if e.get("year") is not None}):
            if y in done_years:
                continue
            rec = _season_from_history(doc, y)
            if rec:
                snaps.append(season_snapshot(rec))
        snaps.sort(key=lambda s: s.get("year") or 0)
        doc["season_snapshots"] = snaps
    # v0.7.2 (save v13): season snapshots gain relationship data.
    # A snapshot built at a v0.7.2 rollover already carries it (see
    # game.season_snapshot), so this only touches snapshots that
    # lack it — and only the 2026 one can be backfilled, from the
    # code's own 2026 grid (grid_by_name, above): Mercedes supplies
    # McLaren / Williams / Alpine as customers, Red Bull supplies
    # Racing Bulls as its junior, Ferrari supplies Haas / Cadillac
    # as customers; everyone else was independent. 2027/2028
    # snapshots keep NO relationship data — do NOT fabricate it.
    # The detail view omits the relationship line for those years
    # instead of showing the live teams' current relations.
    for snap in doc.get("season_snapshots") or []:
        if snap.get("year") != 2026:
            continue
        teams = snap.get("teams") or []
        if not teams or any("supplier_id" in t for t in teams):
            continue
        by_name = {t.get("name"): t for t in teams}
        for entry in teams:
            grid = grid_by_name.get(entry.get("name")) or {}
            sup_name = grid.get("supplier")
            sup = by_name.get(sup_name) if sup_name else None
            entry["supplier_id"] = sup["id"] if sup else None
            entry["supplier_name"] = sup_name
            entry["sup_stage"] = int(grid.get("sup_stage") or 0)
        for entry in teams:
            entry["supplies"] = [{
                "id": t["id"], "name": t["name"],
                "kind": "junior" if t.get("sup_stage") == 2 else "customer",
            } for t in teams if t.get("supplier_id") == entry["id"]]
    # A career saved mid-results under v0 never existed (v0 had no results
    # stages), but guard anyway: drop back to the dashboard round.
    if doc.get("phase") == "race_results":
        doc["phase"] = "round"
    if "circuit" not in doc or doc.get("circuit") is None:
        from .data import circuit_for_round
        gp = circuit_for_round(doc.get("round") or 1)
        doc["circuit"] = gp["name"]
        doc["circuit_laps"] = gp["laps"]
    for entry in doc.get("race_history") or []:
        entry.setdefault("circuit", f"Round {entry.get('round')}")
        entry.setdefault("laps", None)
        entry.setdefault("qual", None)   # None = no full table recorded (v0)
        entry.setdefault("race", None)
    # Strip any absolute times that slipped into stored results rows.
    for key in ("last_qual", "last_race"):
        for row in doc.get(key) or []:
            row.pop("time", None)
    for entry in doc.get("race_history") or []:
        for key in ("qual", "race"):
            for row in entry.get(key) or []:
                row.pop("time", None)
    # v0.9.5 (save v23): variable season length + the calendar
    # vote, bot team traits, relation-quality tracking, supply
    # rejection cooldowns, winter-break approach state, and the reg
    # freeze snapshot. Existing careers keep their 12-round season;
    # grid teams get randomised traits (deterministic per team id);
    # stored teams stay trait-less until they join.
    from .game import seeded_bot_traits_for as _seeded_bot_traits_for
    if not doc.get("season_length"):
        doc["season_length"] = 12
    doc.setdefault("next_season_length", None)
    doc.setdefault("calendar_vote", None)
    doc.setdefault("team_traits_custom", False)
    doc.setdefault("relation_cooldowns", {})
    doc.setdefault("wb_phase", "approaches")
    doc.setdefault("wb_acceptances", {})
    doc.setdefault("wb_picks", {})
    doc.setdefault("wb_approach_paid", {})
    doc.setdefault("wb_meeting_paid", {})
    doc.setdefault("wb_last_results", [])
    for team in doc.get("teams") or []:
        team.setdefault("bot_traits", None)
        team.setdefault("relation_donations_count", 0)
        team.setdefault("relation_donations_total", 0.0)
        if team.get("sup_stage"):
            team.setdefault("relation_since_year", doc.get("year"))
        else:
            team.setdefault("relation_since_year", None)
        if "reg_unadapted_initial" not in team:
            team["reg_unadapted_initial"] = float(
                team.get("reg_unadapted") or 0.0)
    for team in doc.get("stored_teams") or []:
        team.setdefault("bot_traits", None)
        team.setdefault("relation_donations_count", 0)
        team.setdefault("relation_donations_total", 0.0)
        team.setdefault("relation_since_year", None)
        team.setdefault("reg_unadapted_initial", 0.0)
    # v0.9.7 (save v24): relation counter-proposal state (edited /
    # original terms ride on the proposal dicts — old proposals
    # simply lack them), driver-initiated secret meetings, the
    # anti-rust seatless-seasons counter on every driver, and the
    # cheats bot-vote edits.
    doc.setdefault("driver_meeting_requests", [])
    doc.setdefault("driver_meeting_cooldowns", {})
    doc.setdefault("cheat_bot_votes", {})
    for d in doc.get("drivers") or []:
        d.setdefault("seatless_seasons", 0)
    # v1.0.0 (save v25): bot traits revamped, colours brightened,
    # perf ceiling 500, research gross pools, notices latest-5,
    # lobby career-setup fields.
    from .game import valid_bot_traits as _valid_bot_traits
    # Too-dark team colours (v1.0.0 item 9): recoloured by team
    # identity for grid + stored teams, and by exact old hex for a
    # custom team that picked one of the old dark presets.
    _recolour_by_name = {
        "Red Bull": "#4361EE", "Alfa Romeo": "#C1121F",
        "Ford": "#0057FF", "Bugatti": "#00B4D8",
        "Jaguar": "#00A878", "Peugeot": "#B565D8",
        "Hispano-Suiza": "#C9184A", "Rolls-Royce": "#9D4EDD",
    }
    _recolour_by_hex = {
        "#145984": "#4361EE", "#9B0000": "#C1121F",
        "#00095B": "#0057FF", "#0055A4": "#00B4D8",
        "#00503F": "#00A878", "#7A1FA2": "#B565D8",
        "#6E1423": "#C9184A", "#4A235A": "#9D4EDD",
        "#8B4513": "#B5651D", "#2D3436": "#636E72",
        "#AD1457": "#E84393",
    }
    for team in (doc.get("teams") or []) + (doc.get("stored_teams") or []):
        # v1.0.1: the v25 brightening only runs on a pre-v25 save —
        # re-running it on a v25 save would overwrite a colour the
        # player customised in v1.0.0 before the v26 revert below
        # gets to check it.
        if _incoming_version < 25:
            if team.get("name") in _recolour_by_name:
                team["colour"] = _recolour_by_name[team["name"]]
            elif str(team.get("colour") or "").upper() in _recolour_by_hex:
                team["colour"] = _recolour_by_hex[
                    str(team["colour"]).upper()]
        # Perf ceiling 400 -> 500: existing perf values are kept,
        # only clamped into the new range (headroom is the point).
        try:
            team["perf"] = max(0.0, min(500.0, float(team.get("perf") or 0.0)))
        except (TypeError, ValueError):
            team["perf"] = 150.0
        team.setdefault("perf_res_gross", 0.0)
        team.setdefault("reli_res_gross", 0.0)
        team.pop("traits", None)
        team.pop("aggression", None)
    # Traits: an existing career's traits are re-randomised once
    # on the v25 migration (the old 1-2 traits + general aggression
    # shape is gone); a v25 save keeps its traits (cheats edits
    # included) on later loads.
    for team in doc.get("teams") or []:
        if _incoming_version < 25 or _valid_bot_traits(
                team.get("bot_traits")) is None:
            team["bot_traits"] = _seeded_bot_traits_for(
                str(team.get("id") or team.get("name") or "") + ":v25")
    for team in doc.get("stored_teams") or []:
        if _valid_bot_traits(team.get("bot_traits")) is None:
            team["bot_traits"] = None
    # Junior forced-swap lock (v1.0.0): absent in old saves = none.
    for d in doc.get("drivers") or []:
        d.setdefault("junior_lock_year", None)
    # Team notices: latest 5 per team.
    _notices = doc.get("team_notices") or []
    _kept = []
    _counts = {}
    for notice in reversed(_notices):
        tid = notice.get("team_id")
        _counts[tid] = _counts.get(tid, 0) + 1
        if _counts[tid] <= 5:
            _kept.append(notice)
    doc["team_notices"] = list(reversed(_kept))
    # v1.0.1 (save v26): colours reverted to pre-v1.0.0 — Matthew
    # found the brightened set drifted too far from the true
    # colours (Red Bull looked like Williams). Ford, Hispano-Suiza
    # and Bugatti KEEP their v1.0.0 colours. A team is only
    # recoloured when its colour is exactly the v1.0.0 hex for that
    # identity (or exactly a brightened custom preset hex), so a
    # colour the player customised to something else is untouched.
    if _incoming_version < 26:
        _revert_by_name = {
            "Red Bull": ("#4361EE", "#145984"),
            "Alfa Romeo": ("#C1121F", "#9B0000"),
            "Jaguar": ("#00A878", "#00503F"),
            "Peugeot": ("#B565D8", "#7A1FA2"),
            "Rolls-Royce": ("#9D4EDD", "#4A235A"),
        }
        _revert_by_hex = {
            "#B5651D": "#8B4513", "#636E72": "#2D3436",
            "#E84393": "#AD1457",
        }
        for team in (doc.get("teams") or []) \
                + (doc.get("stored_teams") or []):
            colour = str(team.get("colour") or "").upper()
            pair = _revert_by_name.get(team.get("name"))
            if pair and colour == pair[0]:
                team["colour"] = pair[1]
            elif colour in _revert_by_hex:
                team["colour"] = _revert_by_hex[colour]
    # Lobby career setup fields. v1.0.1: an old save (no
    # career_type) is Stock only when that is provable — still in
    # its first season (2026, no races run) with the grid signature
    # exactly the untouched Stock grid and no custom team. Anything
    # else (later seasons, joins/leaves, edited lineups) cannot be
    # told apart from a Modified start, so it defaults to Modified
    # (Matthew's rule). A save that carries career_type keeps it —
    # a career that started Stock stays Stock in later seasons.
    if "career_type" not in doc:
        _stock = False
        if (doc.get("year") == 2026
                and not doc.get("season_index")
                and not doc.get("race_history")
                and not any(t.get("is_custom")
                            for t in doc.get("teams") or [])):
            try:
                from .game import (career_grid_signature
                                   as _career_grid_signature,
                                   stock_grid_signature
                                   as _stock_grid_signature)
                _stock = (_career_grid_signature(doc)
                          == _stock_grid_signature())
            except Exception:
                _stock = False
        doc["career_type"] = "stock" if _stock else "modified"
    doc.setdefault("career_year", 2026)
    doc.setdefault("voting_on", True)
    # v1.0.2 (save v27): FIA announcements start empty on an old
    # save; every team gains an empty bot drop memory; every
    # driver gains the standings frozen-frame team, backfilled
    # from the team they race for now (main seat) or last raced
    # for. Racing Point joins the stored pool via the pool-growth
    # step above (STORED_TEAMS_2026 now carries it). Idempotent:
    # setdefault / only-when-absent throughout.
    # v1.0.3 (save v28): append any custom queued/pool names from
    # the current list that this career does not have yet (entered,
    # retired or still waiting — matched by name, so a name already
    # in the career is never duplicated). Appended drivers wait in
    # the pool in list order, behind everyone already waiting, and
    # enter through the normal F2 refill. Idempotent: a second
    # migration finds every name present and appends nothing. This
    # is what lets pre-v1.0.3 careers run to the 80-season max.
    try:
        from .data import GRID_2026 as _GRID_2026
        from .models import make_driver as _make_driver
        _present = {d.get("name") for d in doc.get("drivers") or []}
        for _entry in list(_GRID_2026["queued"]) + list(_GRID_2026["pool"]):
            if _entry["name"] not in _present:
                doc.setdefault("drivers", []).append(
                    _make_driver(_entry, status="pool"))
                _present.add(_entry["name"])
    except Exception:
        pass
    doc.setdefault("fia_announcements", [])
    for team in (doc.get("teams") or []) + (doc.get("stored_teams") or []):
        team.setdefault("bot_dropped", {})
    for d in doc.get("drivers") or []:
        if "standings_team_id" not in d:
            d["standings_team_id"] = (
                d.get("team_id") if d.get("status") == "f1"
                else d.get("last_team_id"))
    # v0.7.2: a document that has been through every migration step
    # above IS at the current format, so it reports the current
    # version — an old save loaded through load_save used to keep
    # reporting its file version (v10) even after the v13 steps had
    # run. The write paths stamp the same value anyway (see
    # save_career / import_save); stamping here is idempotent, and
    # every step above is unconditional, so a second migration is a
    # no-op.
    doc["version"] = SAVE_VERSION
    return doc


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def _path(saves_dir, save_id):
    return os.path.join(saves_dir, f"{save_id}.json")


def save_career(career, name, saves_dir):
    """Write the career to saves/{save_id}.json. Returns the save meta."""
    os.makedirs(saves_dir, exist_ok=True)
    doc = copy.deepcopy(career)
    # v0.8.2: the championship celebration is transient — never
    # persisted (it is re-derived at the next race end).
    doc.pop("celebration", None)
    # v0.9.0: the queued pop-ups are transient too — never persisted
    # (the server re-queues them only when a charge / warning fires).
    doc.pop("pending_popups", None)
    save_id = doc.get("save_id") or uuid.uuid4().hex[:12]
    doc["save_id"] = save_id
    doc["version"] = SAVE_VERSION
    doc["name"] = name or doc.get("name") or "Untitled career"
    doc["saved_at"] = _now_iso()
    with open(_path(saves_dir, save_id), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2)
    return save_meta(doc)


def save_meta(doc):
    return {
        "save_id": doc.get("save_id"),
        "name": doc.get("name"),
        "host": doc.get("host"),
        "year": doc.get("year"),
        "round": doc.get("round"),
        "season_index": doc.get("season_index"),
        "phase": doc.get("phase"),
        "saved_at": doc.get("saved_at"),
    }


def list_saves(saves_dir):
    os.makedirs(saves_dir, exist_ok=True)
    metas = []
    for fname in sorted(os.listdir(saves_dir)):
        if not fname.endswith(".json"):
            continue
        try:
            with open(os.path.join(saves_dir, fname), encoding="utf-8") as f:
                doc = json.load(f)
            metas.append(save_meta(doc))
        except (OSError, ValueError):
            continue
    metas.sort(key=lambda m: m.get("saved_at") or "", reverse=True)
    return metas


def load_save(saves_dir, save_id):
    """Returns the career dict, or None."""
    path = _path(saves_dir, save_id)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if not isinstance(doc, dict) or "teams" not in doc or "drivers" not in doc:
        return None
    return migrate_save(doc)


def delete_save(saves_dir, save_id):
    path = _path(saves_dir, save_id)
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


def import_save(doc, saves_dir):
    """Validate an uploaded save JSON and store it. A colliding save_id gets
    a fresh one so an import never overwrites an existing save."""
    if not isinstance(doc, dict) or "teams" not in doc or "drivers" not in doc:
        return None, "That file is not a valid career save."
    os.makedirs(saves_dir, exist_ok=True)
    doc = copy.deepcopy(doc)
    save_id = doc.get("save_id") or uuid.uuid4().hex[:12]
    if os.path.exists(_path(saves_dir, save_id)):
        save_id = uuid.uuid4().hex[:12]
        doc["save_id"] = save_id
    doc = migrate_save(doc)
    doc["version"] = SAVE_VERSION
    doc["saved_at"] = _now_iso()
    with open(_path(saves_dir, save_id), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2)
    return save_meta(doc), "ok"
