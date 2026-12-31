"""Core career logic — clean rebuild of Main.py's ideas, no globals, no input().

Sources (verified against ~/workspace/f1-manager/Main.py, Race.py, Rules.py):
- 2026 grid, 12 rounds/season, 80 seasons, points top 10.
- Turn flow is SIMULTANEOUS in v0 (task spec): every human acts at once and
  the race runs when all humans have advanced. This replaces Main.py's
  standings-order pass-and-play loop.
- Money flows per round: salaries (salary/12 per driver), race prize money
  (1.95 - 0.025*pos per driver, Race.py), per-race gains EPRG (Main.py
  Finances estimates, applied for real in v0), research/develop spending.
- Season end: champion, prize money (12 for 1st, 11 - 0.65*pos otherwise;
  v1.0.2: the ONLY post-season injection — EPSCI removed), retirements,
  DSUS ageing, salary recalc,
  contracts decrement, expired contracts become free agents, F2 champion
  promoted, reg change, winter break to refill empty seats.
"""
import copy
import json
import random
import uuid
import zlib
from pathlib import Path

from . import race as race_mod
from . import rules as rules_mod
from .data import (
    GRID_2026, CHAMPION_HISTORY_2000_2025, PREV_SEASON_DRIVER_ORDER,
    PREV_SEASON_TEAM_ORDER, TR_2026, ACADEMY_2026, CAREER_STATS,
    STORED_TEAMS_2026, REAL_RACE_PODIUMS,
    circuit_for_round,
)
from .models import make_driver, make_team, new_career_dict
from .rules import SEASON_LENGTH, MAX_SEASONS
from .rules import (
    ACADEMY_FINE_FREE_COUNT, ACADEMY_LOYALTY_BOOST, ACADEMY_MAX_JOIN_AGE,
    DRIVER_REP_CHAMPION_BONUS, DRIVER_REP_CHAMPION_BONUS_NON_TOP,
    DRIVER_REP_F2_CHAMPION_BONUS, DRIVER_REP_SEASON_CAP,
    DRIVER_REP_SEASON_RATE, ILLNESS_CHANCE, ILLNESS_MAX_ROUNDS,
    ILLNESS_MIN_ROUNDS, PERF_MAX, REG_ADAPT_COST_PER_POINT, REG_OPENS_ROUND,
    REG_MAJOR_TARGET, REG_MINOR_TARGET, TR_FINE_FREE_COUNT,
    SWAP_FEE, TR_RESEARCH_BONUS, WINTER_BREAK_ROUNDS, add_perf_gain, add_rel_gain,
    approach_marginal_cost, approach_total_cost, calendar_vote_options,
    extra_driver_fine, finance_estimates, grow_rating, is_retiring,
    reg_change, reg_change_v2, reg_opens_round_for, reg_reliability_loss,
    retirement_chance, update_points_dist,
)

CUSTOM_TEAM_MONEY = 6.0
CUSTOM_TEAM_REL = 0.90  # v0 fix: Main.py passed rel=6 (a bug) for custom teams

# v0.9.1 (9): grid bounds — at least 8 teams, at most 12 (was
# 10-12). A team cannot leave past 8 and cannot join past 12 (a
# player at 12 teams joins by TAKING OVER an existing team instead
# — see choose_team).
GRID_MIN_TEAMS = 8
GRID_MAX_TEAMS = 12

# v0.9.0 (4/11): reputation dip when a team leaves the sport (hidden
# team_rep, 0-100, starts at 50). Base dip -25; HEAVY dip -40 when a
# driver is contracted beyond the year the team leaves (the team is
# breaking a promise, not just winding down). Builder's call,
# correctable — Matthew asked for "huge" and a two-tier dip.
LEAVE_REP_DIP = -25.0
LEAVE_REP_DIP_HEAVY = -40.0
# v0.9.0 (4): the per-winter-break leaving probability cap — a team
# never leaves with more than an 8% chance per break (see
# team_leave_probability).
LEAVE_PROB_MAX = 0.08
# v0.9.0 (8): the bribe a parent pays TO the junior team to force a
# driver transfer into/out of the junior team's lineup. The junior
# team still pays the driver's salary.
JUNIOR_FORCE_BRIBE = 0.5
# v0.9.0 (18): interest on a negative balance — 5% of the debt per
# race, charged in the race-end money loop. Builder's call,
# correctable (Matthew suggested 5% as an example).
DEBT_INTEREST_RATE_PER_RACE = 0.05

# v0.6: team relationships (supplier / customer / junior).
# v0.6.6: the unilateral break fee is $2.0M per remaining contract
# year (was $1.0M), paid when the break STARTS, and the break takes
# effect after a 3-round notice period (winter-break rounds count
# as rounds) — during the notice the relation stays fully active.
RELATION_BREAK_FEE_PER_YEAR = 2.0  # $M per remaining contract year
RELATION_BREAK_NOTICE_ROUNDS = 3  # rounds between starting a break
# and it taking effect (winter-break rounds count as rounds)
RELATION_START_YEARS = 2  # contract years for the 2026 starting relations
MAX_WANTED = 3  # WANTED marks a parent may have on each supplied team
# v0.6.6: the junior income share — after each race a junior team
# pays 15% of its RACE PRIZE money (per-car prize only; not EPRG,
# not the season-end payout) to its parent.
JUNIOR_INCOME_SHARE = 0.15
BOT_POOR_MONEY = 5.0  # below this a bot team counts as "poor" (it wants
# a supplier, and suppliers want to help it)
BOT_RICH_MONEY = 20.0  # above this a bot supplier donates to a poor team
BOT_PERF_WINDOW = 60.0  # "close" in performance for junior / renewal rules

# v0.7.0: hidden team reputation (0-100, starts at 50 for every team).
# It bends how bot teams treat a team — donation requests, winter-break
# offers, relation proposals — never by a hard refusal, only by a quiet
# probability / ranking drop (Matthew's rule: no hard caps). The number
# itself NEVER leaves the server (see public_state / my_team_public).
TEAM_REP_START = 50.0
TEAM_REP_MIN = 0.0
TEAM_REP_MAX = 100.0
TEAM_REP_WIN_BONUS = 0.3       # per race win, at race time
TEAM_REP_DONATION_RATE = 0.2   # rep points per $M given / received
TEAM_REP_DONATION_CAP = 1.0    # max rep gain per single donation
TEAM_REP_PROPOSAL_FLOOR = 25.0    # below this, bots cool on proposals
TEAM_REP_PROPOSAL_MAX_CUT = 0.6   # at rep 0 a bot's acceptance is x0.4
TEAM_REP_QUIET_DROP_STEP = 15.0   # rep points below 50 per +1 offer drop
TEAM_REP_QUIET_DROP_MAX = 3

# ---------------------------------------------------------------------------
# v0.9.5 item 9: variable season length (12-24 rounds). The current
# season's length is fixed at season start; the calendar vote sets
# next season's. Salary is paid per round (annual / rounds), the reg
# freeze scales to the first round of the second half, and the vote
# opens at the start of round floor(N/2).
# ---------------------------------------------------------------------------

def season_length(career):
    """The current season's round count (12 for pre-v0.9.5 saves)."""
    try:
        n = int(career.get("season_length") or SEASON_LENGTH)
    except (TypeError, ValueError):
        n = SEASON_LENGTH
    return max(12, min(24, n))


def rounds_per_season(career):
    """Rounds per season for salary / break-fee arithmetic: during
    the winter break the upcoming season's (voted) length, otherwise
    the current season's."""
    if career.get("phase") == "winter_break":
        nxt = career.get("next_season_length")
        if nxt:
            return max(12, min(24, int(nxt)))
    return season_length(career)


def reg_open_round(career):
    """Round at which the reg state freezes and adaptation opens."""
    return reg_opens_round_for(season_length(career))


def vote_open_round(career):
    """Round at whose start the calendar-length vote opens."""
    return season_length(career) // 2


# v1.0.0 item 12: bot team traits, revamped. Every bot team has
# exactly ONE Primary trait ("invest" Aggressive investments /
# "save" Saves for the future / "balanced" Balanced) and any number
# of Auxiliary traits ("supply" Loves supplying, "full_house" Full
# house — loves hiring T&R + Academy drivers). EACH trait carries
# its own aggression level 1-5 (no general aggression any more):
# level 5 maximises that department, level 1 is only slightly above
# the no-trait baseline. Stored on the team as bot_traits =
# {"primary": name, "primary_level": 1-5,
#  "aux": {"supply": 0-5, "full_house": 0-5}} (0 = auxiliary off).
# Trait parameters (interpolated baseline -> level-5 values):
#   ramp_exp      — exponent of the reg-saving ramp (lower = saves
#                   earlier in the season)
#   research_frac — reg-research target as a fraction of the
#                   optimum spend ($10M minor / $20M major)
#   research_share— share of post-adaptation money put into reg
#                   research each round once regs are open
#   spend_frac    — share of spendable money (above the protected
#                   reg reserve) spent on the current car per round
#   reserve_mult  — multiplier on the estimated reg bill the bot
#                   protects (save bots protect MORE than the bill,
#                   banking a war chest; invest bots protect less)
#   horizon       — share of the NEXT major reg bill also protected
#                   while a minor change is next (multi-season
#                   saving; only save-leaning bots look that far)
PRIMARY_TRAITS = ("invest", "save", "balanced")
AUX_TRAITS = ("supply", "full_house")
BOT_TRAITS = PRIMARY_TRAITS + AUX_TRAITS
TRAIT_PARAMS = {
    "invest":   {"ramp_exp": 2.6, "research_frac": 0.25,
                 "research_share": 0.30, "spend_frac": 0.95,
                 "reserve_mult": 0.20, "horizon": 0.0},
    "save":     {"ramp_exp": 0.35, "research_frac": 1.00,
                 "research_share": 0.95, "spend_frac": 0.12,
                 "reserve_mult": 2.20, "horizon": 0.55},
    "balanced": {"ramp_exp": 0.9, "research_frac": 0.85,
                 "research_share": 0.75, "spend_frac": 0.50,
                 "reserve_mult": 1.10, "horizon": 0.12},
}
TRAIT_BASELINE = {"ramp_exp": 1.0, "research_frac": 0.60,
                  "research_share": 0.60, "spend_frac": 0.38,
                  "reserve_mult": 0.80, "horizon": 0.05}
# Reg-research optimum spends (the reg_change_v2 caps are reached
# at $10M minor / $20M major).
REG_RESEARCH_OPTIMUM = {"minor": 10.0, "major": 20.0}
# Trait level distribution (Matthew approved the shape 2026-12-21:
# most bots level 2-3, a few 4s, rare 5s).
TRAIT_LEVEL_WEIGHTS = (15, 30, 30, 17, 8)  # levels 1..5


def _random_trait_level(rng):
    return rng.choices((1, 2, 3, 4, 5),
                       weights=TRAIT_LEVEL_WEIGHTS, k=1)[0]


def random_bot_traits(rng):
    """A fresh v1.0.0 trait assignment: one Primary trait with its
    level, plus each Auxiliary trait independently present ~35%
    of the time with its own level."""
    return {
        "primary": rng.choices(PRIMARY_TRAITS,
                               weights=(35, 30, 35), k=1)[0],
        "primary_level": _random_trait_level(rng),
        "aux": {
            name: (_random_trait_level(rng) if rng.random() < 0.35 else 0)
            for name in AUX_TRAITS
        },
    }


def seeded_bot_traits_for(team_id):
    """Deterministic trait assignment from a team id (career build
    — stable across reloads, varies per career because team ids
    are random)."""
    seed = zlib.crc32(str(team_id).encode("utf-8"))
    return random_bot_traits(random.Random(seed))


def valid_bot_traits(value):
    """Normalise a bot_traits value, or None when it is missing /
    malformed (an unassigned stored team, an old save)."""
    if not isinstance(value, dict):
        return None
    primary = value.get("primary")
    if primary not in PRIMARY_TRAITS:
        return None
    try:
        level = int(value.get("primary_level") or 3)
    except (TypeError, ValueError):
        level = 3
    aux_in = value.get("aux") or {}
    aux = {}
    for name in AUX_TRAITS:
        try:
            aux[name] = max(0, min(5, int(aux_in.get(name) or 0)))
        except (TypeError, ValueError):
            aux[name] = 0
    return {"primary": primary,
            "primary_level": max(1, min(5, level)), "aux": aux}


def ensure_bot_traits(team, rng=None):
    """The team's traits, assigning a fresh set when unassigned
    (a stored team joining the grid, a migrated save)."""
    traits = valid_bot_traits(team.get("bot_traits"))
    if traits is None:
        traits = random_bot_traits(rng or random)
        team["bot_traits"] = traits
    return traits


def trait_level(team, name):
    """Aggression level of one trait on a team (0 = trait absent).
    Primary traits report their level only when they ARE the
    team's primary; auxiliary traits report their aux level."""
    traits = valid_bot_traits(team.get("bot_traits"))
    if traits is None:
        return 0
    if name in PRIMARY_TRAITS:
        return traits["primary_level"] if traits["primary"] == name else 0
    return traits["aux"].get(name, 0)


def supply_pull(team):
    """0..1 pull from the Loves-supplying auxiliary trait
    (level 1 = 0.2 ... level 5 = 1.0, off = 0)."""
    return trait_level(team, "supply") / 5.0


def full_house_targets(team):
    """(T&R target, Academy target) roster sizes the Full house
    auxiliary trait aims for. Off keeps the old modest baseline;
    level 4-5 aims at ~3 T&R + 3-4 Academy (Matthew's example)."""
    level = trait_level(team, "full_house")
    return {0: (1, 1), 1: (1, 2), 2: (2, 2), 3: (2, 3),
            4: (3, 3), 5: (3, 4)}[level]


def trait_params(team):
    """The team's effective Primary-trait parameters: baseline
    pulled toward the primary trait's level-5 values by its own
    aggression level (level 1 = 15% of the way — slightly above
    baseline; level 5 = the full trait)."""
    traits = valid_bot_traits(team.get("bot_traits"))
    if traits is None:
        return dict(TRAIT_BASELINE)
    pull = 0.15 + 0.85 * (traits["primary_level"] - 1) / 4.0
    full = TRAIT_PARAMS[traits["primary"]]
    return {key: base + (full[key] - base) * pull
            for key, base in TRAIT_BASELINE.items()}


def _load_real_standings():
    """v0.7.0: the real 2000-2025 drivers' + constructors' standings
    (Jolpica/Ergast API data, baked in as static data — no live
    fetching at runtime; v0.9.3 extended the bake down to 2000), so
    the real champion years are clickable too. Returns {} when the
    file is missing — the game still runs, the real years just have
    no detail."""
    try:
        with open(Path(__file__).with_name("real_standings.json"),
                  encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


# {year: {drivers: [{pos, name, team, points, wins}], constructors:
# [{pos, name, points, wins}]}} — pos may be null (unclassified),
# points may be .5 (shortened races).
REAL_STANDINGS = _load_real_standings()


def _real_constructors_gaps():
    """v0.9.6 item 3: each real season's final constructors' gap
    (the champion constructor's name + its P1-P2 points margin)
    from the baked standings, so the Race History rows for real
    (pre-career) seasons carry the same constructors'-gap row
    gradient as game years. Constructors arrive in position order."""
    out = {}
    for year, detail in REAL_STANDINGS.items():
        con = (detail or {}).get("constructors") or []
        if not con:
            continue
        gap = ((con[0].get("points") or 0)
               - (con[1].get("points") or 0)) if len(con) > 1 else 0
        out[str(year)] = {"team": con[0].get("name"),
                          "gap": round(float(gap), 1)}
    return out


# {year: {team, gap}} — static, derived from REAL_STANDINGS.
REAL_CON_GAPS = _real_constructors_gaps()


def team_rep_of(team):
    """A team's hidden reputation (0-100); 50 when the field is
    missing (an old career that has not been migrated)."""
    if not team:
        return TEAM_REP_START
    try:
        return float(team.get("team_rep", TEAM_REP_START))
    except (TypeError, ValueError):
        return TEAM_REP_START


def adjust_team_rep(team, delta):
    """Move a team's hidden reputation, clamped to [0, 100]."""
    if not team:
        return
    team["team_rep"] = min(TEAM_REP_MAX,
                           max(TEAM_REP_MIN, team_rep_of(team) + delta))


def wb_rep_drop(team_rep):
    """v0.7.0: the QUIET DROP for winter-break offer resolution — a
    low-rep team counts as this many constructors' places lower when
    a driver picks between offers. Rep 50+ -> 0, 35 -> 1, 20 -> 2,
    5 -> 3 (capped at +3)."""
    if team_rep >= TEAM_REP_START:
        return 0
    return min(TEAM_REP_QUIET_DROP_MAX,
               int((TEAM_REP_START - team_rep) // TEAM_REP_QUIET_DROP_STEP))


def proposal_rep_factor(proposer_rep):
    """v0.7.0: the multiplier on a bot's acceptance of a
    customer/junior proposal — 1.0 at rep >= 25, sliding to 0.4 at
    rep 0 (a 60% cut)."""
    if proposer_rep >= TEAM_REP_PROPOSAL_FLOOR:
        return 1.0
    return 1.0 - ((TEAM_REP_PROPOSAL_FLOOR - proposer_rep)
                  / TEAM_REP_PROPOSAL_FLOOR * TEAM_REP_PROPOSAL_MAX_CUT)


def driver_initials(name):
    """Top-3 initials for the race history grid, like Matthew's PyCharm
    version: first initial + '.' + first 3 surname letters, uppercased
    (Lewis Hamilton -> L.HAM, Kimi Antonelli -> K.ANT)."""
    parts = str(name or "").strip().split()
    if not parts:
        return "?.???"
    return f"{parts[0][0].upper()}.{parts[-1][:3].upper()}"


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------

def build_new_career(name, host_nickname, chart_on=True, season_length=18,
                     career_type="stock", voting_on=True):
    """A fresh 2026 career: 11 teams, 22 F1 drivers, 33 free agents, 22 F2,
    5 queued rookies, 237 pool rookies (all from GRID_2026).

    v0.3: the season opens in the real 2025 finishing order — the
    driver standings tie-breaker (prev_driver_order) is the 2025
    order, and the teams list is in 2025 constructors order, so at
    0 points both standings show last season's order, like real F1.
    The champion history is pre-filled with the real 2000–2025 table.

    v0.9.5: season_length (12-24) is the first season's round count
    (career setup chooses it; the setup default is 18 since v1.0.2)."""
    career = new_career_dict(name, host_nickname, chart_on)
    try:
        career["season_length"] = max(12, min(24, int(season_length)))
    except (TypeError, ValueError):
        career["season_length"] = 18
    # v1.0.0 item 4: lobby career setup (type / year / voting).
    career["career_type"] = career_type if career_type in (
        "stock", "modified", "custom") else "stock"
    career["career_year"] = 2026
    career["voting_on"] = bool(voting_on)
    teams_by_name = {}
    for tdata in GRID_2026["teams"]:
        team = make_team(tdata)
        career["teams"].append(team)
        teams_by_name[team["name"]] = team
    # suppliers (by name, resolved after all teams exist)
    for team, tdata in zip(career["teams"], GRID_2026["teams"]):
        if tdata.get("supplier"):
            sup = teams_by_name.get(tdata["supplier"])
            team["supplier_id"] = sup["id"] if sup else None
    # v0.9.5 item 3: every grid team gets traits + aggression at
    # career start (randomised per career via the team id; they
    # only steer bot decisions). Item 4: the 2026 starting
    # relations count as ties begun in 2026.
    for team in career["teams"]:
        team["bot_traits"] = seeded_bot_traits_for(team["id"])
        if team.get("sup_stage"):
            team["relation_since_year"] = 2026
    for team, tdata in zip(career["teams"], GRID_2026["teams"]):
        for key, slot in (("d1", "driver1_id"), ("d2", "driver2_id")):
            d = make_driver(tdata[key], status="f1", team_id=team["id"])
            career["drivers"].append(d)
            team[slot] = d["id"]
    for ddata in GRID_2026["free_agents"]:
        career["drivers"].append(make_driver(ddata, status="free"))
    for ddata in GRID_2026["f2"]:
        career["drivers"].append(make_driver(ddata, status="f2"))
    for ddata in GRID_2026["queued"]:
        career["drivers"].append(make_driver(ddata, status="queued"))
    for ddata in GRID_2026["pool"]:
        career["drivers"].append(make_driver(ddata, status="pool"))
    # v0.4.2: the 2026 start re-homes the CSV's Test & Reserve
    # drivers (Attachment #1, status "Test & Reserve") to their
    # teams — 22 drivers, McLaren and Mercedes with 4 each — and
    # puts the CSV's F2 juniors with a team (status "F2" + a
    # current_team) into that team's Driver Academy. CSV age /
    # salary / rating override the GRID_2026 copies where they
    # differ (Westcott $1.4M, Kirakawa 84, Pourchaire 25, and the
    # academy F2 salaries). T&R drivers start on 2-year contracts
    # (the CSV has no contract length for them; 2 is the default
    # signing length). A driver missing from the pool is skipped —
    # the career still builds.
    by_name = {d["name"]: d for d in career["drivers"]}
    for entry in TR_2026:
        d = by_name.get(entry["name"])
        team = teams_by_name.get(entry["team"])
        if not d or not team:
            continue
        d["age"] = int(entry["age"])
        d["salary"] = float(entry["salary"])
        d["mv"] = float(entry["salary"])
        d["perf"] = float(entry["perf"])
        d["status"] = "tr"
        d["team_id"] = team["id"]
        d["contract_left"] = 2
    for entry in ACADEMY_2026:
        d = by_name.get(entry["name"])
        team = teams_by_name.get(entry["team"])
        if not d or not team:
            continue
        d["age"] = int(entry["age"])
        d["salary"] = float(entry["salary"])
        d["mv"] = float(entry["salary"])
        d["perf"] = float(entry["perf"])
        d["academy_team_id"] = team["id"]
    # v0.8.0: seed the happiness/loyalty relations for the 2026
    # grid — every driver with a team (main, T&R) or an academy
    # starts neutral (3.0) with medium loyalty (3.0: these are
    # established relations, not fresh signings — a brand-new
    # signing starts at loyalty 1.0 instead). Free agents and
    # unaffiliated F2 drivers keep empty relation maps and sit at
    # neutral until signed.
    for d in career["drivers"]:
        rel_team = (d.get("team_id")
                    if d.get("status") in ("f1", "tr")
                    else d.get("academy_team_id"))
        if rel_team:
            d["happiness_by_team"][rel_team] = 3.0
            d["loyalty_by_team"][rel_team] = 3.0
            d["happiness"] = 3.0
            d["loyalty"] = 3.0
    # v0.5: career Grand Prix totals — real totals at the end of the
    # 2025 season (data.CAREER_STATS). These persist across seasons
    # and team changes, and drive the development contribution.
    # Drivers not in the table (F2 juniors, pool rookies, fictional
    # drivers) keep the template default of (0, 0).
    for d in career["drivers"]:
        starts, wins = CAREER_STATS.get(d["name"], (0, 0))
        d["gp_starts"] = starts
        d["gp_wins"] = wins
    # v0.3: season 1 opens in the real 2025 order. The three 2026-grid
    # drivers who did not race in F1 in 2025 (Pérez, Bottas, Lindblad)
    # go after the 2025-ordered drivers, ordered by perf — the
    # driver_standings() tie-break (best finish, then -perf) does
    # exactly that for drivers with no previous order.
    by_name = {d["name"]: d for d in career["drivers"]}
    ordered = [by_name[n] for n in PREV_SEASON_DRIVER_ORDER if n in by_name]
    career["prev_driver_order"] = [d["id"] for d in ordered]
    # v0.3: teams list in 2025 constructors order (Audi in Sauber's
    # slot, Cadillac last as a new team) — constructor_standings() is
    # a stable sort, so at 0 points the list order is the order shown.
    rank = {n: i for i, n in enumerate(PREV_SEASON_TEAM_ORDER)}
    career["teams"].sort(key=lambda t: rank.get(t["name"], len(rank)))
    # v0.4: the constructors' carry-over order, so the new
    # constructor_standings() sort (points, wins, best finish,
    # earliest, then last season's order) opens season 1 in the real
    # 2025 constructors' order — the list sort above alone is not
    # enough any more, because the sort key falls through to the team
    # name when every team is tied on 0 points.
    by_team_name = {t["name"]: t for t in career["teams"]}
    career["prev_team_order"] = [by_team_name[n]["id"]
                                 for n in PREV_SEASON_TEAM_ORDER
                                 if n in by_team_name]
    # v0.9.0 (4): the stored-teams pool — the 19 teams outside the
    # grid (4 former F1 teams + 15 car companies, data.
    # STORED_TEAMS_2026). Perf / money here are placeholders: a
    # stored team joins with the standard setup (perf from the
    # current grid, $6M — see team_joins_grid), so the values below
    # are never raced on. c_wins / colour / team_rep are the real
    # carried figures.
    for entry in STORED_TEAMS_2026:
        stored = make_team({
            "name": entry["name"], "colour": entry["colour"],
            "money": CUSTOM_TEAM_MONEY, "c_wins": entry["c_wins"],
            "perf": 150.0, "rel": CUSTOM_TEAM_REL,
            "supplier": None, "sup_stage": 0,
        })
        stored["team_rep"] = 50.0
        career["stored_teams"].append(stored)
    # v0.3: champion history starts with the real 2000–2025 table
    # (v0.9.3 extended it down to 2000); in-game seasons append as
    # they complete (see end_of_season).
    career["champion_history"] = [dict(r) for r in CHAMPION_HISTORY_2000_2025]
    career["next_reg_year"] = 2027
    career["next_reg_kind"] = "Minor"
    set_circuit_for_round(career)
    return career


def set_circuit_for_round(career):
    """Point the career at the current round's Grand Prix (v0.1)."""
    gp = circuit_for_round(career["round"])
    career["circuit"] = gp["name"]
    career["circuit_laps"] = gp["laps"]


def result_row(d, team, pos, gap, points=None, gl=None):
    """One classification row (v0.1): gaps only, NEVER absolute times.
    Server keeps qual_time/race_time on the driver dicts for ordering, but
    those times are never put in a results payload."""
    row = {
        "pos": pos,
        "driver": d["name"],
        "driver_id": d["id"],
        "team": team["name"],
        "team_id": team["id"],
        "cha": d["cha"],
        "gap": gap,
    }
    if points is not None:
        row["points"] = points
    if gl is not None:
        row["gl"] = gl
    return row


def get_team(career, team_id):
    return next((t for t in career["teams"] if t["id"] == team_id), None)


def get_driver(career, driver_id):
    return next((d for d in career["drivers"] if d["id"] == driver_id), None)


def team_drivers(career, team):
    out = []
    for did in (team["driver1_id"], team["driver2_id"]):
        if did:
            out.append(get_driver(career, did))
    return [d for d in out if d]


def team_tr_drivers(career, team):
    """v0.4: a team's Test & Reserve drivers — status 'tr', affiliated
    with this team. They do not race and never appear in the F1
    standings, but they are paid their full salary and add +25% each
    to research gained. v0.4.2: there is NO hard cap any more — a
    team with more than 2 T&R drivers pays an exponential fine per
    race instead (see tr_fine_per_race). v0.7.1: this includes an
    ill main driver sitting in T&R while they recover — use
    active_tr_drivers() where an ill driver should not count
    (research bonus, T&R fine)."""
    return [d for d in career["drivers"]
            if d.get("status") == "tr" and d.get("team_id") == team["id"]]


def active_tr_drivers(career, team):
    """v0.7.1: the team's T&R drivers who are FIT — an ill main
    driver sitting in T&R while they recover neither boosts research
    nor counts toward the exponential T&R fine (they are not
    available to test or train)."""
    return [d for d in team_tr_drivers(career, team)
            if not d.get("ill_until_round")]


def team_academy_drivers(career, team):
    """v0.4.2: a team's Driver Academy juniors — drivers whose
    academy_team_id is this team. They keep their status ("f2" or
    "free") and still race in F2 / sit in the free-agent pool; the
    academy is an affiliation on top. The team pays 1/3 of each
    academy driver's salary per season."""
    return [d for d in career["drivers"]
            if d.get("academy_team_id") == team["id"]]


def tr_fine_per_race(career, team):
    """v0.4.2: the exponential T&R fine, per race — $0.5M for the
    3rd T&R driver, $1.5M for 3rd+4th, $3.5M for 3rd+4th+5th
    (the first 2 are free). Charged after each race, on top of the
    T&R drivers' full salaries."""
    return extra_driver_fine(len(active_tr_drivers(career, team)),
                             TR_FINE_FREE_COUNT)


def academy_fine_per_race(career, team):
    """v0.4.2: the same exponential fine for the academy — the
    first 3 academy drivers are free; the 4th costs $0.5M/race,
    the 5th $1.5M/race in total, and so on."""
    return extra_driver_fine(len(team_academy_drivers(career, team)),
                             ACADEMY_FINE_FREE_COUNT)


def academy_cost_per_race(career, team):
    """v0.4.2: what the academy costs per race — 1/3 of each
    academy driver's salary per season, paid after each race
    (v0.9.5: salary / 3 / rounds in the season)."""
    total = sum(d["salary"] for d in team_academy_drivers(career, team))
    return round(total / 3.0 / rounds_per_season(career), 4)


def extra_charges_per_race(career, team):
    """v0.4.2: everything a team pays after each race on top of
    main + T&R salaries — the T&R fine, the academy stipends, and
    the academy fine. {tr_fine, academy_cost, academy_fine, total}."""
    tr_fine = tr_fine_per_race(career, team)
    academy_cost = academy_cost_per_race(career, team)
    academy_fine = academy_fine_per_race(career, team)
    return {"tr_fine": tr_fine, "academy_cost": academy_cost,
            "academy_fine": academy_fine,
            "total": round(tr_fine + academy_cost + academy_fine, 4)}


def research_multiplier(career, team):
    """v0.4: each T&R driver adds +25% to research gained from an
    investment (v1.0.3: reverted from v1.0.2's +30%) —
    1 T&R -> x1.25, 2 T&R -> x1.50. Applies to the
    Performance / Reliability research pools (car-parts research);
    regulation research is a separate pool and is not boosted."""
    return 1.0 + TR_RESEARCH_BONUS * len(active_tr_drivers(career, team))


def driver_dev_contrib(driver):
    """v0.5: how much ONE driver contributes to developing the car.
    The more F1 Grands Prix they have started, the more they have
    won, and the higher their rating, the bigger the contribution:
        0.02 + 0.02*(starts/(starts+100)) + 0.02*(wins/(wins+10))
             + 0.02*clamp((perf-70)/30, 0, 1)
    Range [0.024, 0.096] (v1.0.2: the whole contribution is
    x1.2 — driver contribution to development +20%).
    Hamilton (~0.078) > Leclerc (~0.062);
    Norris (~0.052) > Piastri (~0.046); Gasly (~0.044) > Aron
    (~0.029). This is THE single helper for the contribution — the
    develop path (do_develop, bot R&D) and the display path
    (server.my_team_public) both call it, so they can never drift
    apart. Academy drivers never contribute (they are F2 juniors),
    so callers only pass main + T&R drivers."""
    starts = driver.get("gp_starts", 0) or 0
    wins = driver.get("gp_wins", 0) or 0
    perf = driver.get("perf") or 0
    perf_term = max(0.0, min(1.0, (perf - 70.0) / 30.0))
    return 1.2 * (0.02
            + 0.02 * (starts / (starts + 100.0))
            + 0.02 * (wins / (wins + 10.0))
            + 0.02 * perf_term)


def team_dev_factor(career, team):
    """v0.5: the team's development factor — 1 + the summed
    contributions of the main 2 + T&R drivers (academy juniors do
    not contribute). Applied to the Develop PERF gain only
    (reliability is unchanged). The T&R research-pool bonus
    (research_multiplier) is a separate mechanic and is untouched."""
    drivers = team_drivers(career, team) + team_tr_drivers(career, team)
    return 1.0 + sum(driver_dev_contrib(d) for d in drivers)


def free_agents(career):
    return [d for d in career["drivers"] if d["status"] == "free"]


def f2_drivers(career):
    """v0.7.3: drivers racing in F2 — status "f2", plus a driver
    holding an F1 T&R contract while still racing F2 (f2_tr)."""
    return [d for d in career["drivers"]
            if d["status"] == "f2" or d.get("f2_tr")]


def constructor_pos(career, team_id):
    """1-based constructor position (teams list is kept in standings order)."""
    for i, t in enumerate(career["teams"], start=1):
        if t["id"] == team_id:
            return i
    return len(career["teams"])


def salary_per_round(career, team):
    """Salary cost after each race: annual salary / rounds for every
    driver on the team — the two main drivers AND any T&R drivers.
    v0.4: T&R drivers are paid their FULL salary even though they
    do not race. v0.9.5: divided by the season's round count."""
    total = sum(d["salary"] for d in team_drivers(career, team))
    total += sum(d["salary"] for d in team_tr_drivers(career, team))
    return total / season_length(career)


# ---------------------------------------------------------------------------
# Team selection / custom teams
# ---------------------------------------------------------------------------

def choose_team(career, team_id, player_id, allow_takeover=False):
    """A human takes over an AI team (new career pick, or mid-career takeover).

    v0.4.1: taking over also clears any auto-generated winter-break
    offers for the team — those were made by the bot manager while
    the team was AI (e.g. when a career was loaded and every team
    was still flagged AI), and the human must choose their own
    offers. The team is also taken out of wb_ready, so a bot's
    readiness never counts as the human's.
    v0.6.2: allow_takeover lets the server reassign a team whose
    human owner disconnected and is past the takeover grace period
    (the server validates the grace period first — game code never
    sees the room's player state). Without it, an owned team is
    never reassigned."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if team["owner_player_id"] is not None and not allow_takeover:
        return False, "That team is already taken."
    team["is_ai"] = False
    team["owner_player_id"] = player_id
    if career.get("phase") == "winter_break":
        (career.get("wb_offers") or {}).pop(team["id"], None)
        (career.get("wb_acceptances") or {}).pop(team["id"], None)
        (career.get("wb_picks") or {}).pop(team["id"], None)
        # v0.9.5 item 6: refund the bot's approach cost — the human
        # starts with a clean slate (and their money back).
        # v0.9.6: the bot's meeting-setup spends this round are
        # refunded the same way, keeping money and ledger in sync.
        paid = float((career.get("wb_approach_paid") or {}).pop(team["id"], 0.0))
        paid += float((career.get("wb_meeting_paid") or {}).pop(team["id"], 0.0))
        if paid:
            team["money"] = round(team["money"] + paid, 2)
        if team["id"] in (career.get("wb_ready") or []):
            career["wb_ready"].remove(team["id"])
    return True, f"You took over {team['name']} ✓"


def leave_team(career, player_id):
    """v0.6.6: leave the team you picked on the setup screen (before
    the career starts) so you can pick a different one — nobody has
    to remake the room. The team goes back to being AI (a custom team
    a player created and then leaves stays on the grid as an AI team
    rather than being deleted mid-setup, so its two drafted drivers
    are never stranded). The server gates this to pre-start lobbies;
    after the career starts the mid-career picker covers takeovers."""
    team = next((t for t in career["teams"]
                 if t.get("owner_player_id") == player_id), None)
    if team is None:
        return False, "You don't have a team to leave."
    team["is_ai"] = True
    team["owner_player_id"] = None
    if career.get("phase") == "winter_break":
        if team["id"] in (career.get("wb_ready") or []):
            career["wb_ready"].remove(team["id"])
    return True, f"You left {team['name']} — pick another team."


# ---------------------------------------------------------------------------
# v1.0.0 item 4: lobby career setup — grid editing (Modified) and
# the clean-slate Custom grid builder. All of this is pre-career
# only; the server gates it to the host before the career starts.
# ---------------------------------------------------------------------------

def _driver_contract_signature(d):
    return (d["name"], round(float(d.get("salary") or 0.0), 2),
            int(d.get("contract_left") or 0))


def stock_grid_signature():
    """The untouched 2026 Stock grid as a comparable signature:
    team name -> (main drivers, T&R, Academy, supplier, stage),
    each driver as (name, salary, contract years). A grid edit
    flips Stock -> Modified only when the saved grid's signature
    differs from this."""
    sig = {}
    for tdata in GRID_2026["teams"]:
        sig[tdata["name"]] = [
            tuple(sorted(_driver_contract_signature(
                {"name": tdata[key]["name"],
                 "salary": tdata[key]["salary"],
                 "contract_left": tdata[key].get("contract", 2)})
                for key in ("d1", "d2"))),
            (), (),
            tdata.get("supplier"), int(tdata.get("sup_stage") or 0),
        ]
    for entry in TR_2026:
        if entry["team"] in sig:
            sig[entry["team"]][1] = tuple(sorted(
                sig[entry["team"]][1] + (_driver_contract_signature(
                    {"name": entry["name"], "salary": entry["salary"],
                     "contract_left": 2}),)))
    for entry in ACADEMY_2026:
        if entry["team"] in sig:
            sig[entry["team"]][2] = tuple(sorted(
                sig[entry["team"]][2] + ((entry["name"],
                                          round(float(entry["salary"]), 2),
                                          0),)))
    return {name: tuple(parts) for name, parts in sig.items()}


def career_grid_signature(career):
    """The career's current grid in stock_grid_signature() shape."""
    sig = {}
    for team in career["teams"]:
        mains = []
        for slot in ("driver1_id", "driver2_id"):
            d = get_driver(career, team.get(slot)) if team.get(slot) else None
            if d:
                mains.append(_driver_contract_signature(d))
        tr = [_driver_contract_signature(d)
              for d in team_tr_drivers(career, team)]
        academy = [(d["name"], round(float(d.get("salary") or 0.0), 2), 0)
                   for d in team_academy_drivers(career, team)]
        sig[team["name"]] = (tuple(sorted(mains)), tuple(sorted(tr)),
                             tuple(sorted(academy)),
                             team.get("supplier_name"),
                             int(team.get("sup_stage") or 0))
    return sig


def _validate_lineup_plan(career, plan, require_contracts_for):
    """Validate a full-grid lineup plan {team_id: {seat1, seat2,
    tr, academy, contracts}}: exactly 2 main drivers per team, no
    driver in two places, every driver real and available
    pre-career, added main/T&R drivers carry a contract length.
    require_contracts_for is a set of (team_id, driver_id) pairs
    that must have a contracts entry. Returns (ok, message)."""
    seen = {}
    # v1.0.1: transferring a driver in the grid editor leaves their
    # old seat vacant — list every vacancy so the host knows exactly
    # what to fill before Save can succeed.
    vacancies = []
    for team_id, lineup in plan.items():
        team = get_team(career, team_id)
        for seat_no, did in ((1, lineup.get("seat1")),
                             (2, lineup.get("seat2"))):
            if not did:
                vacancies.append(
                    f"{team['name'] if team else 'A team'} Seat {seat_no}")
    if vacancies:
        return False, ("Fill the vacant main seat(s) before saving: "
                       + ", ".join(vacancies) + ".")
    for team_id, lineup in plan.items():
        mains = [lineup.get("seat1"), lineup.get("seat2")]
        if mains[0] == mains[1]:
            return False, "A team's two main drivers must be different."
        contracts = lineup.get("contracts") or {}
        for role, ids in (("seat", mains), ("tr", lineup.get("tr") or []),
                          ("academy", lineup.get("academy") or [])):
            for did in ids:
                d = get_driver(career, did)
                if not d:
                    return False, "One of the picked drivers does not exist."
                if d.get("status") in ("retired", "queued", "pool"):
                    return False, f"{d['name']} is not available for the grid."
                if did in seen:
                    return False, (f"{d['name']} is picked twice — a "
                                   "driver can only hold one slot.")
                seen[did] = (team_id, role)
                if role == "academy" and d["age"] > ACADEMY_MAX_JOIN_AGE \
                        and d.get("academy_team_id") != team_id:
                    return False, (f"{d['name']} is too old for the "
                                   f"Academy (joining age limit "
                                   f"{ACADEMY_MAX_JOIN_AGE}).")
                if role in ("seat", "tr") \
                        and (team_id, did) in require_contracts_for:
                    entry = contracts.get(did) or {}
                    years = entry.get("contract_left")
                    if years is None:
                        return False, (f"Set a contract length for "
                                       f"{d['name']} before saving.")
                    try:
                        years = int(years)
                    except (TypeError, ValueError):
                        return False, (f"Contract length for {d['name']} "
                                       "must be 1-4 years.")
                    if not 1 <= years <= 4:
                        return False, (f"Contract length for {d['name']} "
                                       "must be 1-4 years.")
    return True, ""


def _apply_lineup_plan(career, plan):
    """Apply a validated full-grid lineup plan: every driver
    currently holding a slot on a planned team is first released
    to the pool, then the plan's drivers are attached with their
    contract lengths / salaries. Pre-career only (no points yet),
    so release is a clean detach."""
    planned_ids = set(plan)
    # Preserve existing contracts/salaries for drivers who stay —
    # the editor only sends entries it changed, and a no-change
    # save must not reset contracts (Stock must stay Stock).
    preserved = {d["id"]: (d.get("contract_left"), d.get("salary"))
                 for d in career["drivers"]}
    for d in career["drivers"]:
        if d.get("team_id") in planned_ids \
                or d.get("academy_team_id") in planned_ids:
            d["status"] = "f2" if d.get("f2_tr") else "free"
            d["f2_tr"] = False
            d["team_id"] = None
            d["academy_team_id"] = None
            d["contract_left"] = 0
    for team_id, lineup in plan.items():
        team = get_team(career, team_id)
        team["driver1_id"] = None
        team["driver2_id"] = None
        contracts = lineup.get("contracts") or {}
        slots = [(lineup.get("seat1"), ("seat", 1)),
                 (lineup.get("seat2"), ("seat", 2))]
        slots += [(did, ("tr", None)) for did in lineup.get("tr") or []]
        slots += [(did, ("academy", None))
                  for did in lineup.get("academy") or []]
        for did, slot in slots:
            d = get_driver(career, did)
            entry = contracts.get(did) or {}
            if entry.get("salary") is not None:
                try:
                    d["salary"] = max(0.0, float(entry["salary"]))
                    d["mv"] = d["salary"]
                except (TypeError, ValueError):
                    pass
            _attach_driver(career, d, team, slot)
            if slot[0] in ("seat", "tr"):
                years = entry.get("contract_left")
                if years is not None:
                    d["contract_left"] = max(1, min(4, int(years)))
                elif preserved.get(did, (None, None))[0]:
                    d["contract_left"] = preserved[did][0]
                elif not d.get("contract_left"):
                    d["contract_left"] = 2
            if slot[0] == "academy":
                d["contract_left"] = 0
            rel_team = team["id"]
            d.setdefault("happiness_by_team", {})[rel_team] = 3.0
            d.setdefault("loyalty_by_team", {})[rel_team] = 3.0


def apply_grid_edit(career, edits):
    """v1.0.0 item 4: save a host grid edit (Modified editing, also
    available from Stock). edits is the FULL grid: one entry per
    team {team_id, seat1, seat2, tr, academy, contracts}. Added
    main/T&R drivers must carry a contract length. The career
    type flips Stock <-> Modified by whether the saved grid
    actually differs from the Stock signature."""
    if not isinstance(edits, list) or not edits:
        return False, "No grid edit to save."
    plan = {}
    require = set()
    for entry in edits:
        if not isinstance(entry, dict):
            return False, "Malformed grid edit."
        team = get_team(career, entry.get("team_id"))
        if not team:
            return False, "One of the edited teams is not on the grid."
        if team["id"] in plan:
            return False, f"{team['name']} is edited twice."
        before = {d["id"] for d in team_drivers(career, team)}
        before |= {d["id"] for d in team_tr_drivers(career, team)}
        before |= {d["id"] for d in team_academy_drivers(career, team)}
        plan[team["id"]] = {
            "seat1": entry.get("seat1"), "seat2": entry.get("seat2"),
            "tr": list(entry.get("tr") or []),
            "academy": list(entry.get("academy") or []),
            "contracts": entry.get("contracts") or {},
        }
        for did in [entry.get("seat1"), entry.get("seat2")] \
                + list(entry.get("tr") or []):
            if did and did not in before:
                require.add((team["id"], did))
    if set(plan) != {t["id"] for t in career["teams"]}:
        return False, "A grid edit must cover every team on the grid."
    ok, why = _validate_lineup_plan(career, plan, require)
    if not ok:
        return False, why
    _apply_lineup_plan(career, plan)
    if career.get("career_type") in ("stock", "modified"):
        career["career_type"] = "stock" \
            if career_grid_signature(career) == stock_grid_signature() \
            else "modified"
    return True, (f"Grid saved ✓ — career type: "
                  f"{career.get('career_type', 'stock').title()}")


def custom_team_presets():
    """v1.0.1: the real teams the Custom builder can add, each with
    its colour AND current-year stats — the 2026 grid teams carry
    their real perf / reliability / money; stored teams carry the
    standard joining setup (perf 150 placeholder, rel 0.90, $6M),
    exactly as a stored team joining the grid would. The host can
    still edit every value after adding."""
    presets = [{
        "name": t["name"], "colour": t["colour"],
        "perf": float(t["perf"]), "rel": float(t["rel"]),
        "money": float(t["money"]),
    } for t in GRID_2026["teams"]]
    presets += [{
        "name": t["name"], "colour": t["colour"],
        "perf": 150.0, "rel": CUSTOM_TEAM_REL,
        "money": CUSTOM_TEAM_MONEY,
    } for t in STORED_TEAMS_2026]
    return presets


def build_custom_career(name, host_nickname, chart_on=True,
                        season_length=18, voting_on=True):
    """v1.0.0 item 4: a clean-slate Custom career — the full 2026
    driver pool with nobody assigned, and every real team (the 11
    grid teams + the stored pool) available to build the grid
    from. The host adds teams with apply_custom_grid."""
    career = build_new_career(name, host_nickname, chart_on,
                              season_length=season_length,
                              career_type="custom", voting_on=voting_on)
    for team in career["teams"]:
        team["perf"] = 150.0
        team["money"] = CUSTOM_TEAM_MONEY
        team["driver1_id"] = None
        team["driver2_id"] = None
        team["supplier_id"] = None
        team["supplier_name"] = None
        team["sup_stage"] = 0
        team["relation_years"] = 0
        career["stored_teams"].append(team)
    career["teams"] = []
    career["prev_team_order"] = []
    for d in career["drivers"]:
        if d.get("status") in ("f1", "tr"):
            d["status"] = "free"
            d["contract_left"] = 0
        d["team_id"] = None
        d["academy_team_id"] = None
        d["f2_tr"] = False
    return career


def apply_custom_grid(career, teams_payload):
    """v1.0.0 item 4: save the host-built Custom grid. Each entry:
    {name, colour, perf, rel, money, seat1, seat2, tr, academy,
    contracts, supplier_name, sup_stage}. Real team names reuse
    their stored identity (titles, reputation, traits); new names
    become custom teams. Relations reuse the existing rules: no
    supply chains (a supplier is independent), one junior team
    per parent. Starting money defaults to $6M (the standard
    joining figure) unless the host sets it."""
    if not isinstance(teams_payload, list):
        return False, "No custom grid to save."
    if not GRID_MIN_TEAMS <= len(teams_payload) <= GRID_MAX_TEAMS:
        return False, (f"A custom grid needs {GRID_MIN_TEAMS}-"
                       f"{GRID_MAX_TEAMS} teams "
                       f"(you have {len(teams_payload)}).")
    names = []
    for entry in teams_payload:
        if not isinstance(entry, dict):
            return False, "Malformed custom grid."
        name = str(entry.get("name") or "").strip()
        if not name:
            return False, "Every team needs a name."
        if name.lower() in [n.lower() for n in names]:
            return False, f"Two teams called {name}."
        names.append(name)
    # Relations legality.
    junior_count = {}
    by_name = {str(e.get("name")).strip(): e for e in teams_payload}
    for entry in teams_payload:
        supplier_name = entry.get("supplier_name") or None
        stage = int(entry.get("sup_stage") or 0)
        if stage not in (0, 1, 2):
            return False, "Relation must be independent, customer, or junior."
        if stage == 0:
            continue
        if not supplier_name or supplier_name not in by_name:
            return False, (f"{entry['name']}'s supplier must be a team "
                           "on the custom grid.")
        if supplier_name == entry["name"]:
            return False, f"{entry['name']} cannot supply itself."
        if int(by_name[supplier_name].get("sup_stage") or 0) != 0:
            return False, ("No supply chains — a supplier team must "
                           "itself be independent.")
        if stage == 2:
            junior_count[supplier_name] = \
                junior_count.get(supplier_name, 0) + 1
            if junior_count[supplier_name] > 1:
                return False, (f"{supplier_name} can only have one "
                               "junior team.")
    # Resolve / create team identities. v1.0.1: a real team added
    # without explicit colour/stats inherits its preset colour and
    # current-year stats; values are only WRITTEN to the team once
    # the whole grid validates, so a rejected save leaves the
    # career (and the host's draft) exactly as it was.
    pool = {t["name"].lower(): t
            for t in career["teams"] + (career.get("stored_teams") or [])}
    presets = {p["name"].lower(): p for p in custom_team_presets()}
    teams = []
    resolved = []
    plan = {}
    require = set()
    for entry in teams_payload:
        name = str(entry["name"]).strip()
        team = pool.get(name.lower())
        preset = presets.get(name.lower()) or {}
        if team is None:
            team = make_team({
                "name": name,
                "colour": entry.get("colour") or preset.get("colour")
                or "#888888",
                "money": CUSTOM_TEAM_MONEY, "c_wins": 0,
                "perf": 150.0, "rel": CUSTOM_TEAM_REL,
                "supplier": None, "sup_stage": 0})
            team["is_custom"] = True
            team["bot_traits"] = seeded_bot_traits_for(team["id"])
        colour = str(entry.get("colour") or preset.get("colour")
                     or team["colour"])
        if not (len(colour) == 7 and colour.startswith("#")):
            return False, f"{name}'s colour must be a hex colour."
        try:
            perf = max(0.0, min(PERF_MAX, float(
                entry.get("perf") if entry.get("perf") is not None
                else preset.get("perf"))))
        except (TypeError, ValueError):
            return False, f"Set {name}'s car performance (0-{int(PERF_MAX)})."
        try:
            rel = max(0.5, min(1.0, float(
                entry.get("rel") if entry.get("rel") is not None
                else preset.get("rel"))))
        except (TypeError, ValueError):
            return False, f"Set {name}'s reliability (0.50-1.00)."
        try:
            money = float(entry.get("money")
                          if entry.get("money") is not None
                          else preset.get("money", CUSTOM_TEAM_MONEY))
        except (TypeError, ValueError):
            return False, f"{name}'s starting money must be a number."
        resolved.append((colour, perf, rel, money))
        teams.append(team)
        plan[team["id"]] = {
            "seat1": entry.get("seat1"), "seat2": entry.get("seat2"),
            "tr": list(entry.get("tr") or []),
            "academy": list(entry.get("academy") or []),
            "contracts": entry.get("contracts") or {},
        }
        for did in [entry.get("seat1"), entry.get("seat2")] \
                + list(entry.get("tr") or []):
            if did:
                require.add((team["id"], did))
    # Validate lineups against a scratch grid view: get_team reads
    # career["teams"], so swap the grid in before validating and
    # restore it if validation fails.
    old_teams = career["teams"]
    career["teams"] = teams
    ok, why = _validate_lineup_plan(career, plan, require)
    if not ok:
        career["teams"] = old_teams
        return False, why
    # Relations + apply (values resolved above land only now).
    name_to_team = {t["name"]: t for t in teams}
    for (colour, perf, rel, money), team in zip(resolved, teams):
        team["colour"] = colour
        team["perf"] = perf
        team["rel"] = rel
        team["money"] = money
        team["is_ai"] = True
        team["owner_player_id"] = None
        team["points"] = 0
        team["points_kept"] = 0
    for entry, team in zip(teams_payload, teams):
        stage = int(entry.get("sup_stage") or 0)
        supplier = name_to_team.get(entry.get("supplier_name") or "")
        team["sup_stage"] = stage
        team["supplier_id"] = supplier["id"] if supplier and stage else None
        team["supplier_name"] = supplier["name"] if supplier and stage else None
        team["relation_years"] = RELATION_START_YEARS if stage else 0
    _apply_lineup_plan(career, plan)
    used = {t["id"] for t in teams}
    career["stored_teams"] = [
        t for t in old_teams + (career.get("stored_teams") or [])
        if t["id"] not in used]
    career["prev_team_order"] = [t["id"] for t in teams]
    career["career_type"] = "custom"
    return True, f"Custom grid saved ✓ — {len(teams)} teams"


def create_custom_team(career, player_id, name, colour, d1_id, d2_id):
    """From Main.py create_custom_team(): pick 2 drivers from the free/F2
    pool (1-year contracts), perf = (max + 5*min) / 6, money $6M. The team is
    APPENDED to the grid, as in the original."""
    name = (name or "").strip()
    if not name:
        return False, "Give your team a name.", None
    if any(t["name"].lower() == name.lower() for t in career["teams"]):
        return False, "A team with that name already exists.", None
    # v0.9.0 (15): the grid holds at most 12 teams.
    if len(career["teams"]) >= GRID_MAX_TEAMS:
        return False, (f"The grid is full ({GRID_MAX_TEAMS} teams) — "
                       "join by taking over an existing team instead."), None
    if d1_id == d2_id:
        return False, "Pick two different drivers.", None
    picked = []
    for did in (d1_id, d2_id):
        d = get_driver(career, did)
        if not d or d["status"] not in ("free", "f2"):
            return False, "Pick drivers from the free-agent / F2 pool.", None
        picked.append(d)
    start_perf = standard_setup_perf(career)
    team = make_team({
        "name": name, "colour": colour or "#888888", "money": CUSTOM_TEAM_MONEY,
        "c_wins": 0, "perf": start_perf, "rel": CUSTOM_TEAM_REL,
        "supplier": None, "sup_stage": 0,
    })
    # v0.9.0 (4/11): a fully custom team (player-chosen name + colour)
    # — only a custom team can leave the sport WITH its manager.
    team["is_custom"] = True
    team["is_ai"] = False
    team["owner_player_id"] = player_id
    # v0.9.5 item 3: every team record carries traits (inert while
    # human-run; they steer the team if it ever becomes a bot).
    team["bot_traits"] = seeded_bot_traits_for(team["id"])
    career["teams"].append(team)
    for d, slot in zip(picked, ("driver1_id", "driver2_id")):
        d["status"] = "f1"
        d["team_id"] = team["id"]
        d["contract_left"] = 1
        # v0.4.2: a picked academy junior leaves the academy when
        # they sign a main contract (same as any other signing).
        d["academy_team_id"] = None
        team[slot] = d["id"]
    # v0.9.0 (6): the Media section covers a team joining the grid.
    log_transfer(career, f"{name} joins the grid")
    add_media_entry(career,
                    f"{name} are joining the grid for the "
                    f"{career.get('year')} season.",
                    "transfer")
    return True, f"Custom team {name} created ✓", team


# ---------------------------------------------------------------------------
# v0.9.0 (4/5/11/12/13/14/15): teams joining / leaving the sport.
# ---------------------------------------------------------------------------

def stored_team_by_name(career, name):
    """A stored team by name (case-insensitive), or None."""
    if not name:
        return None
    name = str(name).strip().lower()
    for t in (career.get("stored_teams") or []):
        if t["name"].lower() == name:
            return t
    return None


def grid_can_join(career):
    """True when the grid has room for one more team (at most 12)."""
    return len(career["teams"]) < GRID_MAX_TEAMS


def grid_can_leave(career):
    """True when the grid can lose a team (at least 8)."""
    return len(career["teams"]) > GRID_MIN_TEAMS


def bot_join_perf(career, rng=None):
    """v0.9.1 (1): a BOT team's joining perf — a random draw between
    the WORST perf on the grid and the grid MEAN, so a new bot team
    can never start above the average car. This supersedes the
    v0.9.0 range (4th-best to 3rd-best, both above the mean — a
    joining bot could start as best of the rest). With fewer than
    2 teams on the grid (never in practice — the grid is 8-12),
    falls back to the standard setup perf."""
    rng = rng or random
    perfs = sorted([t["perf"] for t in career["teams"]])
    if len(perfs) < 2:
        return standard_setup_perf(career)
    lo = perfs[0]
    hi = sum(perfs) / len(perfs)
    if hi <= lo:
        return round(lo, 2)
    return round(min(PERF_MAX, max(0.0, rng.uniform(lo, hi))), 2)


def team_joins_grid(career, stored, is_ai, owner_player_id, rng=None):
    """A stored team JOINS the grid — from the stored pool (a former
    team or a car company) or a team returning after leaving. The
    team record is the stored dict itself: its name, colour, c_wins
    and team_rep are KEPT (a returning team keeps its stats). Perf /
    money are reset to the DEFAULT setup: a player starts at the
    standard setup (perf (best + 5 x worst) / 6, $6M, rel 0.90); a
    bot gets a random perf (worst to grid mean — see bot_join_perf)
    and $6M + U(-$1M, +$8M). Relations, reg state, research pools,
    tuning and driver slots are all cleared (a team joins fresh).
    Returns (ok, message, team)."""
    if not any(s is stored for s in (career.get("stored_teams") or [])):
        return False, "That team is not in the stored pool.", None
    if not grid_can_join(career):
        return False, (f"The grid is full ({GRID_MAX_TEAMS} teams) — a "
                       "team can only join by taking over an existing "
                       "team."), None
    rng = rng or random
    if is_ai:
        stored["perf"] = bot_join_perf(career, rng=rng)
        stored["money"] = round(
            CUSTOM_TEAM_MONEY + rng.uniform(-1.0, 8.0), 2)
    else:
        stored["perf"] = standard_setup_perf(career)
        stored["money"] = CUSTOM_TEAM_MONEY
    stored["rel"] = CUSTOM_TEAM_REL
    stored["supplier_id"] = None
    stored["supplier_name"] = None
    stored["sup_stage"] = 0
    stored["relation_years"] = 0
    stored["wanted"] = []
    stored["break_notice"] = None
    stored["junior_share_last_race"] = 0.0
    stored["junior_share_season"] = 0.0
    stored["junior_share_received_last_race"] = 0.0
    stored["junior_share_received_season"] = 0.0
    stored["tuning"] = 0
    stored["perf_res"] = 0.0
    stored["reli_res"] = 0.0
    stored["reg_research"] = 0.0
    stored["reg_total"] = 0.0
    stored["reg_adapted"] = 0.0
    stored["reg_unadapted"] = 0.0
    stored["reg_unadapted_initial"] = 0.0
    stored["reg_pending"] = False
    # v0.9.5 item 3: a returning team keeps its last traits; a
    # first-time joiner (no traits yet) gets a randomised set.
    if valid_bot_traits(stored.get("bot_traits")) is None:
        stored["bot_traits"] = random_bot_traits(rng)
    # v0.9.5 item 4: a joining team has no relation history.
    stored["relation_donations_count"] = 0
    stored["relation_donations_total"] = 0.0
    stored["relation_since_year"] = None
    stored["driver1_id"] = None
    stored["driver2_id"] = None
    stored["is_ai"] = bool(is_ai)
    stored["owner_player_id"] = owner_player_id
    stored["points"] = 0
    stored["points_kept"] = 0
    stored["best_pos"] = None
    stored["season_wins"] = 0
    stored["best_finish_round"] = None
    stored["ai_academy_signed"] = False
    stored["activities_used"] = []
    stored["manager_assistant"] = False
    stored["assistant_paid_key"] = None
    stored["in_debt"] = False
    stored["debt_interest_last_race"] = 0.0
    career["stored_teams"].remove(stored)
    career["teams"].append(stored)
    log_transfer(career, f"{stored['name']} joins the grid")
    add_announcement(career, f"{stored['name']} joins the grid.",
                     kind="grid")
    add_media_entry(career,
                    f"{stored['name']} are joining the grid for the "
                    f"{career.get('year')} season.",
                    "transfer")
    return True, f"{stored['name']} joins the grid ✓", stored


def create_stored_team(career, player_id, stored_name, d1_id, d2_id):
    """v0.9.0 (5a): a player picks an EXISTING stored team not already
    in the sport — no custom name/colour, hit the ground running with
    a real team. Either way (stored or fully custom), the player must
    choose 2 drivers from the free-agent / F2 pool (1-year contracts).
    The team starts at the standard setup (see team_joins_grid) and
    keeps the stored team's name, colour, titles and reputation.
    Returns (ok, message, team)."""
    stored = stored_team_by_name(career, stored_name)
    if not stored:
        return False, "No such stored team.", None
    if d1_id == d2_id:
        return False, "Pick two different drivers.", None
    picked = []
    for did in (d1_id, d2_id):
        d = get_driver(career, did)
        if not d or d["status"] not in ("free", "f2"):
            return False, "Pick drivers from the free-agent / F2 pool.", None
        picked.append(d)
    ok, why, team = team_joins_grid(career, stored, is_ai=False,
                                    owner_player_id=player_id)
    if not ok:
        return False, why, None
    for d, slot in zip(picked, ("driver1_id", "driver2_id")):
        d["status"] = "f1"
        d["team_id"] = team["id"]
        d["contract_left"] = 1
        d["academy_team_id"] = None
        team[slot] = d["id"]
    return True, f"{team['name']} joins the grid with you at the wheel ✓", team


def team_leaves_grid(career, team, rng=None, reason="bot"):
    """v0.9.0 (4/11): a team LEAVES the sport. Its drivers go to FREE
    AGENTS (main + T&R; academy juniors lose the affiliation and stay
    free/F2), its relations end (its customers become independent, its
    parent loses a supplied team), and its reputation takes a HUGE dip
    (base -25; -40 when a driver is contracted beyond the year the
    team leaves — the team is breaking a promise, not just winding
    down). The team record is NOT wiped: it moves to the stored pool
    with its stats (c_wins, team_rep after the dip, is_custom,
    colour, name) intact, so a returning team keeps them — but on
    rejoining it returns with the DEFAULT setup (perf/money reset —
    see team_joins_grid). Returns (ok, message)."""
    if not any(t is team for t in career["teams"]):
        return False, "No such team on the grid."
    if not grid_can_leave(career):
        return False, (f"The grid cannot drop below {GRID_MIN_TEAMS} teams.")
    # Two-tier rep dip: heavier when a MAIN driver is contracted
    # beyond the year the team leaves (contract_left > 1 means the
    # contract runs past the current season — the team is breaking a
    # promise, not just winding down). T&R drivers do not count
    # toward the tier ("both drivers" = the two main drivers).
    drivers = team_drivers(career, team) + team_tr_drivers(career, team)
    beyond = any((d.get("contract_left") or 0) > 1
                 for d in team_drivers(career, team))
    dip = LEAVE_REP_DIP_HEAVY if beyond else LEAVE_REP_DIP
    adjust_team_rep(team, dip)
    # Drivers to free agents (championship points follow the driver;
    # the points they scored FOR this team stay banked with it).
    for d in list(drivers):
        _release_driver(career, d, team)
        if team.get("driver1_id") == d["id"]:
            team["driver1_id"] = None
        if team.get("driver2_id") == d["id"]:
            team["driver2_id"] = None
        if d.get("f2_tr"):
            d["status"] = "f2"
            d["f2_tr"] = False
        else:
            d["status"] = "free"
    # Academy juniors lose the affiliation (they stay free/F2).
    for d in team_academy_drivers(career, team):
        d["academy_team_id"] = None
    # Relations end: the teams it supplies become independent, and
    # its own supplier link (if any) is cut. Pending proposals
    # involving the team expire with it.
    for supplied in supplied_teams(career, team):
        _end_relation(career, supplied)
    if team.get("supplier_id"):
        _end_relation(career, team)
    career["relation_proposals"] = [
        p for p in (career.get("relation_proposals") or [])
        if p.get("proposer_team_id") != team["id"]
        and p.get("target_team_id") != team["id"]]
    # Clear the racing state (the record keeps its stats).
    team["supplier_id"] = None
    team["supplier_name"] = None
    team["sup_stage"] = 0
    team["relation_years"] = 0
    team["wanted"] = []
    team["break_notice"] = None
    team["junior_share_last_race"] = 0.0
    team["junior_share_season"] = 0.0
    team["junior_share_received_last_race"] = 0.0
    team["junior_share_received_season"] = 0.0
    team["tuning"] = 0
    team["perf_res"] = 0.0
    team["reli_res"] = 0.0
    team["reg_research"] = 0.0
    team["reg_total"] = 0.0
    team["reg_adapted"] = 0.0
    team["reg_unadapted"] = 0.0
    team["reg_pending"] = False
    team["points"] = 0
    team["points_kept"] = 0
    team["best_pos"] = None
    team["season_wins"] = 0
    team["best_finish_round"] = None
    team["ai_academy_signed"] = False
    team["activities_used"] = []
    team["manager_assistant"] = False
    team["assistant_paid_key"] = None
    team["in_debt"] = False
    team["debt_interest_last_race"] = 0.0
    team["is_ai"] = True
    team["owner_player_id"] = None
    # Remove from the grid, store the record. The prev orders must
    # not reference a team that left.
    career["teams"] = [t for t in career["teams"] if t is not team]
    career.setdefault("stored_teams", []).append(team)
    career["prev_team_order"] = [
        tid for tid in (career.get("prev_team_order") or [])
        if tid != team["id"]]
    if team["id"] in (career.get("wb_ready") or []):
        career["wb_ready"].remove(team["id"])
    (career.get("wb_offers") or {}).pop(team["id"], None)
    log_transfer(career, f"{team['name']} leaves the sport")
    add_announcement(career, f"{team['name']} leaves the sport.",
                     kind="grid")
    add_media_entry(career,
                    f"{team['name']} are leaving the sport at the end "
                    f"of the {career.get('year')} season.",
                    "transfer")
    return True, f"{team['name']} leaves the sport."


def leave_as_principal(career, player_id, leave_team_too=False):
    """v0.9.0 (4): a PLAYER leaves their team during the winter break.
    Principal only (the default): the team STAYS on the grid and
    becomes AI — the player can then choose ANOTHER team, or leave
    the lobby entirely. Manager AND team (leave_team_too=True): only
    for a CUSTOM team (a player-chosen name + colour) — the team
    itself leaves the sport (see team_leaves_grid) and the player is
    teamless. A stored-team pick is a real team, so it leaves as
    principal only, like any grid team. Returns (ok, message)."""
    team = next((t for t in career["teams"]
                 if t.get("owner_player_id") == player_id), None)
    if team is None:
        return False, "You don't have a team to leave."
    if career.get("phase") != "winter_break":
        return False, "Teams are only left during the winter break."
    if leave_team_too:
        if not team.get("is_custom"):
            return False, (f"{team['name']} is not a custom team — only a "
                           "custom team can leave the sport with its "
                           "manager. Leave as principal only instead.")
        ok, why = team_leaves_grid(career, team, reason="player")
        if not ok:
            return False, why
        return True, (f"You left {team['name']} — the team leaves the "
                      "sport with you. Pick another team, or leave the lobby.")
    team["is_ai"] = True
    team["owner_player_id"] = None
    if team["id"] in (career.get("wb_ready") or []):
        career["wb_ready"].remove(team["id"])
    (career.get("wb_offers") or {}).pop(team["id"], None)
    return True, (f"You left {team['name']} — the team stays on the grid "
                  "under AI. Pick another team, or leave the lobby.")


def _team_points_last_12_races(career, team_id):
    """A team's points in the last 12 races (from race_history, using
    the race rows' team_id — so a driver who left mid-season still
    counts for the team they raced for). Returns (team_points, races)
    where races is how many race entries were counted (fewer than 12
    early in a career)."""
    entries = (career.get("race_history") or [])[-12:]
    pts = 0
    for e in entries:
        for row in (e.get("race") or []):
            if row.get("team_id") == team_id:
                pts += row.get("points") or 0
    return pts, len(entries)


def _team_season_positions(career, team_id):
    """A team's constructors' position per season, most recent first:
    the live position for the current season, then each season
    snapshot's final order (up to 4 seasons total). Positions are
    1-based; a season the team was not on the grid is skipped."""
    positions = []
    live = constructor_pos(career, team_id)
    if live:
        positions.append(live)
    for snap in reversed(career.get("season_snapshots") or []):
        if len(positions) >= 4:
            break
        teams = snap.get("teams") or []
        for i, t in enumerate(teams, start=1):
            if t.get("id") == team_id:
                positions.append(i)
                break
    return positions


def team_leave_probability(career, team):
    """v0.9.0 (4): the per-winter-break probability (0.0-0.08) that a
    team leaves the sport — from constructors' position + the 12-race
    average + the 4-season average + the rate of change. Teams tend
    to stick when they are frontrunners / midfielders or showing
    improvement; leaving is a LOW probability, at most 8% in the
    worst cases. Builder's formula, correctable:
    - position (current season): the grid in thirds — the top third
      0.00, the middle third 0.01, the bottom third 0.05 (so on an
      11-team grid P1-P3 0.00, P4-P7 0.01, P8-P11 0.05).
    - 12-race average: the team's points per race over the last 12
      races vs the grid's average over the same races — below the
      grid average +0.01, above it -0.01.
    - 4-season average: the team's average constructors' position
      over the last 4 seasons (live + snapshots) vs its current
      position — currently WORSE than its average (declining) +0.01,
      currently BETTER (improving) -0.01.
    - rate of change: the team's points per race in the most recent
      6 races vs the 6 before them — declining +0.01, improving
      -0.01.
    Clamped to [0, 0.08]. The worst case (P12, below average,
    declining on both trends) is exactly 0.08; a frontrunner is 0."""
    pos = constructor_pos(career, team["id"])
    n = len(career["teams"])
    if pos <= max(1, n // 3):
        base = 0.0
    elif pos <= max(2, (2 * n) // 3):
        base = 0.01
    else:
        base = 0.05
    # 12-race average vs the grid average.
    pts, races = _team_points_last_12_races(career, team["id"])
    avg = pts / races if races else 0.0
    total = sum(_team_points_last_12_races(career, t["id"])[0]
                for t in career["teams"])
    grid_avg = (total / races / max(1, len(career["teams"]))) if races else 0.0
    adj = 0.01 if avg < grid_avg else (-0.01 if avg > grid_avg else 0.0)
    # 4-season average position vs the current position.
    positions = _team_season_positions(career, team["id"])
    if len(positions) >= 2:
        season_avg = sum(positions[1:]) / len(positions[1:])
        if pos > season_avg:
            adj += 0.01  # declining vs its own history
        elif pos < season_avg:
            adj -= 0.01  # improving vs its own history
    # Rate of change: last 6 races vs the 6 before them.
    entries = (career.get("race_history") or [])[-12:]
    if len(entries) >= 12:
        def _pts_in(es):
            return sum((row.get("points") or 0)
                       for e in es for row in (e.get("race") or [])
                       if row.get("team_id") == team["id"])
        recent = _pts_in(entries[6:])
        earlier = _pts_in(entries[:6])
        if recent < earlier:
            adj += 0.01
        elif recent > earlier:
            adj -= 0.01
    return min(LEAVE_PROB_MAX, max(0.0, base + adj))


def bot_team_leave_roll(career, rng=None):
    """v0.9.0 (4/13): at the opening of a winter-break round, each BOT
    team rolls to leave the sport — the per-break probability (see
    team_leave_probability) spread EVENLY across the three WB rounds
    (per-round probability = total / 3, rolled each round), so a team
    can leave in ANY of the three rounds. The grid minimum (8) gates
    it, and the roll runs once per round (see leave_roll_done).
    v0.9.1 (4): the cheats-menu "Custom Team Retirements" toggle —
    when ON, the automatic roll is disabled entirely and only cheats
    force-leave (or a player choosing to leave) can take a team off
    the grid. Returns the list of teams that left."""
    rng = rng or random
    # v0.9.1 (4): custom team retirements ON — the game takes no
    # team off the grid by itself any more.
    if career.get("custom_team_retirements"):
        return []
    # v0.9.0 (4/13): the roll only runs when the career has at least
    # one human-owned team — a bot-only career is a simulation (no
    # player to inform), and a random leave there would make
    # season-playing tests non-deterministic. The cheats
    # force-join/leave queue is explicit and is NOT gated this way.
    if not any(t.get("owner_player_id") for t in career.get("teams") or []):
        return []
    key = f"{career.get('year')}WB{career.get('wb_round') or 1}"
    if career.get("leave_roll_done") == key:
        return []
    career["leave_roll_done"] = key
    left = []
    for team in list(career["teams"]):
        if not team.get("is_ai"):
            continue
        if not grid_can_leave(career):
            break
        p = team_leave_probability(career, team)
        if p <= 0:
            continue
        if rng.random() < p / WINTER_BREAK_ROUNDS:
            ok, _why = team_leaves_grid(career, team, rng=rng, reason="bot")
            if ok:
                left.append(team)
    return left


def process_cheat_grid_queue(career, rng=None):
    """v0.9.0 (14): apply the queued cheats-forced grid changes at the
    winter-break open (wb_round 1) — a forced bot join (from the
    stored pool), a forced leave (from the grid), or (v0.9.3) a
    swap (a stored identity takes over a grid team). A change the
    grid bounds block (join at 12, leave at 8) is dropped with a
    media entry, not carried to the next break; a swap whose grid
    or stored team no longer exists is dropped the same way.
    Returns the messages."""
    rng = rng or random
    queue = list(career.get("cheat_grid_queue") or [])
    career["cheat_grid_queue"] = []
    msgs = []
    for item in queue:
        if item.get("kind") == "join":
            stored = stored_team_by_name(career, item.get("ref"))
            if not stored:
                msgs.append(f"Cheat: {item.get('ref')} is not a stored team.")
                continue
            ok, why, _t = team_joins_grid(career, stored, is_ai=True,
                                          owner_player_id=None, rng=rng)
            msgs.append(f"Cheat: {why}" if ok else f"Cheat: {why}")
            if not ok:
                add_media_entry(
                    career,
                    f"{item.get('ref')} could not join the grid "
                    f"({why}).",
                    "transfer")
        elif item.get("kind") == "leave":
            # The queued ref is a team NAME (the menu picks by name)
            # — resolve by name, like the immediate winter-break
            # path. (v0.9.3 fix: this used get_team's id lookup, so
            # a queued force-leave never matched and silently did
            # nothing at the break.)
            team = next((t for t in career["teams"]
                         if t["name"] == item.get("ref")), None)
            if not team:
                msgs.append(f"Cheat: no team {item.get('ref')} on the grid.")
                continue
            ok, why = team_leaves_grid(career, team, rng=rng, reason="cheat")
            msgs.append(f"Cheat: {why}" if ok else f"Cheat: {why}")
            if not ok:
                add_media_entry(
                    career,
                    f"{team['name']} could not leave the grid ({why}).",
                    "transfer")
        elif item.get("kind") == "swap":
            grid_team = next((t for t in career["teams"]
                              if t["name"] == item.get("ref")), None)
            stored = stored_team_by_name(career, item.get("stored_ref"))
            if not grid_team or not stored:
                missing = (item.get("ref") if not grid_team
                           else item.get("stored_ref"))
                msgs.append(
                    f"Cheat: swap dropped — {missing} is no longer "
                    f"available.")
                add_media_entry(
                    career,
                    f"The {item.get('stored_ref')} takeover of "
                    f"{item.get('ref')} fell through — {missing} is "
                    f"no longer available.",
                    "transfer")
                continue
            ok, why = team_swaps_identity(
                career, grid_team, stored,
                keep_relations=item.get("keep_relations", True))
            msgs.append(f"Cheat: {why}" if ok else f"Cheat: {why}")
            if not ok:
                add_media_entry(
                    career,
                    f"The {item.get('stored_ref')} takeover of "
                    f"{item.get('ref')} fell through ({why}).",
                    "transfer")
    return msgs


def cheat_force_grid(career, ref, join, rng=None):
    """v0.9.0 (14): force a new bot team to join (from the stored
    pool) or leave (from the grid) at the EARLIEST time — immediately
    if the career is in a winter break now, otherwise queued for the
    next winter-break open (see process_cheat_grid_queue). The grid
    bounds still apply (join blocked at 12, leave blocked at 8).
    Returns (ok, message)."""
    rng = rng or random
    if career.get("phase") == "winter_break":
        if join:
            stored = stored_team_by_name(career, ref)
            if not stored:
                return False, f"No stored team {ref}."
            ok, why, _t = team_joins_grid(career, stored, is_ai=True,
                                          owner_player_id=None, rng=rng)
            return ok, f"Cheat: {why}" if ok else why
        team = next((t for t in career["teams"] if t["name"] == ref), None)
        if not team:
            return False, f"No team {ref} on the grid."
        ok, why = team_leaves_grid(career, team, rng=rng, reason="cheat")
        return ok, f"Cheat: {why}" if ok else why
    career.setdefault("cheat_grid_queue", []).append(
        {"kind": "join" if join else "leave", "ref": ref})
    what = "join" if join else "leave"
    return True, (f"Cheat: {ref} will {what} the grid at the next "
                  "winter break.")


def _repoint_team_refs(career, old_id, new_id, new_name):
    """v0.9.3 (1): after a swap exchanges a grid team's identity
    (and id) with a stored team's, every LIVE reference to the old
    id follows the team to its new id: drivers' current affiliation
    (team_id / academy_team_id), their happiness/loyalty memory of
    the team, supplied teams' supplier link, break notices the
    team issued, the previous-season order, winter-break ready /
    offers, pending secret meetings and their cooldowns, and queued
    pop-ups. Historical references are deliberately NOT re-pointed:
    a driver's last_team_id and the race-history / snapshot team
    ids keep the old id, which now resolves to the outgoing
    identity in the stored pool — history keeps the old name."""
    for d in career.get("drivers") or []:
        if d.get("team_id") == old_id:
            d["team_id"] = new_id
        if d.get("academy_team_id") == old_id:
            d["academy_team_id"] = new_id
        for key in ("happiness_by_team", "loyalty_by_team"):
            mem = d.get(key) or {}
            if old_id in mem:
                # The live relationship (with the team the driver is
                # at now) wins over any stale memory of the
                # incoming identity from a past stint.
                mem[new_id] = mem.pop(old_id)
    for t in career.get("teams") or []:
        if t.get("supplier_id") == old_id:
            t["supplier_id"] = new_id
            t["supplier_name"] = new_name
        notice = t.get("break_notice") or {}
        if notice.get("breaker_id") == old_id:
            notice["breaker_id"] = new_id
    career["prev_team_order"] = [
        new_id if tid == old_id else tid
        for tid in (career.get("prev_team_order") or [])]
    career["wb_ready"] = [
        new_id if tid == old_id else tid
        for tid in (career.get("wb_ready") or [])]
    offers = career.get("wb_offers") or {}
    if old_id in offers:
        offers[new_id] = offers.pop(old_id)
    for m in career.get("meetings") or []:
        if m.get("requester_team_id") == old_id:
            m["requester_team_id"] = new_id
    cds = career.get("meeting_cooldowns") or {}
    for key in list(cds):
        if key.startswith(f"{old_id}:"):
            cds[f"{new_id}:{key.split(':', 1)[1]}"] = cds.pop(key)
    for p in career.get("pending_popups") or []:
        if p.get("team_id") == old_id:
            p["team_id"] = new_id


def team_swaps_identity(career, grid_team, stored, keep_relations=True):
    """v0.9.3 (1): a stored team BUYS a grid team — the stored
    identity takes over the grid team's operation and rebrands it.
    The grid team keeps EVERYTHING operational: money, car perf,
    reliability, main / T&R / academy drivers, contracts,
    constructors' points, research and reg state, and its human
    owner (who now owns the rebranded team). Only the identity
    changes — name, colour, titles (c_wins), reputation (team_rep)
    and is_custom come from the stored identity; the outgoing
    identity moves onto the stored record with its titles and
    reputation as of the swap ("never fully delete a team and its
    identity"). The id is part of the identity exchange, so
    historical references (race rows, season snapshots, drivers'
    last_team_id) keep resolving to the outgoing identity in
    storage — history keeps the old name. The incoming identity
    takes NO return reputation dip (a buyout is not a comeback).
    keep_relations: True carries the team's customer/junior deals
    over to the new identity; False ends every deal involving the
    team (as customer, junior or parent). Returns (ok, message)."""
    if not any(t is grid_team for t in career["teams"]):
        return False, "No such team on the grid."
    if not any(s is stored for s in (career.get("stored_teams") or [])):
        return False, "That team is not in the stored pool."
    old_id, new_id = grid_team["id"], stored["id"]
    old_name, new_name = grid_team["name"], stored["name"]
    # Capture the relation shape BEFORE the identity (and id) swap:
    # supplied_teams matches on the supplier's id.
    supplied = supplied_teams(career, grid_team)
    has_supplier = bool(grid_team.get("supplier_id"))
    # Exchange the identity fields between the two records. The
    # grid record keeps every operational field; the stored record
    # keeps its placeholder perf/money (reset on any later join).
    for field in ("id", "name", "colour", "c_wins", "team_rep",
                  "is_custom"):
        grid_team[field], stored[field] = stored[field], grid_team[field]
    # Live references follow the team to its new id.
    _repoint_team_refs(career, old_id, new_id, new_name)
    if keep_relations:
        # Pending proposals survive the rebrand, ids re-pointed.
        for p in career.get("relation_proposals") or []:
            for key in ("proposer_team_id", "target_team_id",
                        "supplier_team_id", "customer_team_id"):
                if p.get(key) == old_id:
                    p[key] = new_id
    else:
        # Every deal involving the team ends — the teams it
        # supplies become independent, its own supplier link is
        # cut, and pending proposals involving it expire.
        for cust in supplied:
            _end_relation(career, cust)
        if has_supplier:
            _end_relation(career, grid_team)
        career["relation_proposals"] = [
            p for p in (career.get("relation_proposals") or [])
            if old_id not in (p.get("proposer_team_id"),
                              p.get("target_team_id"),
                              p.get("supplier_team_id"),
                              p.get("customer_team_id"))]
        # The junior-share tallies belonged to the ended deals.
        grid_team["junior_share_last_race"] = 0.0
        grid_team["junior_share_season"] = 0.0
        grid_team["junior_share_received_last_race"] = 0.0
        grid_team["junior_share_received_season"] = 0.0
    log_transfer(career, f"{new_name} takes over {old_name}")
    add_media_entry(career,
                    f"{new_name} have bought {old_name} and will "
                    f"race under the {new_name} name from the "
                    f"{career.get('year')} season.",
                    "transfer")
    return True, f"{new_name} takes over {old_name} ✓"


def cheat_swap_team(career, grid_ref, stored_ref, keep_relations=True,
                    rng=None):
    """v0.9.3 (1): cheats swap-a-team — a stored identity buys a
    grid team at the earliest winter break: immediately if the
    career is in one now, otherwise queued for the next
    winter-break open (see process_cheat_grid_queue). Grid bounds
    do not apply (the grid size is unchanged). Both refs are
    validated up front so a typo fails now, not at the break.
    Returns (ok, message)."""
    grid_team = next((t for t in career["teams"]
                      if t["name"] == grid_ref), None)
    if not grid_team:
        return False, f"No team {grid_ref} on the grid."
    stored = stored_team_by_name(career, stored_ref)
    if not stored:
        return False, f"No stored team {stored_ref}."
    if career.get("phase") == "winter_break":
        ok, why = team_swaps_identity(career, grid_team, stored,
                                      keep_relations=keep_relations)
        return ok, f"Cheat: {why}" if ok else why
    career.setdefault("cheat_grid_queue", []).append({
        "kind": "swap", "ref": grid_ref, "stored_ref": stored_ref,
        "keep_relations": bool(keep_relations)})
    return True, (f"Cheat: {stored_ref} will take over {grid_ref} "
                  f"at the next winter break.")


# ---------------------------------------------------------------------------
# Human actions during a round
# ---------------------------------------------------------------------------

def do_research(career, team_id, priority, amount):
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return False, "Amount must be a number."
    if amount <= 0:
        return False, "Research amount must be positive."
    if amount > team["money"]:
        return False, "Not enough money."
    if priority not in ("perf", "reliability"):
        return False, "Priority must be Performance or Reliability."
    # From Main.py: Performance adds PerfRes and -(invest/3) ReliRes;
    # Reliability adds ReliRes and -(invest/5) PerfRes.
    # v0.4: each T&R driver adds +25% to the research POOL gained
    # (x1.30 with one T&R driver, x1.60 with two). The cross-penalty
    # is not boosted — it is a cost of the investment, not a gain.
    mult = research_multiplier(career, team)
    if priority == "perf":
        team["perf_res"] += amount * mult
        team["reli_res"] -= amount / 3.0
        team["perf_res_gross"] = float(team.get("perf_res_gross") or 0.0) + amount
    else:
        team["perf_res"] -= amount / 5.0
        team["reli_res"] += amount * mult
        team["reli_res_gross"] = float(team.get("reli_res_gross") or 0.0) + amount
    team["money"] -= amount
    label = "Performance" if priority == "perf" else "Reliability"
    pool = team["perf_res"] if priority == "perf" else team["reli_res"]
    bonus = f" (x{mult:.2f} with T&R drivers)" if mult > 1.0 else ""
    return True, f"Invested ${amount:.2f}M in {label} research ✓ (pool now {pool:.2f}){bonus}"


def do_develop(career, team_id, chart_on=True):
    """From Main.py: Develop Parts costs $1M, converts banked research into
    car performance / reliability (Team.py addPerf / addRel).

    v0.5: the PERF gain is multiplied by the team's driver
    development factor (1 + the main 2 + T&R drivers' contributions
    — experience, wins, rating). The RELIABILITY gain is unchanged:
    drivers contribute to performance development, not reliability.
    The T&R research-pool bonus is a separate mechanic and is
    untouched (it boosts the pool an investment buys, not the
    develop step).
    v0.7.3: the pop-up respects the perf chart toggle — when the
    chart is OFF, the message shows the success and the $1M spent
    (and the reliability gain, which is a visible stat) but NOT the
    perf gained, since perf is hidden with the chart off. Chart on
    shows the current message, perf gained included."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if team["money"] < 1.0:
        return False, "Need at least $1M to develop parts."
    dev_factor = team_dev_factor(career, team)
    perf_gain = add_perf_gain(team["perf"], team["perf_res"]) * dev_factor
    rel_gain = add_rel_gain(team["reli_res"])
    team["perf"] = min(PERF_MAX, team["perf"] + perf_gain)
    team["rel"] += rel_gain
    # v0.6.1: the reliability cap is 1.0 (was 0.99), so a team that
    # fully invests in reliability CAN reach "all good" — 0% DNF chance.
    team["rel"] = max(0.5, min(1.0, team["rel"]))
    team["perf_res"] = 0.0
    team["reli_res"] = 0.0
    team["perf_res_gross"] = 0.0
    team["reli_res_gross"] = 0.0
    team["money"] -= 1.0
    if chart_on:
        return True, (f"Parts developed ✓ — Perf {team['perf']:.1f} (+{perf_gain:.1f}), "
                      f"Reliability {team['rel']:.2f} (+{rel_gain:.2f}), $1M spent"
                      f" (driver development ×{dev_factor:.2f})")
    return True, (f"Parts developed ✓ — Reliability {team['rel']:.2f} "
                  f"(+{rel_gain:.2f}), $1M spent"
                  f" (driver development ×{dev_factor:.2f})")


def do_tuning(career, team_id, value):
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    try:
        value = int(value)
    except (TypeError, ValueError):
        return False, "Tuning must be a whole number."
    if not -3 <= value <= 3:
        return False, "Tuning must be between -3 and 3."
    team["tuning"] = value
    return True, f"Tuning set to {value:+d} ✓"


def reg_open_for(career, team):
    """v0.4 (feature 7): regulation research (adaptation + research
    for next season's regulations) is open from the first round of
    the season's second half (v0.9.5: round floor(N/2)+1), and
    stays open during the winter break while a reg change is
    pending. Before that the control is greyed out."""
    if career.get("phase") == "winter_break":
        return bool(team.get("reg_pending"))
    return (career.get("phase") == "round"
            and career.get("round", 1) >= reg_open_round(career))


def reg_unadapted_share(team):
    """v0.9.5 Addition A: the share of reg-affected parts still
    unadapted — unadapted now / unadapted at the freeze (0 when
    nothing needed adapting, e.g. the minor-year bottom team)."""
    initial = float(team.get("reg_unadapted_initial") or 0.0)
    if initial <= 0:
        return 0.0
    return max(0.0, min(1.0,
                        float(team.get("reg_unadapted") or 0.0) / initial))


def init_reg_state(career):
    """v0.4 (feature 7): when regulation research opens, initialise
    every team's regulation state for next season's regulations,
    from the car perf at that moment. Minor year: unadapted = own
    perf - bottom team's perf (the top team adapts the most, the
    bottom team is fully adapted and can research straight away).
    Major year: ALL parts are unadapted (unadapted = the full car
    perf)."""
    if not career["teams"]:
        return
    major = career.get("next_reg_kind") == "Major"
    bottom = min(t["perf"] for t in career["teams"])
    # Record which change this state is FOR — the change into the
    # season after this one. start_next_season() applies it with
    # the right target (minor 12 / major 35).
    career["pending_reg_year"] = career.get("next_reg_year")
    career["pending_reg_kind"] = career.get("next_reg_kind")
    for team in career["teams"]:
        total = float(team["perf"])
        unadapted = total if major else max(0.0, total - bottom)
        team["reg_total"] = total
        team["reg_unadapted"] = round(unadapted, 2)
        # v0.9.5 Addition A: remember the freeze amount — the
        # unadapted share at the rollover scales the reliability hit.
        team["reg_unadapted_initial"] = round(unadapted, 2)
        team["reg_adapted"] = round(total - unadapted, 2)
        team["reg_pending"] = True
        # reg_research is NOT reset here — it is already 0 for a team
        # that has never researched, and any pool built up before
        # regs opened (bots only) is kept.
    # v1.0.2: regulation adaptation opening is an FIA Announcement.
    add_announcement(
        career,
        f"Regulation adaptation is now open for the "
        f"{career.get('next_reg_year')} "
        f"{career.get('next_reg_kind') or 'Minor'} regulation change.",
        kind="reg_open")


def reg_view(career, team):
    """v0.4 (feature 7): the regulation progress a player is allowed
    to see — percentages and money ONLY, never the true car
    performance value. Returns {open, adapted_pct, unadapted_pct,
    adapt_cost, research, kind, year, opens_round, rel_hit_pct,
    last_result}. v0.9.5: opens_round is the scaled opening round;
    rel_hit_pct is the reliability hit (percentage points) the team
    would take if the season started now; last_result carries the
    just-applied reg change's outcome for this team."""
    total = float(team.get("reg_total") or 0.0)
    adapted = float(team.get("reg_adapted") or 0.0)
    unadapted = float(team.get("reg_unadapted") or 0.0)
    if total > 0:
        adapted_pct = round(100.0 * adapted / total, 1)
        unadapted_pct = round(100.0 * unadapted / total, 1)
    else:
        adapted_pct = 100.0 if not unadapted else 0.0
        unadapted_pct = 100.0 - adapted_pct
    major = (career.get("pending_reg_kind") or career.get("next_reg_kind")) == "Major"
    rel_hit_pct = round(100.0 * reg_reliability_loss(
        reg_unadapted_share(team), major), 1) if team.get("reg_pending") else 0.0
    last_result = None
    last = career.get("last_reg_change") or {}
    if last.get("year") == career.get("year"):
        for ch in last.get("changes") or []:
            if ch.get("team") == team["name"]:
                last_result = {
                    "kind": last.get("kind"),
                    "adapted_pct": ch.get("adapted_pct"),
                    "rel_loss_pct": ch.get("rel_loss_pct", 0.0),
                }
                break
    return {
        "open": reg_open_for(career, team),
        "adapted_pct": adapted_pct,
        "unadapted_pct": unadapted_pct,
        "adapt_cost": round(unadapted * REG_ADAPT_COST_PER_POINT, 2),
        "research": round(float(team.get("reg_research") or 0.0), 2),
        "kind": career.get("next_reg_kind") or "Minor",
        "year": career.get("next_reg_year"),
        "opens_round": reg_open_round(career),
        "rel_hit_pct": rel_hit_pct,
        "last_result": last_result,
    }


def do_reg_adapt(career, team_id, points=None):
    """v0.4 (feature 7): spend money to adapt unadapted car parts to
    next season's regulations — $0.50M per point of car perf (v1.0.0).
    points=None adapts everything still unadapted; otherwise adapt
    up to that many points. Only while reg research is open."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if not reg_open_for(career, team):
        return False, (f"Regulation research opens at round "
                       f"{reg_open_round(career)}.")
    unadapted = float(team.get("reg_unadapted") or 0.0)
    if unadapted <= 0:
        return False, "Your car is already fully adapted to the new regulations."
    if points is None:
        want = unadapted
    else:
        try:
            want = float(points)
        except (TypeError, ValueError):
            return False, "Adapt amount must be a number."
        if want <= 0:
            return False, "Adapt amount must be positive."
    adapt = min(want, unadapted)
    cost = round(adapt * REG_ADAPT_COST_PER_POINT, 2)
    if cost > team["money"]:
        affordable = int(team["money"] / REG_ADAPT_COST_PER_POINT)
        if affordable <= 0:
            return False, f"Need ${cost:.2f}M to adapt {adapt:.1f} pts."
        adapt = float(affordable)
        cost = round(adapt * REG_ADAPT_COST_PER_POINT, 2)
    team["reg_unadapted"] = round(unadapted - adapt, 2)
    team["reg_adapted"] = round(float(team.get("reg_adapted") or 0.0) + adapt, 2)
    team["money"] -= cost
    left = float(team.get("reg_unadapted") or 0.0)
    done = " — fully adapted ✓, regulation research is now open" if left <= 0 else ""
    return True, (f"Adapted {adapt:.1f} pts to the new regulations ✓ "
                  f"(${cost:.2f}M, {left:.1f} pts still to adapt){done}")


def do_reg_research(career, team_id, amount):
    """Reg Research (v0.4): a separate pool from normal research.
    Money in now is carried to the next reg change at season start.
    Only available once the car is 100% adapted to the new
    regulations, and only while reg research is open (round 7+, or
    winter break with a pending reg change)."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if not reg_open_for(career, team):
        return False, (f"Regulation research opens at round "
                       f"{reg_open_round(career)}.")
    if float(team.get("reg_unadapted") or 0.0) > 0:
        return False, ("Adapt your car to the new regulations first — "
                       "regulation research opens once you are 100% adapted.")
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return False, "Amount must be a number."
    if amount <= 0:
        return False, "Amount must be positive."
    if amount > team["money"]:
        return False, "Not enough money."
    team["reg_research"] += amount
    team["money"] -= amount
    return True, (f"Invested ${amount:.2f}M in regulation research ✓ "
                  f"(total ${team['reg_research']:.2f}M)")


def rounds_remaining_for(career, driver):
    """v0.7.3: rounds left on a driver's contract, shared by
    break_fee_for_driver and the academy poach fee — in the winter
    break: contract years x rounds per season; in season: the rest
    of this season plus the full seasons left after it. v0.9.5:
    rounds per season is the season's (or, in the break, the voted
    next season's) length."""
    n = rounds_per_season(career)
    if career.get("phase") == "winter_break":
        return driver["contract_left"] * n
    return ((n - career["round"] + 1)
            + max(0, driver["contract_left"] - 1) * n)


def break_fee_for_driver(career, driver):
    """v0.4: the contract-break fee for one driver, from the v0.3
    formula — rounds_remaining x salary/rounds + $3.0M (v0.7.3: the
    flat was $2.0M), where rounds_remaining is
    rounds_remaining_for() above. Used for the occupant of a seat
    being replaced AND for poaching a driver out of another team's
    contract. It is the shared formula, so the $3.0M flat also
    raises the seat-occupant break fee and release fees."""
    rounds_remaining = rounds_remaining_for(career, driver)
    return round(rounds_remaining * driver["salary"]
                 / rounds_per_season(career) + 3.0, 2)


def academy_poach_fee(career, driver):
    """v0.7.3: poaching an academy junior from another team's Driver
    Academy costs half the salary term plus a $1.0M flat fee —
    rounds_remaining x salary/rounds x 0.5 + $1.0M. Academy drivers
    were free to poach before; signing your OWN academy junior is
    free (sign_cost only charges this when the academy belongs to
    another team)."""
    rounds_remaining = rounds_remaining_for(career, driver)
    return round(rounds_remaining * driver["salary"]
                 / rounds_per_season(career) * 0.5 + 1.0, 2)


def sign_cost(career, team_id, driver_id, target):
    """v0.4: the total cost of signing a driver, computed the exact
    way sign_driver() / sign_tr_driver() charge it — the single
    source of truth, so the number shown in the Driver Market is
    always the number charged.

    target is ("seat", 1 | 2) for a main seat or ("tr", None) for a
    T&R slot. The cost is:
      break fee for the occupant of the target main seat (0 for an
        empty seat, and 0 for a T&R slot — it is a new affiliation)
    + break fee for the driver being signed, IF they are currently
        under contract with another team (poaching, main or T&R),
        or half the salary term + $1.0M IF they are another team's
        academy junior (v0.7.3 academy poach fee).
    Signing itself is FREE — a driver's MV is their salary per
    season, paid salary/12 after each race, never upfront (v0.3).

    Returns {total, break_fee, poach_fee, affordable} or None when
    the team/driver/target is invalid."""
    team = get_team(career, team_id)
    if not team:
        return None
    d = get_driver(career, driver_id)
    if not d:
        return None
    if target[0] == "seat":
        if target[1] not in (1, 2):
            return None
    elif target[0] != "tr":
        return None
    break_fee = 0.0
    if target[0] == "seat":
        slot = "driver1_id" if target[1] == 1 else "driver2_id"
        current = get_driver(career, team[slot]) if team[slot] else None
        if current:
            break_fee = break_fee_for_driver(career, current)
    poach_fee = 0.0
    # Poaching: the driver is under contract with another team
    # (a main driver there, or a T&R driver there).
    if d.get("status") in ("f1", "tr") and d.get("team_id") and d["team_id"] != team["id"]:
        poach_fee = break_fee_for_driver(career, d)
    # v0.7.3: poaching an academy junior from ANOTHER team's Driver
    # Academy costs half the salary term + $1.0M (see
    # academy_poach_fee). Your own academy junior is free.
    elif d.get("academy_team_id") and d["academy_team_id"] != team["id"]:
        poach_fee = academy_poach_fee(career, d)
    total = round(break_fee + poach_fee, 2)
    return {"total": total, "break_fee": break_fee, "poach_fee": poach_fee,
            "affordable": total <= team["money"]}


def break_cost(career, team_id, driver_id, seat):
    """Cost of signing a free-agent / F2 driver into a main seat —
    the v0.3 helper, kept for the market UI and the old tests. It is
    sign_cost() for ("seat", seat) with a free/F2 driver (no poaching
    fee, since the driver is not under contract with another team).
    Returns {total, break_fee, affordable} or None."""
    if seat not in (1, 2):
        return None
    d = get_driver(career, driver_id)
    if not d or d["status"] not in ("free", "f2"):
        return None
    quote = sign_cost(career, team_id, driver_id, ("seat", seat))
    if quote is None:
        return None
    return {"total": quote["total"], "break_fee": quote["break_fee"],
            "affordable": quote["affordable"]}


def _sign_driver_common(career, team, d, contract_years, as_tr=False):
    """Shared tail of a signing: the driver joins the team with a
    fresh per-team tally (championship points/wins/best finish follow
    the driver; an F2 driver starts at 0 — their F2 points must not
    carry into F1).
    v0.7.3: an F2 driver joining as T&R KEEPS racing F2 — they keep
    their F2 tally in the plain fields (f2_tr) and their F1 results
    go in the f1_* fields (see race.f1_tally). An F2 driver joining
    a MAIN seat leaves F2: the F2 tally is cleared, f2_tr is
    dropped, and their F1 tally starts at 0. (Replaces the v0.7.1
    freeze — _freeze_f2_tally is gone; a promoted driver no longer
    has their F2 points frozen.) as_tr tells the function which
    role the driver is taking."""
    if d["status"] == "f2" or d.get("f2_tr"):
        if as_tr:
            # Staying in F2 as well as holding the T&R contract.
            d["f2_tr"] = True
            d.setdefault("f1_points", 0)
            d.setdefault("f1_wins", 0)
            d.setdefault("f1_podiums", 0)
            d.setdefault("f1_best_pos", None)
            d.setdefault("f1_best_finish_round", None)
        else:
            # Leaving F2 for a main seat — the F2 tally must not
            # carry into F1 (v0.2.1), and the driver stops racing F2.
            d["f2_tr"] = False
            d["points"] = 0
            d["season_wins"] = 0
            d["season_podiums"] = 0
            d["season_qual_h2h"] = 0
            d["best_pos"] = None
            d["best_finish_round"] = None
            d["finish_sum"] = 0
            d["finish_count"] = 0
            d["f1_points"] = 0
            d["f1_wins"] = 0
            d["f1_podiums"] = 0
            d["f1_best_pos"] = None
            d["f1_best_finish_round"] = None
            # v0.4.4: their F2 starts do not count as F1 races — a
            # promoted driver is not registered in the F1 standings
            # until they actually race in F1.
    # A free agent keeps championship points/wins/best finish from an
    # earlier stint; either way the per-team tally restarts at 0.
    d["team_points"] = 0
    d["last_team_id"] = None
    # v0.7.1: a signing takes a fresh slot, so the slot they held
    # on their old team no longer applies (an expiry sets it again
    # when they leave).
    d["last_slot"] = None
    d["contract_left"] = contract_years
    # v0.4.2: signing a main or T&R contract ends the academy
    # affiliation, wherever it was — a driver cannot be an academy
    # junior and a contracted driver at the same time, and the
    # academy slot frees up.
    d["academy_team_id"] = None
    # v0.8.0: the happiness/loyalty relation with the new team —
    # reset to neutral for a brand-new team, averaged with the last
    # stint for a team the driver has been at before.
    apply_signing_relation(career, d, team["id"])


def _release_driver(career, driver, team):
    """A driver leaves a team (replaced mid-season or contract ended):
    the points they scored FOR this team stay with the team (banked
    into points_kept — real F1), their last team is recorded so the
    standings can still show it, and their per-team tally is cleared
    for wherever they go next. Championship points/wins/best finish
    are NOT touched — they follow the driver (v0.2, revised).
    v0.7.1: the slot they held ("seat1" / "seat2" / "tr") is also
    recorded, so the winter-break Drivers tab can offer the expired
    driver for re-signing into the slot they held."""
    if team is not None:
        driver["last_team_id"] = team["id"]
        if team.get("driver1_id") == driver["id"]:
            driver["last_slot"] = "seat1"
        elif team.get("driver2_id") == driver["id"]:
            driver["last_slot"] = "seat2"
        elif driver.get("status") == "tr":
            driver["last_slot"] = "tr"
        team["points_kept"] = team.get("points_kept", 0) + driver.get("team_points", 0)
    driver["team_points"] = 0
    driver["team_id"] = None
    driver["contract_left"] = 0


def sign_driver(career, team_id, driver_id, seat, contract_years=2):
    """Sign a driver into a main seat (1 or 2).

    v0.4: the driver may come from free agency, F2, or another team
    (poaching — main driver or T&R driver, with the break fee from
    sign_cost()). The signed driver takes the seat offered. During
    the winter break, signings go through the offer system instead —
    use winter offers, not this direct signing. v0.7.3: mid-season,
    an F2 driver (or a T&R driver still racing in F2) can only join
    as Test & Reserve — a main seat opens to them once the F2 season
    is over (the winter break).
    v0.3: signing is FREE — no upfront fee. A driver's MV is their
    salary per season, paid salary/12 after each race (see
    run_race_weekend). The only charge is breaking the current
    driver's contract when the seat is occupied, plus the poaching
    break fee when the driver is under contract elsewhere.
    The new driver gets the contract length the signing manager
    picked: an integer 1–4 years.

    v0.2.1 (real F1, per Matthew's correction): the outgoing driver
    KEEPS their championship points and stays in the driver standings,
    and the points they scored FOR this team stay with the team
    (banked). A free agent who already has F1 points from an earlier
    stint this season KEEPS them when signed by a new team — only
    their per-team tally restarts at 0, so the new team's total is
    never inflated by points scored elsewhere. An F2 driver starts
    at 0: their F2 championship points must not carry into F1.
    """
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if career.get("phase") == "winter_break":
        return False, "Winter break: sign drivers with offers, not directly."
    if seat not in (1, 2):
        return False, "Seat must be 1 or 2."
    try:
        contract_years = int(contract_years)
    except (TypeError, ValueError):
        return False, "Contract length must be a whole number of years (1–4)."
    if not 1 <= contract_years <= 4:
        return False, "Contract length must be 1–4 years."
    d = get_driver(career, driver_id)
    if not d or d["status"] not in ("free", "f2", "f1", "tr"):
        return False, "That driver is not available to sign."
    # v0.7.3: mid-season, an F2 driver can ONLY join an F1 team as
    # Test & Reserve — they keep racing F2, and a main seat only
    # opens to them once the F2 season is over (the winter break).
    # This covers a plain F2 driver and a T&R driver still racing
    # in F2 (f2_tr). The winter break goes through offers instead
    # (sign_driver_wb), where main seats are allowed.
    if (d["status"] == "f2" or d.get("f2_tr")) \
            and career.get("phase") != "winter_break":
        return False, (f"{d['name']} is still racing in F2 — they can "
                       f"only join as Test & Reserve until the F2 "
                       f"season ends (main seats open in the winter "
                       f"break).")
    # v0.7.1: an ill driver is recovering, not available to sign —
    # their seat is being kept for them at their own team.
    if d.get("ill_until_round"):
        return False, (f"{d['name']} is {d.get('ill_label') or 'ill'} and "
                       f"cannot be signed while they recover.")
    if d.get("status") in ("f1", "tr") and d.get("team_id") == team["id"]:
        return False, "That driver already races for your team."
    slot = "driver1_id" if seat == 1 else "driver2_id"
    current = get_driver(career, team[slot]) if team[slot] else None
    if current is not None and junior_lock_active(career, current):
        return False, _junior_lock_refusal(career, team, current)
    quote = sign_cost(career, team_id, driver_id, ("seat", seat))
    if quote is None:
        return False, "That signing is not possible."
    cost = quote["total"]
    if cost > team["money"]:
        return False, f"Need ${cost:.2f}M to sign {d['name']}."
    # v0.8.0: poaching needs a secret meeting first — an agreed
    # meeting for this team, driver and seat. The meeting's bribe is
    # paid on signing, on top of the poaching costs.
    meeting = None
    bribe = 0.0
    if is_poach(career, team_id, d):
        meeting = agreed_meeting(career, team_id, driver_id, ("seat", seat))
        if meeting is None:
            return False, (f"You need a secret meeting with {d['name']} "
                           f"before you can sign them — request one from "
                           f"the Driver Market.")
        bribe = float(meeting.get("bribe") or 0.0)
        if cost + bribe > team["money"]:
            return False, (f"Need ${cost + bribe:.2f}M to sign {d['name']} "
                           f"(${cost:.2f}M fees + ${bribe:.2f}M bribe).")
    # The losing team: the driver's current team (a main/T&R poach)
    # or their academy team (an academy poach — _sign_driver_common
    # clears the academy link, so it is captured here).
    academy_team = None
    if d.get("academy_team_id") and d["academy_team_id"] != team["id"]:
        academy_team = get_team(career, d["academy_team_id"])
    # Poaching: the driver leaves their current team first (their
    # points scored FOR that team stay there, banked — real F1).
    source_team = None
    if d.get("status") in ("f1", "tr") and d.get("team_id"):
        source_team = get_team(career, d["team_id"])
        if source_team is not None:
            if source_team["driver1_id"] == d["id"]:
                source_team["driver1_id"] = None
            if source_team["driver2_id"] == d["id"]:
                source_team["driver2_id"] = None
            _release_driver(career, d, source_team)
            _recompute_team_points(career, source_team)
            log_transfer(career, 
                f"{d['name']} left {source_team['name']} (poached by {team['name']})")
    if academy_team is not None:
        log_transfer(career, 
            f"{d['name']} left {academy_team['name']}'s academy "
            f"(poached by {team['name']})")
    team["money"] -= cost
    if current:
        # v1.0.2: a bot breaking a driver's contract to sign a
        # replacement is a drop — remember it (no rehire loop).
        if team.get("is_ai") or not team.get("owner_player_id"):
            record_bot_drop(career, team, current)
        _release_driver(career, current, team)
        current["status"] = "free"
        log_transfer(career, 
            f"{current['name']} left {team['name']} (contract broken)")
    _sign_driver_common(career, team, d, contract_years)
    d["status"] = "f1"
    d["team_id"] = team["id"]
    team[slot] = d["id"]
    # Team points are the current drivers' per-team points plus any
    # points banked from drivers who scored for this team and have
    # since left (apply_race_results does the same after a race).
    _recompute_team_points(career, team)
    log_transfer(career, f"{d['name']} signed for {team['name']}")
    # v0.6: a WANTED signing pays the parent's reward to the junior team.
    _pay_wanted_reward(career, team, d)
    # v0.8.0: the agreed meeting is consumed, the bribe is paid, and
    # the losing team is notified in three places — the Transfers
    # feed (above), a Media entry, and a notice in their Drivers tab.
    if meeting is not None:
        career["meetings"] = [m for m in career.get("meetings") or []
                              if m is not meeting]
        if bribe > 0:
            team["money"] = round(team["money"] - bribe, 2)
        losing_team = source_team or academy_team
        if losing_team is not None:
            add_media_entry(
                career,
                f"{d['name']} has left {losing_team['name']} for "
                f"{team['name']} — a secret meeting sealed the move.",
                "transfer")
            add_team_notice(
                career, losing_team["id"],
                f"{d['name']} left your team for {team['name']}.")
    if cost > 0 or bribe > 0:
        extra = (f" + ${bribe:.2f}M bribe" if bribe > 0 else "")
        return True, (f"{d['name']} signed for {team['name']} ✓ "
                      f"(Seat {seat}, {contract_years}-year contract) "
                      f"— ${cost:.2f}M break fee{extra}")
    return True, (f"{d['name']} signed for {team['name']} ✓ "
                  f"(Seat {seat}, {contract_years}-year contract) — Free")


def sign_tr_driver(career, team_id, driver_id, contract_years=2):
    """v0.4: sign a driver as a Test & Reserve driver for a team.
    The driver may come from free agency, F2, or another team
    (poaching — with the break fee). v0.4.2: there is NO hard cap
    any more — a team may sign any number of T&R drivers, but every
    driver beyond the first 2 costs an exponential fine per race
    ($0.5M for the 3rd, $1.5M/race for 3rd+4th — see
    tr_fine_per_race). The fine is shown in the market before
    signing. T&R drivers are paid their FULL salary (salary/12
    after each race) even though they do not race, and each adds
    +25% to research gained. During the winter break, T&R signings
    go through the offer system instead."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if career.get("phase") == "winter_break":
        return False, "Winter break: sign drivers with offers, not directly."
    try:
        contract_years = int(contract_years)
    except (TypeError, ValueError):
        return False, "Contract length must be a whole number of years (1–4)."
    if not 1 <= contract_years <= 4:
        return False, "Contract length must be 1–4 years."
    d = get_driver(career, driver_id)
    if not d or d["status"] not in ("free", "f2", "f1", "tr"):
        return False, "That driver is not available to sign."
    # v0.7.1: an ill driver is recovering, not available to sign —
    # their seat is being kept for them at their own team.
    if d.get("ill_until_round"):
        return False, (f"{d['name']} is {d.get('ill_label') or 'ill'} and "
                       f"cannot be signed while they recover.")
    if d.get("status") in ("f1", "tr") and d.get("team_id") == team["id"]:
        return False, "That driver already races for your team."
    quote = sign_cost(career, team_id, driver_id, ("tr", None))
    if quote is None:
        return False, "That signing is not possible."
    cost = quote["total"]
    if cost > team["money"]:
        return False, f"Need ${cost:.2f}M to sign {d['name']}."
    # v0.8.0: poaching needs a secret meeting first — an agreed
    # meeting for this team, driver and the T&R slot (this is also
    # the mutual-exclusion gate: an academy junior of another team
    # cannot be signed as T&R without a meeting). The meeting's
    # bribe is paid on signing, on top of the poaching costs.
    meeting = None
    bribe = 0.0
    if is_poach(career, team_id, d):
        meeting = agreed_meeting(career, team_id, driver_id, ("tr", None))
        if meeting is None:
            return False, (f"You need a secret meeting with {d['name']} "
                           f"before you can sign them — request one from "
                           f"the Driver Market.")
        bribe = float(meeting.get("bribe") or 0.0)
        if cost + bribe > team["money"]:
            return False, (f"Need ${cost + bribe:.2f}M to sign {d['name']} "
                           f"(${cost:.2f}M fees + ${bribe:.2f}M bribe).")
    # The losing team: the driver's current team (a main/T&R poach)
    # or their academy team (an academy poach — _sign_driver_common
    # clears the academy link, so it is captured here).
    academy_team = None
    if d.get("academy_team_id") and d["academy_team_id"] != team["id"]:
        academy_team = get_team(career, d["academy_team_id"])
    source_team = None
    if d.get("status") in ("f1", "tr") and d.get("team_id"):
        source_team = get_team(career, d["team_id"])
        if source_team is not None:
            if source_team["driver1_id"] == d["id"]:
                source_team["driver1_id"] = None
            if source_team["driver2_id"] == d["id"]:
                source_team["driver2_id"] = None
            _release_driver(career, d, source_team)
            _recompute_team_points(career, source_team)
            log_transfer(career, 
                f"{d['name']} left {source_team['name']} (poached by {team['name']})")
    if academy_team is not None:
        log_transfer(career, 
            f"{d['name']} left {academy_team['name']}'s academy "
            f"(poached by {team['name']})")
    team["money"] -= cost
    _sign_driver_common(career, team, d, contract_years, as_tr=True)
    d["status"] = "tr"
    d["team_id"] = team["id"]
    log_transfer(career, 
        f"{d['name']} signed for {team['name']} as Test & Reserve")
    # v0.6: a WANTED signing pays the parent's reward to the junior team.
    _pay_wanted_reward(career, team, d)
    # v0.8.0: the agreed meeting is consumed, the bribe is paid, and
    # the losing team is notified in three places — the Transfers
    # feed (above), a Media entry, and a notice in their Drivers tab.
    if meeting is not None:
        career["meetings"] = [m for m in career.get("meetings") or []
                              if m is not meeting]
        if bribe > 0:
            team["money"] = round(team["money"] - bribe, 2)
        losing_team = source_team or academy_team
        if losing_team is not None:
            add_media_entry(
                career,
                f"{d['name']} has left {losing_team['name']} for "
                f"{team['name']} — a secret meeting sealed the move.",
                "transfer")
            add_team_notice(
                career, losing_team["id"],
                f"{d['name']} left your team for {team['name']}.")
    if cost > 0 or bribe > 0:
        extra = (f" + ${bribe:.2f}M bribe" if bribe > 0 else "")
        return True, (f"{d['name']} signed for {team['name']} as Test & Reserve ✓ "
                      f"({contract_years}-year contract) — ${cost:.2f}M break fee{extra}")
    return True, (f"{d['name']} signed for {team['name']} as Test & Reserve ✓ "
                  f"({contract_years}-year contract) — Free")


# ---------------------------------------------------------------------------
# v0.8.0: driver happiness + loyalty, activities, bribes, secret
# meetings, media rumours (Matthew's locked answers, 2026-11-25).
# Happiness and loyalty are floats 1.0-5.0 per (driver, team)
# relation (rules.happiness_level: 1 very unhappy .. 5 very happy).
# They are HIDDEN — never in the public broadcast, never in the
# Driver Market; a team's own drivers carry their current values
# in the private my_team message only (server.py).
# ---------------------------------------------------------------------------

# v0.8.0: a secret meeting costs $0.5M to set up, deducted when
# requested (whether the driver accepts or declines).
MEETING_COST = 0.5
# v0.8.0: the leak chance on any meeting (accepted or declined).
MEETING_LEAK_CHANCE = 0.15
# v0.8.0: the leak's costs — the approaching team's hidden rep
# drops 2.0, the driver's hidden rep drops 0.1, the leaking
# driver's happiness/loyalty with their current team drop 0.5 each,
# and the OTHER driver's loyalty to that team rises 0.3.
MEETING_LEAK_TEAM_REP_LOSS = 2.0
MEETING_LEAK_DRIVER_REP_LOSS = 0.1
MEETING_LEAK_HAPPINESS_DROP = 0.5
MEETING_LEAK_LOYALTY_DROP = 0.5
MEETING_LEAK_OTHER_LOYALTY_GAIN = 0.3
# v0.8.0: re-signing declines — an unhappy driver turns down their
# own team's re-signing offer 70% of the time, a very unhappy one
# 90% (re-signing only; seat swaps are the team's call).
RESIGN_DECLINE_UNHAPPY = 0.70
RESIGN_DECLINE_VERY_UNHAPPY = 0.90
# v0.8.0: a happy driver messages their manager after a race with
# a 15% chance per race (at most 2 messages per team per race).
DRIVER_MESSAGE_CHANCE = 0.15
# v0.8.1: the share of media rumours that are plausible-but-wrong
# speculation instead of grounded truth (about 1 in 4). The
# speculation is always close to reality — an unhappy or
# out-of-contract driver linked to a plausible destination — never
# a claim that contradicts the state.
MEDIA_SPECULATION_CHANCE = 0.25
# v0.8.1: activity decline chances — an unhappy driver turns down
# an activity 60% of the time, a very unhappy one 85%. Neutral and
# above always accept (unless ill). A declined activity costs
# nothing.
ACTIVITY_DECLINE_UNHAPPY = 0.60
ACTIVITY_DECLINE_VERY_UNHAPPY = 0.85
# v0.8.5: the manager assistant costs $0.2M per race while it is on
# for a human-owned team (charged after each race completed).
ASSISTANT_COST_PER_RACE = 0.2
# v0.8.0: loyalty growth per race — +0.04 base, x2 when happy,
# x3 when very happy.
LOYALTY_GROWTH_PER_RACE = 0.04
# v0.8.0: long T&R benching — happiness starts eroding after 12
# races benched (-0.02/race), faster after 24 races (-0.05/race,
# about two seasons).
TR_BENCH_EROSION_START = 12
TR_BENCH_EROSION_FAST = 24
TR_BENCH_EROSION_SLOW = 0.02
TR_BENCH_EROSION_FAST_RATE = 0.05

# v0.8.0: the activities a manager can do with an at-least-happy
# driver (level >= 4) — one per driver per round. Realistic F1-team
# activities, each with a money cost and a happiness/loyalty effect.
# (Max's design, correctable by Matthew.)
ACTIVITIES = [
    {"id": "simulator", "name": "Simulator session", "cost": 0.3,
     "happiness": 0.15, "loyalty": 0.05},
    {"id": "team_dinner", "name": "Team dinner", "cost": 0.2,
     "happiness": 0.15, "loyalty": 0.10},
    {"id": "media_day", "name": "Media day together", "cost": 0.1,
     "happiness": 0.10, "loyalty": 0.05},
    {"id": "fitness_camp", "name": "Fitness camp", "cost": 0.4,
     "happiness": 0.10, "loyalty": 0.10},
    {"id": "factory_tour", "name": "Factory tour with the engineers",
     "cost": 0.2, "happiness": 0.15, "loyalty": 0.05},
    {"id": "sponsor_event", "name": "Sponsor event", "cost": 0.1,
     "happiness": 0.05, "loyalty": 0.10},
    {"id": "karting", "name": "Karting day", "cost": 0.3,
     "happiness": 0.20, "loyalty": 0.05},
    {"id": "charity", "name": "Charity visit", "cost": 0.2,
     "happiness": 0.15, "loyalty": 0.10},
    {"id": "principal_chat", "name": "One-on-one with the team principal",
     "cost": 0.1, "happiness": 0.20, "loyalty": 0.15},
    {"id": "home_gp", "name": "Home Grand Prix hospitality", "cost": 0.5,
     "happiness": 0.25, "loyalty": 0.15},
    {"id": "esports", "name": "Esports / sim-racing night", "cost": 0.1,
     "happiness": 0.10, "loyalty": 0.05},
    {"id": "altitude_camp", "name": "Altitude training camp", "cost": 0.6,
     "happiness": 0.15, "loyalty": 0.20},
    {"id": "photoshoot", "name": "Team photoshoot", "cost": 0.2,
     "happiness": 0.10, "loyalty": 0.05},
    {"id": "golf", "name": "Golf day", "cost": 0.3,
     "happiness": 0.15, "loyalty": 0.10},
]

# v0.8.0: happy-driver messages to their own manager (shown at
# the top of the dashboard and in the Drivers tab, own team only).
DRIVER_MESSAGES = [
    "Really enjoying my time with the team — the atmosphere in the garage is brilliant.",
    "I love working with this group. The car is coming to me more every weekend.",
    "The team has been fantastic with me. I want to repay them on track.",
    "I feel at home here. Let's keep pushing — there's more in this car.",
    "The support from the factory has been unreal. I'm proud to drive for this team.",
    "Every weekend I feel more part of this team. The belief is there.",
]

# v0.8.1: PlanetF1-style media rumour templates. {d} = driver,
# {t} = their team, {r} = a rival team with a REAL link (a vacancy
# or a plausible move — never random), {c} = circuit. EVERY rumour
# must trace to a verified real condition (see
# generate_media_rumours): an unhappy/happy driver, a contract that
# really is expiring, a seat that really is vacant, or recent form
# that really happened (scoreless / sliding / climbing / winning).
# The SPECULATION set is the only one that may be wrong — and only
# in the "linked with" sense: the driver really is unhappy or out
# of contract, and the rival really is a plausible destination. It
# never contradicts the state (never a championship leader to a
# backmarker, never a scoreless claim about a team that scored).
MEDIA_UNHAPPY_TEMPLATES = [
    "Tensions are said to be growing between {d} and {t} behind closed doors.",
    "{d} was spotted deep in conversation with {t}'s team principal after the race.",
    "All is not well at {t} — {d} cut a frustrated figure in the paddock.",
]
MEDIA_HAPPY_TEMPLATES = [
    "{d} has praised {t}: 'I love it here — the team feels like family.'",
    "{d} says {t} are 'the best group I have ever worked with'.",
]
MEDIA_SCORELESS_TEMPLATES = [
    "Questions are being asked at {t} after a run of weekends without points.",
]
MEDIA_PRESSURE_TEMPLATES = [
    "The pressure is mounting on {t} — the board wants results, and fast.",
]
MEDIA_CORNER_TEMPLATES = [
    "{t} have turned a corner — the garage is buzzing after their recent run.",
]
MEDIA_ON_THE_MOVE_TEMPLATES = [
    "{t} are the team on the move — rivals are starting to take notice.",
]
MEDIA_WINNER_TEMPLATES = [
    "{d} took the chequered flag at {c} for {t} — the garage is buzzing.",
]
MEDIA_CONTRACT_TEMPLATES = [
    "{d}'s deal with {t} runs out at the end of the season — {r} are among those watching.",
    "{d}'s deal with {t} runs out at the end of the season — rivals are keeping a close eye on the situation.",
]
MEDIA_VACANCY_TEMPLATES = [
    "{d} has been linked with {t}'s vacant seat.",
]
MEDIA_SPECULATION_TEMPLATES = [
    "{d} has been linked with a shock move to {r} — though {t} insist they are going nowhere.",
    "Paddock whispers: {r} have asked about {d}'s availability at {t}.",
    "{d} is understood to be unsettled at {t} — {r} are said to be monitoring the situation.",
]


def happiness_with(d, team_id):
    """v0.8.0: a driver's stored happiness (1.0-5.0) with one team —
    3.0 (neutral) when there is no relation with that team."""
    if not d or not team_id:
        return 3.0
    return float((d.get("happiness_by_team") or {}).get(team_id, 3.0))


def loyalty_with(d, team_id):
    """v0.8.0: a driver's stored loyalty (1.0-5.0) with one team —
    3.0 (medium) when there is no relation with that team."""
    if not d or not team_id:
        return 3.0
    return float((d.get("loyalty_by_team") or {}).get(team_id, 3.0))


def _bump_relation(d, team_id, dh, dl):
    """v0.8.0: move a driver's happiness/loyalty with one team by
    the deltas, clamped to [1.0, 5.0]. The stored relation moves;
    when this is the driver's current team, the current value moves
    too."""
    hb = d.setdefault("happiness_by_team", {})
    lb = d.setdefault("loyalty_by_team", {})
    cur_h = float(hb.get(team_id, d.get("happiness", 3.0)))
    cur_l = float(lb.get(team_id, d.get("loyalty", 3.0)))
    new_h = max(1.0, min(5.0, cur_h + dh))
    new_l = max(1.0, min(5.0, cur_l + dl))
    hb[team_id] = round(new_h, 2)
    lb[team_id] = round(new_l, 2)
    if d.get("team_id") == team_id or d.get("academy_team_id") == team_id:
        d["happiness"] = round(new_h, 2)
        d["loyalty"] = round(new_l, 2)


def apply_signing_relation(career, d, team_id):
    """v0.8.0: set a driver's happiness/loyalty when they sign with
    a team. A team they have never been at: reset to neutral (3.0)
    with fresh loyalty (1.0 — they just arrived). A team they were
    at before: average the current happiness with the happiness
    from the last stint there (.5 rounds to nearest, halves up);
    loyalty the same way. Called from _sign_driver_common (every
    market / winter-break / auto-fill signing) and _attach_driver
    (junior promotions). Same-team moves never call it."""
    hb = d.setdefault("happiness_by_team", {})
    lb = d.setdefault("loyalty_by_team", {})
    if team_id in hb:
        cur_h = float(d.get("happiness", 3.0))
        cur_l = float(d.get("loyalty", 3.0))
        new_h = float(int((cur_h + float(hb[team_id])) / 2.0 + 0.5))
        new_l = float(int((cur_l + float(lb.get(team_id, 3.0))) / 2.0 + 0.5))
    else:
        new_h, new_l = 3.0, 1.0
    d["happiness"] = new_h
    d["loyalty"] = new_l
    hb[team_id] = new_h
    lb[team_id] = new_l
    # A fresh relation starts with no tuning streak / bench time.
    d["tuning_against_streak"] = 0
    d["tr_bench_races"] = 0


def is_poach(career, team_id, d):
    """v0.8.0: True when signing this driver means taking them from
    another team — a main/T&R driver under contract elsewhere, or
    an academy junior of another team. Your own academy junior,
    free agents and F2 drivers are NOT poaches."""
    if d.get("status") in ("f1", "tr") and d.get("team_id") \
            and d["team_id"] != team_id:
        return True
    if d.get("academy_team_id") and d["academy_team_id"] != team_id:
        return True
    return False


def bribe_want_for(career, offering_team_id, d):
    """v0.8.0: the bribe ($M) this driver wants from the offering
    team (rules.bribe_want). For a poach it is based on the
    happiness/loyalty with the driver's CURRENT team (or academy
    team); for a free agent / own academy junior, on the relation
    with the offering team."""
    if d.get("status") in ("f1", "tr") and d.get("team_id") \
            and d["team_id"] != offering_team_id:
        rel = d["team_id"]
    elif d.get("academy_team_id") \
            and d["academy_team_id"] != offering_team_id:
        rel = d["academy_team_id"]
    else:
        rel = offering_team_id
    return rules_mod.bribe_want(happiness_with(d, rel),
                                loyalty_with(d, rel))


def agreed_meeting(career, team_id, driver_id, target):
    """v0.8.0: the team's AGREED meeting with this driver for this
    target (("seat", 1|2) or ("tr", None)), or None. A meeting for
    Seat 1 does not cover Seat 2 — the driver agreed to a seat."""
    for m in career.get("meetings") or []:
        if m.get("requester_team_id") != team_id:
            continue
        if m.get("driver_id") != driver_id:
            continue
        if m.get("target") != target[0]:
            continue
        if target[0] == "seat" and m.get("seat") != target[1]:
            continue
        return m
    return None


def meeting_cooldown_left(career, team_id, driver_id):
    """v0.8.0: rounds left before this team may try this driver
    again after a declined meeting (0 = free to try)."""
    return int((career.get("meeting_cooldowns") or {}).get(
        f"{team_id}:{driver_id}", 0))


def tick_meeting_cooldowns(career):
    """v0.8.0: one round passes — every meeting cooldown ticks
    down by 1 (winter-break rounds count as rounds). v0.9.7 item
    3c: driver meeting-request cooldowns tick with them."""
    cds = career.get("meeting_cooldowns") or {}
    for key in list(cds):
        cds[key] = int(cds[key]) - 1
        if cds[key] <= 0:
            del cds[key]
    dcds = career.get("driver_meeting_cooldowns") or {}
    for key in list(dcds):
        dcds[key] = int(dcds[key]) - 1
        if dcds[key] <= 0:
            del dcds[key]


def meeting_accept_probability(career, team, d, target, bribe=0.0):
    """v0.8.0: the driver's chance of accepting a secret meeting
    (and the move it leads to). Base 0.5, then:
      happiness with their current team: very unhappy +0.30,
        unhappy +0.20, neutral +0.05, happy -0.20, very happy -0.30
      competitiveness: the approaching team's constructors' place
        vs the current team's, +0.05 per place better (cap +0.25),
        -0.05 per place worse (cap -0.25); a star (rep >= 4) will
        not join a bottom-3 team (-0.15)
      seat: a main seat +0.15, a T&R slot -0.15 (drivers always
        prefer a main seat over a T&R role)
      loyalty with their current team: -0.08 per point above 3,
        +0.08 per point below 3
      team reputation: (approaching rep - current rep) x 0.002,
        clamped to +/-0.10
      bribe: if the driver is happy and the bribe is below their
        want, the chance halves (a happy driver without a bribe is
        much harder to lure); at or above the want, no penalty.
    Clamped to [0.02, 0.98]. A happy driver approached by an
    ADJACENT team refuses outright before this roll — see
    request_meeting."""
    rel_team_id = d.get("team_id") or d.get("academy_team_id")
    cur_team = get_team(career, rel_team_id) if rel_team_id else None
    hap = happiness_with(d, rel_team_id)
    loy = loyalty_with(d, rel_team_id)
    lvl = rules_mod.happiness_level(hap)
    p = 0.5
    p += {1: 0.30, 2: 0.20, 3: 0.05, 4: -0.20, 5: -0.30}[lvl]
    if cur_team is not None:
        cur_pos = constructor_pos(career, cur_team["id"])
        app_pos = constructor_pos(career, team["id"])
        p += max(-0.25, min(0.25, 0.05 * (cur_pos - app_pos)))
        if d.get("rep", 2.5) >= 4.0 and app_pos >= len(career["teams"]) - 2:
            p -= 0.15
    p += 0.15 if target[0] == "seat" else -0.15
    p += -0.08 * (loy - 3.0)
    if cur_team is not None:
        p += max(-0.10, min(0.10,
                            (team_rep_of(team) - team_rep_of(cur_team)) * 0.002))
    want = bribe_want_for(career, team["id"], d)
    if lvl >= 4 and want > 0 and (bribe or 0.0) < want:
        p *= 0.5
    return max(0.02, min(0.98, p))


def _meeting_leak(career, team, d, rel_team_id):
    """v0.8.0: a secret meeting leaked — a Media entry, reputation
    loss for the approaching team (-2.0) and the driver (-0.1 rep),
    the leaking driver's happiness/loyalty with their current team
    drop 0.5 each, the OTHER driver's loyalty to that team rises
    0.3, and a BOT current team shifts its tuning in favour of the
    other driver automatically (a human team sees the leak in Media
    and sets tuning themselves)."""
    cur_team = get_team(career, rel_team_id) if rel_team_id else None
    cur_name = cur_team["name"] if cur_team else "their team"
    add_media_entry(
        career,
        f"LEAKED: {team['name']} held a secret meeting with {d['name']} "
        f"({cur_name}) — the paddock is talking.", "leak")
    adjust_team_rep(team, -MEETING_LEAK_TEAM_REP_LOSS)
    race_mod.adjust_driver_rep(d, -MEETING_LEAK_DRIVER_REP_LOSS)
    if cur_team is None:
        return
    _bump_relation(d, rel_team_id, -MEETING_LEAK_HAPPINESS_DROP,
                   -MEETING_LEAK_LOYALTY_DROP)
    mains = [x for x in team_drivers(career, cur_team)
             if x and x["id"] != d["id"]]
    if not mains:
        return
    other = mains[0]
    _bump_relation(other, rel_team_id, 0.0, MEETING_LEAK_OTHER_LOYALTY_GAIN)
    if cur_team.get("is_ai"):
        cur = int(cur_team.get("tuning") or 0)
        if other["id"] == cur_team.get("driver1_id"):
            cur_team["tuning"] = min(3, cur + 1)
        elif other["id"] == cur_team.get("driver2_id"):
            cur_team["tuning"] = max(-3, cur - 1)


def request_meeting(career, team_id, driver_id, target, bribe=0.0, rng=None):
    """v0.8.0: request a secret meeting with a driver under contract
    (or in an academy) with another team, BEFORE poaching them.
    Costs $0.5M to set up, deducted when requested. The driver
    accepts or declines on RNG (see meeting_accept_probability). A
    happy driver approached by an ADJACENT team (immediately above
    or below in the constructors' standings) refuses outright — no
    meeting, no charge. Any meeting (either outcome) may leak (15%):
    a Media entry + reputation loss + the current-team reaction
    (see _meeting_leak). A failed meeting means a 1-5 round
    cooldown before that team may try that driver again (happier /
    more loyal -> longer). An agreed meeting is stored until the
    signing consumes it (or the season ends)."""
    rng = rng or random
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    # v0.8.0: meetings are allowed in the winter break too — the
    # break is the only window where an academy junior can be
    # poached (main/T&R drivers under contract cannot be offered
    # at all), so the meeting that gates the poach must be
    # requestable there. A meeting agreed in the break is consumed
    # by the signing, like any other.
    d = get_driver(career, driver_id)
    if not d:
        return False, "No such driver."
    if not is_poach(career, team_id, d):
        return False, (f"{d['name']} is not under contract with another "
                       f"team — no meeting needed, just sign them.")
    if not (isinstance(target, (tuple, list)) and len(target) == 2):
        return False, "Pick a main seat or a T&R slot for the meeting."
    if target[0] == "seat":
        if target[1] not in (1, 2):
            return False, "A main-seat meeting needs seat 1 or 2."
    elif target[0] != "tr":
        return False, "A meeting must target a main seat or a T&R slot."
    left = meeting_cooldown_left(career, team_id, driver_id)
    if left > 0:
        return False, (f"{d['name']} is not taking your calls — try again "
                       f"in {left} round{'s' if left != 1 else ''}.")
    if agreed_meeting(career, team_id, driver_id, target):
        return False, (f"You already have an agreed meeting with "
                       f"{d['name']} — sign them.")
    try:
        bribe = float(bribe or 0.0)
    except (TypeError, ValueError):
        return False, "The bribe must be a number."
    if bribe < 0:
        return False, "The bribe cannot be negative."
    if bribe > team["money"]:
        return False, (f"Not enough money for a ${bribe:.2f}M bribe — "
                       f"you have ${team['money']:.2f}M.")
    rel_team_id = d.get("team_id") or d.get("academy_team_id")
    # A happy driver turns down an approach from a neighbouring team
    # outright — the meeting never takes place, so nothing is charged.
    if rel_team_id and rules_mod.happiness_level(
            happiness_with(d, rel_team_id)) >= 4:
        cur_pos = constructor_pos(career, rel_team_id)
        app_pos = constructor_pos(career, team_id)
        if abs(cur_pos - app_pos) == 1:
            cur_team = get_team(career, rel_team_id)
            return False, (f"{d['name']} is happy at "
                           f"{cur_team['name'] if cur_team else 'their team'} "
                           f"and will not even take a meeting with a "
                           f"neighbouring team.")
    if team["money"] < MEETING_COST:
        return False, (f"Not enough money for a secret meeting — it costs "
                       f"${MEETING_COST:.2f}M.")
    team["money"] = round(team["money"] - MEETING_COST, 2)
    # v0.9.6 item 4: winter-break meeting-setup spends are ledgered
    # per team (mirroring wb_approach_paid) so the round's full
    # market spend stays accountable — bot poaches pay this inside
    # end_of_season's break opening.
    if career.get("phase") == "winter_break":
        ledger = career.setdefault("wb_meeting_paid", {})
        ledger[team_id] = round(float(ledger.get(team_id, 0.0))
                                + MEETING_COST, 2)
    p = meeting_accept_probability(career, team, d, target, bribe)
    if rng.random() < p:
        career.setdefault("meetings", []).append({
            "requester_team_id": team_id, "driver_id": driver_id,
            "target": target[0],
            "seat": target[1] if target[0] == "seat" else None,
            "bribe": round(bribe, 2),
            "year": career.get("year"), "round": career.get("round")})
        outcome = (f"{d['name']} agreed to the secret meeting ✓ — "
                   f"you can sign them now")
        if bribe > 0:
            outcome += (f" (a ${bribe:.2f}M bribe will be paid on "
                        f"signing)")
    else:
        hap = happiness_with(d, rel_team_id)
        loy = loyalty_with(d, rel_team_id)
        wait = 1 + int(round(2.0 * (hap - 1.0) / 4.0
                             + 2.0 * (loy - 1.0) / 4.0))
        wait = max(1, min(5, wait))
        # v0.9.5 item 6: a failed winter-break meeting setup means
        # waiting 3 rounds before approaching that driver again.
        if career.get("phase") == "winter_break":
            wait = 3
        career.setdefault("meeting_cooldowns", {})[
            f"{team_id}:{driver_id}"] = wait
        outcome = (f"{d['name']} turned the meeting down — you cannot "
                   f"try them again for {wait} "
                   f"round{'s' if wait != 1 else ''}.")
    if rng.random() < MEETING_LEAK_CHANCE:
        _meeting_leak(career, team, d, rel_team_id)
        outcome += " (The meeting leaked — the paddock is talking.)"
    return True, outcome


def _activity_round_key(career):
    """v0.8.0: the round key for the one-activity-per-driver-per-round
    limit — a racing round is "2029R3", a winter-break round is
    "2029WB2" (so the break's three rounds each allow an activity)."""
    if career.get("phase") == "winter_break":
        return f"{career.get('year')}WB{career.get('wb_round', 1)}"
    return f"{career.get('year')}R{career.get('round', 1)}"


def do_activity(career, team_id, driver_id, activity_id, rng=None):
    """v0.8.1: do an activity with one of your drivers (main, T&R or
    academy) — at ANY happiness level. An unhappy driver turns it
    down 60% of the time, a very unhappy one 85%; neutral and above
    always accept (unless ill). v0.8.5: a declined activity costs
    nothing, but it DOES use up that driver's one-per-round slot —
    they cannot try the same activity, or a different one, until
    next round (the activity itself is NOT marked used for the
    season, so it can be tried again next round). One activity per
    driver per round, and the team must afford the cost. Raises that
    driver's happiness and loyalty with the team.
    v0.8.3: each activity may be used only once per season per team
    (tracked on team["activities_used"], reset at the season
    rollover); a winter-break use counts toward the outgoing
    season's set, which the rollover then wipes, so it never blocks
    the new season."""
    rng = rng or random
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    d = get_driver(career, driver_id)
    if not d:
        return False, "No such driver."
    if d.get("team_id") != team_id and d.get("academy_team_id") != team_id:
        return False, f"{d['name']} is not one of your drivers."
    act = next((a for a in ACTIVITIES if a["id"] == activity_id), None)
    if not act:
        return False, "No such activity."
    if d.get("ill_until_round"):
        return False, (f"{d['name']} is ill — no activities until "
                       f"they recover.")
    key = _activity_round_key(career)
    if d.get("activity_round") == key:
        return False, (f"You already did an activity with {d['name']} "
                       f"this round.")
    # v0.8.3: each activity may be used only ONCE per season per
    # team — using it marks it used for the whole team until the
    # next season (reset in start_next_season). A declined activity
    # never marks the activity used for the season, and the check
    # runs before any money is charged — but v0.8.5: it DOES use up
    # that driver's one-per-round slot (set below), so they cannot
    # retry this round.
    used = team.setdefault("activities_used", [])
    if activity_id in used:
        return False, (f"{act['name']} was already used this season — "
                       f"it is available again next season.")
    if act["cost"] > team["money"]:
        return False, (f"Not enough money — {act['name']} costs "
                       f"${act['cost']:.2f}M.")
    lvl = rules_mod.happiness_level(happiness_with(d, team_id))
    if lvl <= 1 and rng.random() < ACTIVITY_DECLINE_VERY_UNHAPPY:
        # v0.8.5: the decline uses up the driver's slot for this
        # round (same key as a success) — no charge, and the
        # activity is NOT marked used for the season.
        d["activity_round"] = key
        return False, (f"{d['name']} turned the activity down — they "
                       f"are very unhappy with the team right now. "
                       f"Try again next round.")
    if lvl == 2 and rng.random() < ACTIVITY_DECLINE_UNHAPPY:
        d["activity_round"] = key
        return False, (f"{d['name']} turned the activity down — they "
                       f"are unhappy with the team right now. "
                       f"Try again next round.")
    team["money"] = round(team["money"] - act["cost"], 2)
    _bump_relation(d, team_id, act["happiness"], act["loyalty"])
    d["activity_round"] = key
    # v0.8.3: mark the activity used for the team this season.
    if activity_id not in used:
        used.append(activity_id)
    return True, (f"{act['name']} with {d['name']} ✓ — they are happier "
                  f"({rules_mod.happiness_word(happiness_with(d, team_id))})")


def log_transfer(career, text):
    """v0.8.1: append one entry to the Driver transfers feed. Entries
    are structured dicts (not plain strings) so the UI can show when
    each one happened — a round label like "R8 2026", or "WB2 2026"
    for winter-break moves — and can style the driver/team names.
    Kept to the newest 100 (a season's real moves fit comfortably;
    the cap only trims multi-season spam)."""
    entries = career.setdefault("transfers", [])
    year = career.get("year")
    if career.get("phase") == "winter_break":
        label = f"WB{career.get('wb_round') or 1} {year}" if year else None
        rnd = career.get("round")
    else:
        label = f"R{career.get('round')} {year}" if year else None
        rnd = career.get("round")
    entries.append({"text": text, "year": year, "round": rnd,
                    "label": label})
    if len(entries) > 100:
        del entries[:len(entries) - 100]


def add_media_entry(career, text, kind="rumour"):
    """v0.8.0: append one entry to the Media & Rumours feed (newest
    last in storage, newest first in the UI). Kept to the newest 40."""
    entries = career.setdefault("media_rumours", [])
    entries.append({"text": text, "kind": kind,
                    "year": career.get("year"), "round": career.get("round")})
    if len(entries) > 40:
        del entries[:len(entries) - 40]


def add_announcement(career, text, kind="news"):
    """v1.0.2: append one FIA Announcement for the current round
    (the dashboard's FIA section: current round on the left with a
    red "!", the previous 6 on the right, View All for the season).
    Kinds: calendar vote result, sickness/injury, reg adaptation
    opening, championship clinched, team joining/leaving. NOT
    retirements or secret-meeting leaks (those stay in Media).
    Winter-break announcements are labelled "Winter break" and
    belong to the season about to start (the list clears at the
    season rollover in end_of_season)."""
    entries = career.setdefault("fia_announcements", [])
    if career.get("phase") == "winter_break":
        rnd, label = 0, "Winter break"
    else:
        rnd = career.get("round") or 1
        label = f"Round {rnd}"
    entries.append({"round": rnd, "label": label, "text": text,
                    "kind": kind, "year": career.get("year")})


TEAM_NOTICES_KEPT = 5  # v1.0.0 item 5: latest 5 notices per team


def add_team_notice(career, team_id, text):
    """v0.8.0: a notice for one team's Drivers tab (the losing team
    after a poach). v1.0.0 item 5: only the latest 5 notices per
    team are kept, like driver messages."""
    notes = career.setdefault("team_notices", [])
    notes.append({"team_id": team_id, "text": text,
                  "year": career.get("year"), "round": career.get("round")})
    mine = [n for n in notes if n.get("team_id") == team_id]
    if len(mine) > TEAM_NOTICES_KEPT:
        drop = mine[:len(mine) - TEAM_NOTICES_KEPT]
        career["team_notices"] = [n for n in notes if n not in drop]


def _constructors_positions_by_round(career):
    """v0.8.0: per-round constructors' positions, derived from
    race_history — for each race entry (in order), the cumulative
    team points within that season, ranked (points desc, team name
    for stability). Returns one {team_id: pos} dict per race, in
    chronological order. Short history = short list (the trend uses
    whatever is available)."""
    series = []
    cum = {}
    cur_year = None
    for entry in career.get("race_history") or []:
        year = entry.get("year")
        if year != cur_year:
            cur_year = year
            cum = {}
        for row in entry.get("race") or []:
            tid = row.get("team_id")
            if not tid:
                continue
            cum[tid] = cum.get(tid, 0) + (row.get("points") or 0)
        ranked = sorted(career["teams"],
                        key=lambda t: (-cum.get(t["id"], 0), t["name"]))
        series.append({t["id"]: i + 1 for i, t in enumerate(ranked)})
    return series


def _teammate_gap_12(career, d, team):
    """v0.8.0: (points_gap, finish_gap) for a main driver vs their
    teammate over the last 12 races — positive means the driver is
    BEHIND (teammate scored more / finished better on average).
    From race_history: per-round points and finish positions by
    driver id. The teammate is the driver's CURRENT teammate (their
    points over the window count wherever they raced them)."""
    entries = (career.get("race_history") or [])[-12:]
    if not entries:
        return (0, 0.0)
    mate_id = team["driver2_id"] if team.get("driver1_id") == d["id"] \
        else team.get("driver1_id")
    if not mate_id:
        return (0, 0.0)
    my_pts = mate_pts = 0
    my_fin = mate_fin = 0
    my_n = mate_n = 0
    for entry in entries:
        for row in entry.get("race") or []:
            if row.get("driver_id") == d["id"]:
                my_pts += row.get("points") or 0
                if isinstance(row.get("pos"), int):
                    my_fin += row["pos"]
                    my_n += 1
            elif row.get("driver_id") == mate_id:
                mate_pts += row.get("points") or 0
                if isinstance(row.get("pos"), int):
                    mate_fin += row["pos"]
                    mate_n += 1
    finish_gap = 0.0
    if my_n and mate_n:
        finish_gap = (my_fin / my_n) - (mate_fin / mate_n)
    return (mate_pts - my_pts, finish_gap)


def _season_positions_by_round(career):
    """v0.8.1: per-round constructors' positions for the CURRENT
    season only (like _constructors_positions_by_round, but a new
    season restarts the list instead of continuing it) — for the
    media rumours' recent-form checks."""
    year = career.get("year")
    series = []
    cum = {}
    for entry in career.get("race_history") or []:
        if entry.get("year") != year:
            continue
        for row in entry.get("race") or []:
            tid = row.get("team_id")
            if not tid:
                continue
            cum[tid] = cum.get(tid, 0) + (row.get("points") or 0)
        ranked = sorted(career["teams"],
                        key=lambda t: (-cum.get(t["id"], 0), t["name"]))
        series.append({t["id"]: i + 1 for i, t in enumerate(ranked)})
    return series


def _team_points_last_n(career, team_id, n):
    """v0.8.1: points a team scored in the last n races of the
    current season (0 if fewer than n races have been run)."""
    total = 0
    count = 0
    for entry in reversed(career.get("race_history") or []):
        if entry.get("year") != career.get("year"):
            break
        for row in entry.get("race") or []:
            if row.get("team_id") == team_id:
                total += row.get("points") or 0
        count += 1
        if count >= n:
            break
    return total


def _team_wins_last_n(career, team_id, n):
    """v0.8.1: race wins for a team in the last n races of the
    current season."""
    wins = 0
    count = 0
    for entry in reversed(career.get("race_history") or []):
        if entry.get("year") != career.get("year"):
            break
        for row in entry.get("race") or []:
            if row.get("team_id") == team_id and row.get("pos") == 1:
                wins += 1
        count += 1
        if count >= n:
            break
    return wins


def _plausible_rival(career, d):
    """v0.8.1: a team it is PLAUSIBLE for driver d to move to — a
    team with a genuinely vacant main seat first, else a team in the
    frontrunner band (top 4) or within 3 constructors' positions of
    d's team. A championship leader's team is P1, so their rivals
    are P1–P4 only — never a backmarker. Returns the team or None."""
    teams = career["teams"]
    own = get_team(career, d.get("team_id"))
    own_pos = constructor_pos(career, d.get("team_id")) if own else None
    cands = []
    for t in teams:
        if not own or t["id"] == own["id"]:
            continue
        pos = constructor_pos(career, t["id"])
        vacant = not t.get("driver1_id") or not t.get("driver2_id")
        if vacant or pos <= 4 or (own_pos is not None
                                 and abs(pos - own_pos) <= 3):
            cands.append((0 if vacant else 1, abs(pos - (own_pos or pos)),
                          t))
    if not cands:
        return None
    cands.sort(key=lambda c: (c[0], c[1], c[2]["name"]))
    return cands[0][2]


def generate_media_rumours(career, rng=None):
    """v0.8.1: two PlanetF1-style rumours after every race — every
    one traces to a verified real condition in the game state (the
    v0.8.0 random pairing is gone). Grounded sources: an unhappy
    driver (tension), a happy driver (praise), a contract that really
    expires at season end, a seat that really is vacant, and recent
    form that really happened — scoreless in the last 3 races,
    dropped 2+ places in the last 4, climbed 2+ places, won 2+ of
    the last 3, or won the race just run. About 1 in 4 rumours is
    plausible-but-wrong speculation instead: a driver who really is
    unhappy or out of contract, linked to a team that really is a
    plausible destination (a vacancy or a team in range) — the move
    itself has not happened and may never happen, but it is close to
    reality. Never a championship leader to a backmarker, never a
    scoreless/struggling claim about a team that scored or climbed."""
    rng = rng or random
    drivers = [d for d in career["drivers"]
               if d.get("status") in ("f1", "tr") and d.get("team_id")]
    teams = career["teams"]
    if not drivers or not teams:
        return

    def _team_name(tid):
        t = get_team(career, tid)
        return t["name"] if t else "a rival team"

    def _fmt(tmpl, d=None, t=None, r=None, c=None):
        return tmpl.format(d=d["name"] if d else "",
                           t=t["name"] if t else "",
                           r=r["name"] if r else "",
                           c=c or "")

    grounded = []       # (text, kind)
    speculative = []    # (text, kind) — plausible but not real
    unhappy = [d for d in drivers
               if rules_mod.happiness_level(
                   happiness_with(d, d.get("team_id"))) <= 2]
    happy = [d for d in drivers
             if rules_mod.happiness_level(
                 happiness_with(d, d.get("team_id"))) >= 4]
    for d in unhappy:
        grounded.append((_fmt(rng.choice(MEDIA_UNHAPPY_TEMPLATES),
                              d=d, t=get_team(career, d["team_id"])),
                         "unhappy"))
        rival = _plausible_rival(career, d)
        if rival is not None:
            speculative.append((_fmt(
                rng.choice(MEDIA_SPECULATION_TEMPLATES), d=d,
                t=get_team(career, d["team_id"]), r=rival),
                "speculation"))
    for d in happy:
        grounded.append((_fmt(rng.choice(MEDIA_HAPPY_TEMPLATES),
                              d=d, t=get_team(career, d["team_id"])),
                         "happy"))
    # Contracts really expiring at season end.
    for d in drivers:
        if (d.get("contract_left") is not None
                and d.get("contract_left") <= 1):
            rival = _plausible_rival(career, d)
            if rival is not None:
                grounded.append((_fmt(
                    MEDIA_CONTRACT_TEMPLATES[0], d=d,
                    t=get_team(career, d["team_id"]), r=rival),
                    "transfer"))
                speculative.append((_fmt(
                    rng.choice(MEDIA_SPECULATION_TEMPLATES), d=d,
                    t=get_team(career, d["team_id"]), r=rival),
                    "speculation"))
            else:
                grounded.append((_fmt(
                    MEDIA_CONTRACT_TEMPLATES[1], d=d,
                    t=get_team(career, d["team_id"])), "transfer"))
    # A seat that really is vacant, and a driver actually available.
    vacant = [t for t in teams
              if not t.get("driver1_id") or not t.get("driver2_id")]
    available = [d for d in career["drivers"]
                 if d.get("status") in ("free", "f2")]
    if vacant and available:
        t = rng.choice(vacant)
        d = rng.choice(available)
        grounded.append((_fmt(rng.choice(MEDIA_VACANCY_TEMPLATES),
                              d=d, t=t), "transfer"))
    # Recent form — only claims the state actually supports.
    series = _season_positions_by_round(career)
    season_races = [e for e in (career.get("race_history") or [])
                    if e.get("year") == career.get("year")]
    for t in teams:
        if len(season_races) >= 3 and \
                _team_points_last_n(career, t["id"], 3) == 0:
            grounded.append((_fmt(rng.choice(MEDIA_SCORELESS_TEMPLATES),
                                  t=t), "performance"))
        if len(series) >= 2:
            back = series[-4] if len(series) >= 4 else series[0]
            move = back.get(t["id"], series[-1][t["id"]]) \
                - series[-1][t["id"]]  # positive = climbed
            if move <= -2:
                grounded.append((_fmt(
                    rng.choice(MEDIA_PRESSURE_TEMPLATES), t=t),
                    "performance"))
            elif move >= 2:
                grounded.append((_fmt(
                    rng.choice(MEDIA_CORNER_TEMPLATES), t=t),
                    "performance"))
        if _team_wins_last_n(career, t["id"], 3) >= 2:
            grounded.append((_fmt(
                rng.choice(MEDIA_ON_THE_MOVE_TEMPLATES), t=t),
                "performance"))
    # The race just run — the winner is always a true, grounded line
    # (and guarantees at least one candidate every race).
    last = (career.get("race_history") or [])
    if last:
        entry = last[-1]
        winners = [r for r in entry.get("race") or []
                   if r.get("pos") == 1]
        if winners:
            w = winners[0]
            d = next((x for x in career["drivers"]
                      if x["id"] == w.get("driver_id")), None)
            if d:
                grounded.append((_fmt(
                    rng.choice(MEDIA_WINNER_TEMPLATES), d=d,
                    t=get_team(career, d.get("team_id")),
                    c=entry.get("circuit") or f"Round {entry.get('round')}"),
                    "performance"))
    # Two rumours: about 1 in 4 is the plausible speculation, the
    # rest grounded — never the same line twice.
    picked = []
    seen = set()
    for _ in range(2):
        pool = None
        if speculative and rng.random() < MEDIA_SPECULATION_CHANCE:
            pool = speculative
        if pool is None or not [c for c in pool if c[0] not in seen]:
            pool = grounded
        cands = [c for c in pool if c[0] not in seen]
        if not cands:
            cands = [c for c in grounded + speculative
                     if c[0] not in seen]
        if not cands:
            break
        text, kind = rng.choice(cands)
        seen.add(text)
        picked.append((text, kind))
    for text, kind in picked:
        add_media_entry(career, text, kind=kind)


def update_driver_happiness(career, rng=None):
    """v0.8.0: after every race, every driver associated with a team
    updates their happiness (and loyalty) with that team:
      (a) performance trend — the team's constructors' position
          change over 12 races (weight 0.75) and 48 races (0.25),
          +/-0.03 per place, clamped to +/-0.15/race, rep-adjusted:
          a high-rep team declining is an upset (x1.5), a low-rep
          team improving is an upset (x1.5); the expected direction
          is x0.5, the middle of the grid x1.0;
      (b) tuning — the disadvantaged driver loses happiness, scaled
          by |tuning| and by how long the disadvantage has run:
          -0.03 x |tuning| x (1 + 0.12 x streak) per race, so tune 1
          drifts slowly (about -0.64 over a full season, faster
          after) and tune 3 makes a driver unhappy within ~6 races;
          the favoured driver gains +0.015 x |tuning| per race;
      (c) kept in a main seat despite poor performances — the points
          + finishing gap to the teammate over 12 races, bigger gap
          = happier (gratitude for being kept): up to +0.08/race,
          rep-adjusted (a higher-rep driver behind their teammate
          is an upset, so the gratitude is bigger);
      (d) long T&R benching — after 12 races benched, -0.02/race;
          after 24 races (about two seasons), -0.05/race.
    Loyalty grows with tenure: +0.04/race, x2 when happy, x3 when
    very happy. All values clamp to [1.0, 5.0]. Happy drivers (level
    >= 4) may also message their manager (15% per race, at most 2
    per team per race)."""
    rng = rng or random
    series = _constructors_positions_by_round(career)
    n_teams = len(career["teams"])
    # The "expected" constructors' order from the teams' main
    # drivers' average hidden rep — for the rep adjustment.
    rep_rank = {}
    for team in career["teams"]:
        mains = [d for d in team_drivers(career, team) if d]
        rep_rank[team["id"]] = (sum(d.get("rep", 2.5) for d in mains)
                                / len(mains)) if mains else 2.5
    rep_order = sorted(career["teams"], key=lambda t: -rep_rank[t["id"]])
    expected_pos = {t["id"]: i + 1 for i, t in enumerate(rep_order)}
    raced_ids = {r.get("driver_id")
                 for r in (career.get("last_race") or [])}
    for team in career["teams"]:
        team_id = team["id"]
        # --- (a) trend delta for this team ---
        trend_delta = 0.0
        if series:
            now = series[-1].get(team_id, n_teams)

            def _pos_back(n):
                idx = max(0, len(series) - 1 - n)
                return series[idx].get(team_id, now)

            t12 = _pos_back(12) - now  # positive = improved
            t48 = _pos_back(48) - now
            combined = 0.75 * t12 + 0.25 * t48
            exp = expected_pos.get(team_id, now)
            if combined > 0:
                mult = 1.5 if exp >= n_teams - 2 else \
                    (0.5 if exp <= 3 else 1.0)
            elif combined < 0:
                mult = 1.5 if exp <= 3 else \
                    (0.5 if exp >= n_teams - 2 else 1.0)
            else:
                mult = 1.0
            trend_delta = max(-0.15, min(0.15, combined * 0.03 * mult))
        mains = [d for d in team_drivers(career, team) if d]
        tuning = int(team.get("tuning") or 0)
        assoc = list(mains)
        assoc += team_tr_drivers(career, team)
        assoc += team_academy_drivers(career, team)
        messages_this_race = 0
        for d in assoc:
            hap = happiness_with(d, team_id)
            loy = loyalty_with(d, team_id)
            lvl = rules_mod.happiness_level(hap)
            # Loyalty grows with tenure, faster when happy.
            growth = LOYALTY_GROWTH_PER_RACE * (
                3.0 if lvl >= 5 else (2.0 if lvl >= 4 else 1.0))
            new_loy = max(1.0, min(5.0, loy + growth))
            delta = trend_delta
            if d in mains:
                # --- (b) tuning ---
                is_d1 = d["id"] == team.get("driver1_id")
                disadvantaged = (tuning > 0 and not is_d1) or \
                    (tuning < 0 and is_d1)
                favoured = (tuning > 0 and is_d1) or \
                    (tuning < 0 and not is_d1)
                if disadvantaged:
                    streak = int(d.get("tuning_against_streak") or 0) + 1
                    d["tuning_against_streak"] = streak
                    delta += -0.03 * abs(tuning) * (1 + 0.12 * streak)
                else:
                    d["tuning_against_streak"] = 0
                    if favoured:
                        delta += 0.015 * abs(tuning)
                # --- (c) kept despite poor performances ---
                # v0.8.1: NO gratitude for a driver disadvantaged by
                # tuning — their poor performances are at least partly
                # the team's own doing (the team handicaps them, then
                # they would thank the team for keeping them). A
                # behind driver who is NOT disadvantaged still gets
                # the gratitude as before.
                mate = next((m for m in mains if m["id"] != d["id"]), None)
                if mate is not None and not disadvantaged:
                    points_gap, finish_gap = _teammate_gap_12(
                        career, d, team)
                    if points_gap > 0 or finish_gap > 0:
                        rep_diff = d.get("rep", 2.5) - mate.get("rep", 2.5)
                        mult = max(0.3, 1.0 + 0.3 * rep_diff)
                        delta += min(0.08, 0.003 * points_gap
                                     + 0.008 * finish_gap) * mult
            if d.get("status") == "tr":
                # --- (d) long T&R benching ---
                if d["id"] in raced_ids:
                    d["tr_bench_races"] = 0
                else:
                    bench = int(d.get("tr_bench_races") or 0) + 1
                    d["tr_bench_races"] = bench
                    if bench > TR_BENCH_EROSION_FAST:
                        delta += -TR_BENCH_EROSION_FAST_RATE
                    elif bench > TR_BENCH_EROSION_START:
                        delta += -TR_BENCH_EROSION_SLOW
            new_hap = max(1.0, min(5.0, hap + delta))
            hb = d.setdefault("happiness_by_team", {})
            lb = d.setdefault("loyalty_by_team", {})
            hb[team_id] = round(new_hap, 2)
            lb[team_id] = round(new_loy, 2)
            d["happiness"] = round(new_hap, 2)
            d["loyalty"] = round(new_loy, 2)
            # Happy drivers sometimes message their manager.
            if rules_mod.happiness_level(new_hap) >= 4 \
                    and messages_this_race < 2 \
                    and rng.random() < DRIVER_MESSAGE_CHANCE:
                career.setdefault("driver_messages", []).append({
                    "driver": d["name"], "team_id": team_id,
                    "text": rng.choice(DRIVER_MESSAGES),
                    "year": career.get("year"),
                    "round": career.get("round")})
                if len(career.get("driver_messages") or []) > 30:
                    del career["driver_messages"][:len(
                        career["driver_messages"]) - 30]
                messages_this_race += 1


def advance_blockers(career, team_id=None):
    """v0.8.0: the advance gate — a team with fewer than 2 valid
    main-seat drivers cannot advance to a race weekend. Returns the
    list of blocker strings (empty = clear). With team_id, only that
    team's seats are checked (the Advance button); without it, every
    team is checked (the host override). A seat counts as filled
    when a driver occupies it — an ill driver still occupies their
    seat (a substitute covers it), so illness never blocks."""
    out = []
    teams = [get_team(career, team_id)] if team_id else list(career["teams"])
    for team in teams:
        if not team:
            continue
        for seat, slot in ((1, "driver1_id"), (2, "driver2_id")):
            if not team.get(slot):
                out.append(f"{team['name']} Seat {seat}")
    return out


# ---------------------------------------------------------------------------
# v0.6: team relationships (supplier / customer / junior)
# ---------------------------------------------------------------------------

def supplier_of(career, team):
    """The team supplying this one (or None)."""
    if not team or not team.get("supplier_id"):
        return None
    return get_team(career, team["supplier_id"])


def supplied_teams(career, team):
    """Teams this team supplies (customers and junior)."""
    if not team:
        return []
    return [t for t in career["teams"] if t.get("supplier_id") == team["id"]]


def junior_team_of(career, team):
    """The junior team this team supplies (at most one), or None."""
    for t in supplied_teams(career, team):
        if t.get("sup_stage") == 2:
            return t
    return None


def relation_between(career, team_a_id, team_b_id):
    """The relation between two teams — (supplier, customer) — or None
    when neither supplies the other."""
    a = get_team(career, team_a_id)
    b = get_team(career, team_b_id)
    if not a or not b:
        return None
    if a.get("supplier_id") == b["id"]:
        return (b, a)
    if b.get("supplier_id") == a["id"]:
        return (a, b)
    return None


def relation_label(team):
    """'Customer' / 'Junior' / None, from a team's sup_stage."""
    return {1: "Customer", 2: "Junior"}.get(team.get("sup_stage") or 0)


def donate(career, donor_team_id, recipient_team_id, amount):
    """v0.6: donate money along a supply tie — down to a team you
    supply (customer or junior), or v0.6.5 up to your supplier
    (parent): a customer/junior team can now donate to the team
    that supplies it. Any amount up to the donor's money, any time,
    no fee. The donor loses it and the recipient gains it."""
    donor = get_team(career, donor_team_id)
    recipient = get_team(career, recipient_team_id)
    if not donor or not recipient:
        return False, "No such team."
    if donor["id"] == recipient["id"]:
        return False, "A team cannot donate to itself."
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return False, "Amount must be a number."
    if amount <= 0:
        return False, "Donation must be more than $0M."
    if amount > donor["money"]:
        return False, f"Not enough money — you have ${donor['money']:.2f}M."
    # v0.6.5: either direction along the same supply tie — the
    # recipient is supplied by the donor, or the donor is supplied
    # by the recipient (donating up to your parent).
    if recipient.get("supplier_id") != donor["id"] \
            and donor.get("supplier_id") != recipient["id"]:
        return False, (f"{donor['name']} and {recipient['name']} have no "
                       f"supply relation — donations only go along a "
                       f"supply tie, to a team you supply or to your "
                       f"supplier.")
    donor["money"] = round(donor["money"] - amount, 2)
    recipient["money"] = round(recipient["money"] + amount, 2)
    # v0.9.5 item 4: track parent->customer donations on the
    # customer (count + total during this tie) — a generous parent
    # makes the customer want to stay supplied (relation quality).
    if recipient.get("supplier_id") == donor["id"]:
        recipient["relation_donations_count"] = \
            int(recipient.get("relation_donations_count") or 0) + 1
        recipient["relation_donations_total"] = round(
            float(recipient.get("relation_donations_total") or 0.0) + amount, 2)
    # v0.7.0: giving helps your reputation — +0.2 per $M, capped at
    # +1.0 per transfer. (v0.8.0: donation REQUESTS are gone entirely
    # — a gift is now the only way money moves between teams, so
    # there is no requester-reputation cost any more.)
    adjust_team_rep(donor, min(TEAM_REP_DONATION_RATE * amount,
                                TEAM_REP_DONATION_CAP))
    log_transfer(career, 
        f"{donor['name']} donated ${amount:.2f}M to {recipient['name']}")
    return True, f"Donated ${amount:.2f}M to {recipient['name']} ✓"


def _end_relation(career, customer):
    """v0.6: clear a relation from the customer team's side — the
    supplier link, the stage, the remaining years, and the junior
    mechanics that only exist inside a relation (WANTED marks). The
    ex-supplied team keeps its money, drivers and points; only the
    tie is gone. Also clears any pending break notice on the deal
    and any pending donation requests between the two teams.
    v0.6.6: the research cap is gone entirely (Matthew: 'mehhh') —
    there is nothing to clear for it any more."""
    supplier_id = customer.get("supplier_id")
    customer["supplier_id"] = None
    customer["supplier_name"] = None
    customer["sup_stage"] = 0
    customer["relation_years"] = 0
    customer["wanted"] = []
    customer["break_notice"] = None
    # v0.9.5 item 4: the tie's quality tracking ends with the tie.
    customer["relation_donations_count"] = 0
    customer["relation_donations_total"] = 0.0
    customer["relation_since_year"] = None


def _apply_relation_change(career, proposal):
    """v0.6: carry out an accepted proposal. Returns the log line."""
    supplier = get_team(career, proposal["supplier_team_id"])
    customer = get_team(career, proposal["customer_team_id"])
    kind = proposal["kind"]
    years = proposal.get("years") or 0
    if kind == "customer":
        customer["supplier_id"] = supplier["id"]
        customer["supplier_name"] = supplier["name"]
        customer["sup_stage"] = 1
        customer["relation_years"] = years
        # v0.9.5 item 4: a new tie starts its quality tracking.
        customer["relation_donations_count"] = 0
        customer["relation_donations_total"] = 0.0
        customer["relation_since_year"] = career.get("year")
        line = (f"{customer['name']} is now a customer of "
                f"{supplier['name']} ({years}-year deal)")
    elif kind == "junior":
        customer["supplier_id"] = supplier["id"]
        customer["supplier_name"] = supplier["name"]
        customer["sup_stage"] = 2
        customer["relation_years"] = years
        line = (f"{customer['name']} is now the junior team of "
                f"{supplier['name']} ({years}-year deal)")
    elif kind == "end":
        label = relation_label(customer) or "partner"
        _end_relation(career, customer)
        line = (f"{customer['name']} ended its {label} deal with "
                f"{supplier['name']}")
    elif kind == "downgrade":
        # A step down keeps the remaining contract years — it is a
        # stage change, not a new deal. v0.6.6: WANTED marks SURVIVE
        # the step down — WANTED now works for customer teams too,
        # with the same rules, so the parent's marks stay live.
        customer["sup_stage"] = 1
        line = (f"{customer['name']} stepped down from junior to "
                f"customer of {supplier['name']}")
    elif kind == "renew":
        customer["relation_years"] = years
        line = (f"{customer['name']} renewed its "
                f"{(relation_label(customer) or 'supplier').lower()} deal "
                f"with {supplier['name']} ({years} more years)")
    else:
        line = ""
    if line:
        log_transfer(career, line)
    return line


def _proposal_still_valid(career, proposal):
    """v0.6: re-check a pending proposal against the current state
    before it is accepted — a customer who has since taken another
    supplier, or a supplier who has since taken another junior, can
    no longer accept."""
    supplier = get_team(career, proposal["supplier_team_id"])
    customer = get_team(career, proposal["customer_team_id"])
    if not supplier or not customer:
        return False, "One of the teams is gone."
    kind = proposal["kind"]
    if kind == "customer":
        # v0.7.3: the SUPPLIER side is re-checked too — a proposal
        # sent before the would-be supplier took a supplier of
        # their own can no longer be accepted (a team is either a
        # parent or a child, never both — no supply chains).
        if supplier.get("supplier_id"):
            return False, (f"{supplier['name']} already has a supplier now.")
        if customer.get("sup_stage", 0) != 0:
            return False, f"{customer['name']} already has a supplier now."
        # v0.7.2: the customer must not have become a supplier since
        # the proposal was sent (a team is either a parent or a
        # child, never both).
        if supplied_teams(career, customer):
            return False, (f"{customer['name']} already supplies other "
                           f"teams now.")
    elif kind == "junior":
        # v0.7.3: same supplier-side re-check as for a customer
        # formation (see above).
        if supplier.get("supplier_id"):
            return False, (f"{supplier['name']} already has a supplier now.")
        if not (customer.get("sup_stage") == 1
                and customer.get("supplier_id") == supplier["id"]):
            return False, (f"{customer['name']} is no longer a customer "
                           f"of {supplier['name']}.")
        # v0.9.1 (8): the contract must still be expired at accept
        # time — a deal renewed since the proposal was sent can no
        # longer be upgraded.
        if (customer.get("relation_years") or 0) > 0:
            return False, (f"The {customer['name']} deal is no longer "
                           f"expired — it cannot become a junior team now.")
        # v0.7.2: same mirror rule — a junior-to-be that has since
        # taken on supplied teams of its own cannot be a junior.
        if supplied_teams(career, customer):
            return False, (f"{customer['name']} already supplies other "
                           f"teams now.")
        other_junior = junior_team_of(career, supplier)
        if other_junior is not None and other_junior["id"] != customer["id"]:
            return False, f"{supplier['name']} already has a junior team."
    elif kind in ("end", "downgrade", "renew"):
        if relation_between(career, supplier["id"], customer["id"]) is None:
            return False, "Those teams no longer have a relation."
        # v0.6.6: a deal with a pending break notice is already on
        # its way out — no end / downgrade / renew on top of it.
        notice = customer.get("break_notice")
        if notice:
            return False, (f"That deal is already being broken — it "
                           f"ends in {notice.get('rounds_left', 0)} round(s).")
        if kind == "downgrade" and customer.get("sup_stage") != 2:
            return False, f"{customer['name']} is no longer a junior team."
        if kind == "renew" and (customer.get("relation_years") or 0) > 0:
            return False, "That deal is no longer expired."
    return True, "ok"


def relation_cooldown_left(career, offerer_id, target_id):
    """v0.9.5 item 4: rounds left before offerer may propose to
    target again after a rejection (0 = free to propose)."""
    return int((career.get("relation_cooldowns") or {}).get(
        f"{offerer_id}:{target_id}", 0))


def _set_relation_cooldown(career, offerer_id, target_id):
    """v0.9.5 item 4: a rejected supply offer puts the target
    off-limits to the offerer for 1 round."""
    career.setdefault("relation_cooldowns", {})[
        f"{offerer_id}:{target_id}"] = 1


def propose_relation(career, proposer_team_id, target_team_id, kind,
                     supplier_team_id=None, years=2, rng=None):
    """v0.6: propose a relation change in the winter break. Either
    team may propose; the other side must accept (see
    respond_relation). Roles, as approved: for a FORMATION
    (customer / junior) the proposer is the would-be SUPPLIER and
    the target is the would-be customer/junior — 'I propose to
    supply you'. (A team that wants a supplier proposes with the
    other team as the supplier — the proposal names the supplier
    explicitly, so either side can start one.) For end / downgrade /
    renew the proposal concerns the existing relation between the two
    teams, and either side may propose it. Progression is one step at
    a time up (nothing -> customer -> junior; a direct nothing ->
    junior is rejected) and down (junior -> customer -> nothing, or
    junior -> nothing directly). A team has at most one supplier; a
    supplier has several customers but at most one junior. If the
    target is a bot team it decides on the spot by the simple rule in
    bot_accepts_proposal; a human target's proposal stays pending for
    them to answer in the Relations tab (proposals expire when
    the next season starts)."""
    proposer = get_team(career, proposer_team_id)
    target = get_team(career, target_team_id)
    if not proposer or not target:
        return False, "No such team."
    if career.get("phase") != "winter_break":
        return False, "Relation changes happen in the winter break."
    if proposer["id"] == target["id"]:
        return False, "A team cannot form a relation with itself."
    if kind not in ("customer", "junior", "end", "downgrade", "renew"):
        return False, "Unknown relation change."
    # v0.9.5 item 4: a team that rejected this offerer's supply
    # offer is off-limits to them for 1 round.
    if kind in ("customer", "junior"):
        left = relation_cooldown_left(career, proposer["id"], target["id"])
        if left > 0:
            return False, (f"{target['name']} rejected your last offer — "
                           f"you cannot propose to them again for "
                           f"{left} round{'s' if left != 1 else ''}.")
    # One pending proposal at a time between any two teams.
    for p in career.get("relation_proposals") or []:
        if {p["proposer_team_id"], p["target_team_id"]} == {proposer["id"], target["id"]}:
            return False, "There is already a pending proposal between these teams."
    if kind in ("customer", "junior", "renew"):
        try:
            years = int(years)
        except (TypeError, ValueError):
            return False, "Contract length must be a whole number of years (1–4)."
        if not 1 <= years <= 4:
            return False, "Contract length must be 1–4 years."
    else:
        years = 0
    if kind in ("customer", "junior"):
        supplier = get_team(career, supplier_team_id) if supplier_team_id else proposer
        if not supplier or supplier["id"] not in (proposer["id"], target["id"]):
            return False, "The supplier must be one of the two teams."
        customer = target if supplier["id"] == proposer["id"] else proposer
        # v0.6.5 (Matthew's rule): a team that already HAS a supplier
        # — a customer or junior team — cannot offer supply contracts
        # to other teams. It can still receive, end, downgrade or
        # renew its own deal, but it cannot be anyone's supplier.
        if supplier.get("supplier_id"):
            return False, (f"{supplier['name']} already has a supplier — "
                           f"a team that is a customer or junior cannot "
                           f"offer supply contracts to other teams.")
        # v0.7.2 (Matthew's rule, the mirror of the above): a team
        # that already SUPPLIES other teams cannot become a customer
        # or junior — it cannot be anyone's customer. Together the
        # two rules mean a team is either a parent or a child, never
        # both, and there are no supply chains (e.g. Aston cannot
        # propose to supply Mercedes while Mercedes supplies Alpine,
        # McLaren, Audi and Williams).
        supplied = supplied_teams(career, customer)
        if supplied:
            names = ", ".join(t["name"] for t in supplied)
            return False, (f"{customer['name']} already supplies {names} — "
                           f"a team that supplies other teams cannot "
                           f"become a customer or junior team.")
        if kind == "customer":
            if customer.get("sup_stage", 0) != 0:
                return False, f"{customer['name']} already has a supplier."
        else:  # junior — one step up from customer of THIS supplier
            if not (customer.get("sup_stage") == 1
                    and customer.get("supplier_id") == supplier["id"]):
                return False, (f"{customer['name']} must be a customer of "
                               f"{supplier['name']} first — relations go "
                               f"one step at a time.")
            # v0.9.1 (8): the upgrade is only offered once the
            # customer contract has RUN OUT (relation_years 0) — a
            # mid-contract customer cannot be upgraded. This gates
            # bot upgrades too: bot_winter_relations used to upgrade
            # mid-contract customers, and now waits for expiry like
            # a player must.
            if (customer.get("relation_years") or 0) > 0:
                return False, (f"The {customer['name']}–{supplier['name']} "
                               f"customer deal still has "
                               f"{customer['relation_years']} year(s) left — "
                               f"a customer can only become a junior team "
                               f"once its contract has run out.")
            if junior_team_of(career, supplier) is not None:
                return False, (f"{supplier['name']} already has a junior "
                               f"team (one junior max).")
    else:
        rel = relation_between(career, proposer["id"], target["id"])
        if not rel:
            return False, "Those teams have no relation to change."
        supplier, customer = rel
        # v0.6.6: a deal with a pending break notice is already on
        # its way out — no end / downgrade / renew on top of it.
        notice = customer.get("break_notice")
        if notice:
            return False, (f"That deal is already being broken — it "
                           f"ends in {notice.get('rounds_left', 0)} round(s).")
        if kind == "downgrade" and customer.get("sup_stage") != 2:
            return False, "Only a junior team can step down to customer."
        if kind == "renew" and (customer.get("relation_years") or 0) > 0:
            return False, (f"The {customer['name']}–{supplier['name']} deal "
                           f"still has {customer['relation_years']} year(s) "
                           f"left — renewal is for expired deals.")
    proposal = {
        "id": "rp-" + uuid.uuid4().hex[:10],
        "proposer_team_id": proposer["id"],
        "target_team_id": target["id"],
        "kind": kind,
        "supplier_team_id": supplier["id"],
        "customer_team_id": customer["id"],
        "years": years,
    }
    career.setdefault("relation_proposals", []).append(proposal)
    # A bot target decides on the spot; a human target answers in the UI.
    if target.get("is_ai"):
        # v0.9.7 item 2: the bot may counter-edit the terms
        # instead of accepting or declining outright. A human
        # proposer then answers the counter-proposal in the
        # Relations tab; a bot proposer answers it next round
        # (see resolve_pending_counter_proposals).
        edit = bot_counter_edit(career, proposal, rng or random)
        if edit:
            _apply_proposal_edit(career, proposal, edit[0], edit[1])
            if proposer.get("is_ai"):
                return True, (f"{target['name']} counter-proposed "
                              f"different terms — an answer comes "
                              f"next round.")
            return True, (f"{target['name']} counter-proposed "
                          f"different terms — see the Relations tab.")
        if bot_accepts_proposal(career, proposal, rng=rng):
            line = _apply_relation_change(career, proposal)
            career["relation_proposals"] = [
                p for p in career.get("relation_proposals") or []
                if p["id"] != proposal["id"]]
            return True, f"{target['name']} accepted the proposal ✓ — {line}"
        career["relation_proposals"] = [
            p for p in career.get("relation_proposals") or []
            if p["id"] != proposal["id"]]
        # v0.9.5 item 4: the rejection starts the 1-round cooldown.
        if kind in ("customer", "junior"):
            _set_relation_cooldown(career, proposer["id"], target["id"])
        return True, f"{target['name']} declined the proposal."
    return True, f"Proposal sent to {target['name']} — waiting for their answer."


def respond_relation(career, responder_team_id, proposal_id, accept):
    """v0.6: answer a pending proposal — only the target may answer,
    and only in the winter break. Accepting applies the change
    (re-validated against the current state: a customer who has
    since taken another supplier can no longer accept)."""
    responder = get_team(career, responder_team_id)
    if not responder:
        return False, "No such team."
    if career.get("phase") != "winter_break":
        return False, "Relation changes happen in the winter break."
    proposals = career.get("relation_proposals") or []
    proposal = next((p for p in proposals if p["id"] == proposal_id), None)
    if not proposal:
        return False, "That proposal is gone (it may have expired)."
    if proposal["target_team_id"] != responder["id"]:
        return False, "Only the team the proposal was sent to can answer it."
    career["relation_proposals"] = [p for p in proposals if p["id"] != proposal_id]
    if not accept:
        proposer = get_team(career, proposal["proposer_team_id"])
        # v0.9.5 item 4: the rejection starts the 1-round cooldown
        # (symmetric — it blocks a human offerer too).
        if proposal.get("kind") in ("customer", "junior"):
            _set_relation_cooldown(career, proposal["proposer_team_id"],
                                   responder["id"])
        return True, (f"Declined the proposal from "
                      f"{proposer['name'] if proposer else 'that team'}.")
    ok, why = _proposal_still_valid(career, proposal)
    if not ok:
        return False, why
    line = _apply_relation_change(career, proposal)
    return True, line + " ✓"


# v0.9.7 item 2: relation proposal editing. The recipient of a
# proposal may edit its terms — the relation TYPE (customer <->
# junior) and/or the contract length — and send it back as a
# counter-proposal instead of declining (a decline starts the
# 1-round rejection cooldown; an edit does not). One edit round:
# after a counter-proposal the original proposer accepts or
# declines, with no further edits. Only the kinds that carry a
# contract length can be edited (customer / junior / renew); end
# and downgrade stay accept-or-decline. Legal type edits:
#   customer (formation) -> customer with new years (a team that
#     is not yet a customer cannot be edited into a junior);
#   junior (upgrade)     -> junior, or renew (stay a customer and
#     extend instead of upgrading);
#   renew                -> renew, or junior when the customer is
#     a stage-1 customer whose deal has run out (upgrade instead
#     of extending as a customer — Matthew's Williams case).
def _legal_edit_kinds(career, proposal):
    kind = proposal.get("kind")
    if kind == "customer":
        return ["customer"]
    if kind == "junior":
        return ["junior", "renew"]
    if kind == "renew":
        kinds = ["renew"]
        customer = get_team(career, proposal.get("customer_team_id"))
        if customer and customer.get("sup_stage") == 1:
            kinds.append("junior")
        return kinds
    return []


def _apply_proposal_edit(career, proposal, kind, years):
    """Rewrite a pending proposal into its counter-proposal form:
    the original terms are kept for display, proposer and target
    swap, and the edited flag closes the one edit round. A bot
    receiving the counter-proposal answers it the FOLLOWING
    winter-break round (respond_wb_round) — Matthew's timing: the
    counteroffer itself is immediate and penalty-free, the
    response comes next round."""
    proposal["original"] = {"kind": proposal.get("kind"),
                            "years": proposal.get("years", 0)}
    proposal["kind"] = kind
    proposal["years"] = years
    proposal["proposer_team_id"], proposal["target_team_id"] = (
        proposal["target_team_id"], proposal["proposer_team_id"])
    proposal["edited"] = True
    proposal["edited_by_team_id"] = proposal["proposer_team_id"]
    proposal["respond_wb_round"] = int(career.get("wb_round") or 1) + 1
    editor = get_team(career, proposal["proposer_team_id"])
    other = get_team(career, proposal["target_team_id"])
    kind_label = {"customer": "a customer deal",
                  "junior": "junior-team status",
                  "renew": "a renewal"}.get(kind, kind)
    add_media_entry(
        career,
        f"{editor['name'] if editor else 'A team'} counter-proposed "
        f"{kind_label} ({years} year{'s' if years != 1 else ''}) to "
        f"{other['name'] if other else 'their partner'}.",
        kind="news")


def _bot_decides_counter(career, proposal, rng):
    """A bot receiving a counter-proposal decides with the usual
    acceptance logic, weighing the EDITED terms. Called when the
    response falls due (the round after the counteroffer — see
    resolve_pending_counter_proposals). Returns the result
    message; the proposal is removed either way. Declining is an
    outright decline: the 1-round rejection cooldown applies."""
    target = get_team(career, proposal["target_team_id"])
    career["relation_proposals"] = [
        p for p in career.get("relation_proposals") or []
        if p["id"] != proposal["id"]]
    # The wait may have changed the world (a break notice started,
    # a junior slot filled): a counter-proposal that is no longer
    # legal lapses quietly — that is not a rejection, so no
    # cooldown.
    ok, _why = _proposal_still_valid(career, proposal)
    if not ok:
        return (f"The counter-proposal to "
                f"{target['name'] if target else 'that team'} lapsed.")
    if bot_accepts_proposal(career, proposal, rng=rng):
        line = _apply_relation_change(career, proposal)
        return (f"{target['name'] if target else 'The bot'} accepted "
                f"the counter-proposal ✓ — {line}")
    if proposal.get("kind") in ("customer", "junior"):
        _set_relation_cooldown(career, proposal["proposer_team_id"],
                               proposal["target_team_id"])
    return (f"{target['name'] if target else 'The bot'} declined "
            f"the counter-proposal.")


def resolve_pending_counter_proposals(career, rng=None, force=False):
    """v0.9.7 item 2 (Matthew's timing): a bot's answer to a
    counter-proposal arrives the FOLLOWING winter-break round.
    Called at each WB round open for counters whose response
    round has arrived, and once more with force=True as the
    break ends so a final-round counteroffer is still answered
    before the season starts (no round follows it)."""
    rng = rng or random
    wb_round = int(career.get("wb_round") or 1)
    for proposal in list(career.get("relation_proposals") or []):
        if not proposal.get("edited"):
            continue
        target = get_team(career, proposal["target_team_id"])
        if not target or not target.get("is_ai"):
            continue
        if not force and int(proposal.get("respond_wb_round") or 0) > wb_round:
            continue
        _bot_decides_counter(career, proposal, rng)


def edit_relation_proposal(career, editor_team_id, proposal_id,
                           kind, years, rng=None):
    """v0.9.7 item 2: the recipient edits a pending relation
    proposal and sends it back as a counter-proposal. Editing
    carries no rejection cooldown; the original proposer then
    accepts or declines the edited terms (a bot proposer decides
    on the spot)."""
    editor = get_team(career, editor_team_id)
    if not editor:
        return False, "No such team."
    if career.get("phase") != "winter_break":
        return False, "Relation changes happen in the winter break."
    proposal = next((p for p in career.get("relation_proposals") or []
                     if p["id"] == proposal_id), None)
    if not proposal:
        return False, "That proposal is gone (it may have expired)."
    if proposal["target_team_id"] != editor["id"]:
        return False, "Only the team the proposal was sent to can edit it."
    if proposal.get("edited"):
        return False, ("This proposal has already been edited once — "
                       "accept or decline it as it stands.")
    legal = _legal_edit_kinds(career, proposal)
    if not legal:
        return False, "This kind of proposal cannot be edited — accept or decline it."
    if kind not in legal:
        return False, "That change is not available for this proposal."
    try:
        years = int(years)
    except (TypeError, ValueError):
        return False, "Contract length must be a whole number of years (1–4)."
    if not 1 <= years <= 4:
        return False, "Contract length must be 1–4 years."
    if kind == proposal.get("kind") and years == proposal.get("years"):
        return False, "Change the type or the length first — that is the same proposal."
    candidate = dict(proposal)
    candidate["kind"] = kind
    candidate["years"] = years
    ok, why = _proposal_still_valid(career, candidate)
    if not ok:
        return False, why
    _apply_proposal_edit(career, proposal, kind, years)
    proposer = get_team(career, proposal["target_team_id"])
    if proposer and proposer.get("is_ai"):
        # Matthew's timing: the bot's answer arrives next round.
        return True, (f"Counter-proposal sent to {proposer['name']} — "
                      f"they will answer next round.")
    return True, (f"Counter-proposal sent to "
                  f"{proposer['name'] if proposer else 'them'} — "
                  f"waiting for their answer.")


def bot_counter_edit(career, proposal, rng):
    """v0.9.7 item 2: a bot receiving a proposal may counter-edit
    it instead of accepting or declining, when different terms
    suit it better — driven by the same factors as acceptance
    (relation quality, the junior-customer factor, threat, traits,
    poverty). Deliberately occasional. Returns (kind, years) or
    None."""
    if proposal.get("edited"):
        return None
    legal = _legal_edit_kinds(career, proposal)
    if not legal:
        return None
    target = get_team(career, proposal["target_team_id"])
    supplier = get_team(career, proposal["supplier_team_id"])
    customer = get_team(career, proposal["customer_team_id"])
    if not target or not supplier or not customer:
        return None
    kind = proposal.get("kind")
    years = proposal.get("years", 2)
    quality = relation_quality(career, customer) if customer.get("supplier_id") else 0.0
    # A bot that is clearly happy with the offer just accepts it —
    # haggling over the length is for marginal bots. (Type edits
    # below express a genuine preference between two deals and
    # keep their own gates.)
    marginal = _bot_proposal_accept_p(career, proposal) < 0.8

    def legal_edit(new_kind, new_years):
        if new_kind not in legal or not 1 <= new_years <= 4:
            return None
        if new_kind == kind and new_years == years:
            return None
        candidate = dict(proposal)
        candidate["kind"] = new_kind
        candidate["years"] = new_years
        ok, _why = _proposal_still_valid(career, candidate)
        return (new_kind, new_years) if ok else None

    if target["id"] == customer["id"]:
        # The bot is the customer/junior side.
        if kind == "renew" and "junior" in legal:
            # A weak customer in a good tie may ask for the closer
            # junior bond instead of a plain extension.
            weak = constructor_pos(career, customer["id"]) > len(career["teams"]) / 2
            if weak and quality >= 0.60 and rng.random() < 0.25 + 0.4 * (quality - 0.60):
                return legal_edit("junior", years)
        elif kind == "junior":
            # A customer doing well on its own prefers staying a
            # customer to becoming a junior team.
            factor = _junior_customer_factor(career, customer)
            if factor < 0.6 and rng.random() < 0.5:
                return legal_edit("renew", years)
        elif kind == "customer":
            # Formation: a marginal poor bot wants a longer deal
            # for security; a marginal strong one a short leash.
            if marginal and (customer.get("money") or 0) < 15.0 and years < 4 and rng.random() < 0.3:
                return legal_edit("customer", 4)
            if (marginal
                    and constructor_pos(career, customer["id"]) <= max(1, len(career["teams"]) // 3)
                    and years > 1 and rng.random() < 0.3):
                return legal_edit("customer", 1)
    else:
        # The bot is the supplier side.
        threat = (constructor_pos(career, customer["id"])
                  <= constructor_pos(career, supplier["id"]) + 2)
        if kind == "junior":
            # A customer that is breathing down the supplier's neck
            # stays a customer, not a junior team.
            if threat and rng.random() < 0.5:
                return legal_edit("renew", years)
        elif kind == "renew" and "junior" in legal:
            # A supply-minded supplier with no junior yet may ask
            # for the upgrade instead of a plain extension.
            pull = supply_pull(supplier)
            if pull >= 0.5 and rng.random() < 0.3:
                return legal_edit("junior", years)
        elif kind == "customer":
            if marginal and threat and years > 1 and rng.random() < 0.3:
                return legal_edit("customer", 1)
            pull = supply_pull(supplier)
            if marginal and pull >= 0.5 and years < 4 and rng.random() < 0.25:
                return legal_edit("customer", 4)
    return None


def break_relation(career, breaker_team_id, other_team_id):
    """v0.6.6: break a relation EARLY, unilaterally — the price of
    skipping agreement. Costs $2.0M per remaining contract year,
    paid by the team that breaks it WHEN THE BREAK STARTS; blocked
    when the breaker cannot afford it. The break takes effect after
    a 3-round notice period (winter-break rounds count as rounds —
    see _tick_relation_notices), and the relation stays FULLY active
    during the notice (donations, WANTED, the 15% junior share and
    promotions all still work) — the notice exists so the parent
    can organise its lineups, e.g. test a junior driver in a parent
    main seat, before the tie ends. Free and immediate once the
    contract has expired (0 years left) — that is a lapse, not a
    break. A mutual 'end it' (proposal) or a natural expiry has NO
    notice — just a dashboard message (see _apply_relation_change /
    start_next_season). Either side of the relation may break it (a
    supplier with several customers names which one).
    v0.7.3: team contracts are winter-break-only — the break can
    only START in the winter break. A notice started in the winter
    break may run into the season (the relation stays active during
    the notice, as before). Donations are NOT contracts and stay
    any-time."""
    breaker = get_team(career, breaker_team_id)
    other = get_team(career, other_team_id)
    if not breaker or not other:
        return False, "No such team."
    if career.get("phase") != "winter_break":
        return False, ("Team contracts can only be changed in the "
                       "winter break — including breaking a deal.")
    rel = relation_between(career, breaker["id"], other["id"])
    if not rel:
        return False, "Those teams have no relation to break."
    supplier, customer = rel
    notice = customer.get("break_notice")
    if notice:
        return False, (f"That deal is already being broken — it ends "
                       f"in {notice.get('rounds_left', 0)} round(s).")
    years = customer.get("relation_years") or 0
    fee = round(years * RELATION_BREAK_FEE_PER_YEAR, 2)
    if fee > breaker["money"]:
        return False, (f"Need ${fee:.2f}M to break the deal "
                       f"({years} year(s) left × $2.0M) — you have "
                       f"${breaker['money']:.2f}M.")
    label = relation_label(customer) or "partner"
    if years <= 0:
        # Expired: a lapse, not a break — immediate, no fee, no notice.
        _end_relation(career, customer)
        line = (f"{breaker['name']} ended its expired {label} deal "
                f"with {other['name']} (no fee — the contract had expired)")
        log_transfer(career, line)
        return True, line + " ✓"
    breaker["money"] = round(breaker["money"] - fee, 2)
    customer["break_notice"] = {
        "rounds_left": RELATION_BREAK_NOTICE_ROUNDS,
        "breaker_id": breaker["id"],
    }
    line = (f"{breaker['name']} started breaking its {label} deal with "
            f"{other['name']} (${fee:.2f}M break fee paid — the deal "
            f"ends in {RELATION_BREAK_NOTICE_ROUNDS} rounds)")
    log_transfer(career, line)
    return True, line + " ✓"


def _tick_relation_notices(career):
    """v0.6.6: advance every pending unilateral-break notice by one
    round. A notice that reaches 0 ends the relation (the break
    takes effect). Called once per round (complete_race_weekend) and
    once per winter-break round (resolve_winter_break_round) —
    winter-break rounds count as rounds, like season rounds, so a
    break started in winter-break round 1 ends at the season start,
    and one started in winter-break round 3 ends after season round 2."""
    for team in list(career["teams"]):
        notice = team.get("break_notice")
        if not notice:
            continue
        notice["rounds_left"] = int(notice.get("rounds_left") or 0) - 1
        if notice["rounds_left"] <= 0:
            supplier = supplier_of(career, team)
            label = relation_label(team) or "partner"
            _end_relation(career, team)
            log_transfer(career, 
                f"{team['name']}'s {label} deal with "
                f"{supplier['name'] if supplier else 'its supplier'} ended "
                f"(break notice served)")


def _wanted_target(career, parent, target_team_id=None):
    """v0.6.6: the supplied team a WANTED mark (or its removal) is
    for. A parent supplies customers and at most one junior; the
    mark goes on the named team, or — when no team is named — on
    the parent's only supplied team (the junior when there are
    several, which keeps the old junior-only callers working)."""
    if target_team_id:
        t = get_team(career, target_team_id)
        if t and t.get("supplier_id") == parent["id"]:
            return t
        return None
    supplied = supplied_teams(career, parent)
    if len(supplied) == 1:
        return supplied[0]
    return junior_team_of(career, parent)


def set_wanted(career, parent_team_id, driver_id, reward, target_team_id=None):
    """v0.6: mark a market driver WANTED for a team you supply, with
    a cash reward that team gets if they sign them (main or T&R).
    v0.6.6: WANTED now works for CUSTOMER teams too, with the same
    rules as juniors (Matthew) — the parent picks which supplied
    team the mark is for (target_team_id); at most 3 marks per
    supplied team. Any time; only free agents and F2 drivers; the
    reward is the parent's choice, > 0 and <= the parent's money at
    marking time — the money is NOT held in escrow, it is paid on
    signing (see _pay_wanted_reward). Marking a driver who is
    already marked updates their reward. The reward never changes
    the driver's rep or rating — it is a cash bounty, and the team
    judges the driver on their real stats (Matthew, 2026-11-12)."""
    parent = get_team(career, parent_team_id)
    if not parent:
        return False, "No such team."
    target = _wanted_target(career, parent, target_team_id)
    if target is None:
        if supplied_teams(career, parent):
            return False, ("You supply several teams — pick which team "
                           "the WANTED mark is for.")
        return False, "You don't supply a customer or junior team — WANTED marks are for teams you supply."
    d = get_driver(career, driver_id)
    if not d or d["status"] not in ("free", "f2"):
        return False, "Only free agents and F2 drivers can be marked WANTED."
    try:
        reward = float(reward)
    except (TypeError, ValueError):
        return False, "Reward must be a number."
    if reward <= 0:
        return False, "Reward must be more than $0M."
    if reward > parent["money"]:
        return False, f"Not enough money — you have ${parent['money']:.2f}M."
    wanted = target.setdefault("wanted", [])
    existing = next((w for w in wanted if w.get("driver_id") == d["id"]), None)
    if existing is not None:
        existing["reward"] = round(reward, 2)
        return True, f"WANTED reward for {d['name']} updated to ${reward:.2f}M ✓"
    if len(wanted) >= MAX_WANTED:
        return False, f"At most {MAX_WANTED} WANTED drivers at a time."
    wanted.append({"driver_id": d["id"], "reward": round(reward, 2)})
    log_transfer(career, 
        f"{parent['name']} marked {d['name']} WANTED "
        f"(${reward:.2f}M reward for {target['name']})")
    return True, (f"{d['name']} is WANTED ✓ — {target['name']} gets "
                  f"${reward:.2f}M if they sign them")


def remove_wanted(career, parent_team_id, driver_id, target_team_id=None):
    """v0.6: remove a WANTED mark from a team you supply. Any time.
    v0.6.6: the mark's team is the named supplied team (or the
    parent's only supplied team / junior, as in set_wanted)."""
    parent = get_team(career, parent_team_id)
    if not parent:
        return False, "No such team."
    target = _wanted_target(career, parent, target_team_id)
    if target is None:
        if supplied_teams(career, parent):
            return False, ("You supply several teams — pick which team "
                           "the WANTED mark is for.")
        return False, "You don't supply a customer or junior team."
    wanted = target.get("wanted") or []
    if not any(w.get("driver_id") == driver_id for w in wanted):
        return False, "That driver is not marked WANTED."
    target["wanted"] = [w for w in wanted if w.get("driver_id") != driver_id]
    d = get_driver(career, driver_id)
    return True, f"Removed the WANTED mark on {d['name'] if d else 'that driver'} ✓"


def _pay_wanted_reward(career, team, d):
    """v0.6: if the team just signed a driver their parent marked
    WANTED, the parent pays the reward to the team and the mark is
    consumed. v0.6.6: works for CUSTOMER teams too, same rules —
    only the supplied team of the marking parent is paid; any other
    team signing the driver leaves the mark in place (the spec).
    The money was NOT held in escrow at marking time, so if the
    parent's bank has since dropped below the reward, the team gets
    whatever the parent still has and the mark is still consumed
    (the parent's money never goes below zero)."""
    if not team.get("sup_stage"):
        return
    parent = supplier_of(career, team)
    if not parent:
        return
    wanted = team.get("wanted") or []
    mark = next((w for w in wanted if w.get("driver_id") == d["id"]), None)
    if not mark:
        return
    reward = float(mark.get("reward") or 0.0)
    paid = min(reward, max(0.0, parent["money"]))
    parent["money"] = round(parent["money"] - paid, 2)
    team["money"] = round(team["money"] + paid, 2)
    team["wanted"] = [w for w in wanted if w.get("driver_id") != d["id"]]
    line = (f"{parent['name']} paid ${paid:.2f}M WANTED reward to "
            f"{team['name']} for signing {d['name']}")
    if paid < reward:
        line += (f" (short of the ${reward:.2f}M reward — "
                 f"the parent's bank was low)")
    log_transfer(career, line)


def _wanted_pick(career, team, candidates):
    """v0.6: a supplied team's WANTED drivers get preference when a
    bot picks a signing — a WANTED driver within 1.0 rep of the best
    candidate wins the pick. v0.6.6: works for CUSTOMER teams too,
    same rules. A preference, not a hard rule: the reward is a cash
    bounty (it never changes the driver's rep or rating), so the bot
    still judges the driver on their real stats and only prefers a
    WANTED driver when they are a reasonable fit (Matthew,
    2026-11-12)."""
    if not team.get("sup_stage") or not candidates:
        return None
    wanted_ids = {w.get("driver_id") for w in (team.get("wanted") or [])}
    wanted = [d for d in candidates if d["id"] in wanted_ids]
    if not wanted:
        return None
    best_rep = max(d["rep"] for d in candidates)
    fits = [d for d in wanted if d["rep"] >= best_rep - 1.0]
    if not fits:
        return None
    fits.sort(key=lambda d: (-d["rep"], d["salary"], d["name"]))
    return fits[0]


def _is_threat(career, supplier, customer):
    """v0.7.3: a customer is 'becoming a threat' to its supplier
    when it is within 40 constructors' points of the supplier, OR
    within 1 constructors' position, OR in the frontrunner band
    (top 4). Standings-visible info only — never car perf (players
    can't see it unless the chart is on)."""
    cus_pos = constructor_pos(career, customer["id"])
    sup_pos = constructor_pos(career, supplier["id"])
    if cus_pos <= 4:
        return True
    if abs(cus_pos - sup_pos) <= 1:
        return True
    if abs(customer["points"] - supplier["points"]) <= 40:
        return True
    return False


def _junior_customer_factor(career, customer):
    """v0.8.1: how willing a customer is to become a junior team —
    from their constructors' position and recent trend (standings-
    visible only, never car perf). A top-4 customer basically never
    becomes a junior (x0.05); the factor rises the further back they
    finish (x0.2 at P5 up to x1.0 at P9+). A customer climbing 2+
    places over the last 4 races is even less likely (they are on the
    way up). Used by the bot's acceptance and by the supplier's
    offer gate, so the same rule decides both ends."""
    pos = constructor_pos(career, customer["id"])
    factor = max(0.05, min(1.0, (pos - 4) * 0.2))
    series = _season_positions_by_round(career)
    if len(series) >= 2:
        back = series[-4] if len(series) >= 4 else series[0]
        climb = back.get(customer["id"], series[-1][customer["id"]]) \
            - series[-1][customer["id"]]
        if climb >= 2:
            factor *= 1.0 / (1.0 + 0.25 * climb)
    return factor


def supply_saturation_factor(career, supplier):
    """v0.9.5 item 4: the more teams a parent already supplies
    (customers + junior together), the less interested a bot is in
    being supplied by them — a probability, never a hard cap. At 4
    supplied teams the factor is ~0.29, so a bot will most likely
    reject but can still accept."""
    n = len(supplied_teams(career, supplier))
    return 1.0 / (1.0 + 0.6 * n)


def relation_quality(career, customer):
    """v0.9.5 item 4: how good a customer views its parent — team
    reputation (40%), donations received during the tie (35%:
    frequency + total), and the length of the tie in seasons
    (25%). 0..1; 0 when the team has no supplier."""
    supplier = supplier_of(career, customer)
    if not supplier:
        return 0.0
    rep_part = max(0.0, min(1.0, team_rep_of(supplier) / 100.0))
    count = int(customer.get("relation_donations_count") or 0)
    total = float(customer.get("relation_donations_total") or 0.0)
    donation_part = 0.5 * min(1.0, count / 4.0) + 0.5 * min(1.0, total / 8.0)
    since = customer.get("relation_since_year")
    seasons = 1
    if since:
        seasons = max(1, int(career.get("year") or since) - int(since) + 1)
    tie_part = min(1.0, seasons / 4.0)
    return 0.40 * rep_part + 0.35 * donation_part + 0.25 * tie_part


def _is_weak_team(career, team):
    """v0.9.5 item 4: a backmarker / weak-midfield team — perf in
    the bottom half of the grid. The relation-quality stay bonus
    only applies while the customer is still weak; a strong
    customer wants independence."""
    perfs = sorted(t["perf"] for t in career["teams"])
    if not perfs:
        return False
    median = perfs[len(perfs) // 2]
    return float(team.get("perf") or 0.0) <= median


def _bot_proposal_accept_p(career, proposal):
    """The probability a bot target accepts this proposal — the
    formation rule from bot_accepts_proposal, exposed so the
    v0.9.7 counter-edit logic can tell a marginal bot (which may
    haggle) from a clearly happy one (which just accepts). For
    renew, the rule-based branches map to 1.0 / 0.0 / the quality
    roll; end/downgrade are not editable and return 0.5."""
    target = get_team(career, proposal["target_team_id"])
    supplier = get_team(career, proposal["supplier_team_id"])
    customer = get_team(career, proposal["customer_team_id"])
    if not target or not supplier or not customer:
        return 0.0
    kind = proposal["kind"]
    poor = lambda t: t["money"] < BOT_POOR_MONEY
    if kind in ("customer", "junior"):
        if kind == "junior" and junior_team_of(career, supplier) is not None:
            return 0.0
        if target["id"] == customer["id"]:
            cus_pos = constructor_pos(career, customer["id"])
            sup_pos = constructor_pos(career, supplier["id"])
            p = 0.75
            if cus_pos < sup_pos:
                p *= 1.0 / (1.0 + 0.5 * (sup_pos - cus_pos))
            if sup_pos > 4:
                p *= 1.0 / (1.0 + 0.25 * (sup_pos - 4))
            p *= proposal_rep_factor(team_rep_of(supplier))
            p *= supply_saturation_factor(career, supplier)
            if poor(target):
                p = min(0.95, p * 1.25)
            if kind == "junior":
                p *= _junior_customer_factor(career, customer)
            return p
        p = 0.75
        if _is_threat(career, supplier, customer):
            p *= 0.35
        p *= proposal_rep_factor(team_rep_of(customer))
        pull = supply_pull(supplier)
        if pull > 0:
            p = min(0.97, p * (1.0 + 0.6 * pull))
        if poor(customer):
            p = min(0.95, p * 1.25)
        return p
    if kind == "renew":
        within = abs(supplier["perf"] - customer["perf"]) <= BOT_PERF_WINDOW
        if target["id"] == customer["id"]:
            if within or poor(target):
                return 1.0
            if _is_weak_team(career, customer):
                return 0.25 + 0.65 * relation_quality(career, customer)
            return 0.0
        return 1.0 if within else 0.0
    return 0.5


def bot_accepts_proposal(career, proposal, rng=None):
    """v0.6: a bot target's decision on a pending relation proposal.
    The spec's bot rule, with the roles made explicit (see
    propose_relation): for a formation the proposer is the would-be
    supplier and the target is the would-be customer/junior, and the
    target decides as whichever side it would be.
    v0.7.3: a formation decision is a PROBABILITY built from
    standings-visible info only — never car perf (players can't see
    it unless the chart is on), and never a hard threshold:
    - as the customer-to-be: less likely to accept being supplied
      when you are BEATING the supplier in the constructors'
      (the further ahead, the less likely), when the supplier is
      not a frontrunner (top 4 — the further back, the less
      likely), or when the supplier has a bad team reputation
      (proposal_rep_factor: 1.0 at rep 25, 0.4 at rep 0). A poor
      customer-to-be (under $5M) is more likely to accept the help.
    - as the supplier: less likely to accept supplying when the
      customer is becoming a threat (see _is_threat) or has a bad
      team reputation. A poor customer is more likely to be taken
      on (they need the help).
    - end / downgrade / renew keep the old rule (expired, or the
      other side much weaker)."""
    target = get_team(career, proposal["target_team_id"])
    supplier = get_team(career, proposal["supplier_team_id"])
    customer = get_team(career, proposal["customer_team_id"])
    if not target or not supplier or not customer:
        return False
    kind = proposal["kind"]
    poor = lambda t: t["money"] < BOT_POOR_MONEY
    much_weaker = lambda other, me: other["perf"] < me["perf"] - BOT_PERF_WINDOW
    rng = rng or random
    if kind in ("customer", "junior"):
        if kind == "junior" and junior_team_of(career, supplier) is not None:
            return False
        return rng.random() < _bot_proposal_accept_p(career, proposal)
    if kind in ("end", "downgrade"):
        expired = (customer.get("relation_years") or 0) <= 0
        other = supplier if target["id"] == customer["id"] else customer
        # v0.9.5 item 4: a weak customer with a good parent wants
        # to STAY supplied — it turns down ending the deal.
        if (target["id"] == customer["id"] and not expired
                and _is_weak_team(career, customer)
                and relation_quality(career, customer) >= 0.55):
            return False
        return expired or much_weaker(other, target)
    if kind == "renew":
        within = lambda a, b: abs(a["perf"] - b["perf"]) <= BOT_PERF_WINDOW
        if target["id"] == customer["id"]:
            if within(supplier, target) or poor(target):
                return True
            # v0.9.5 item 4: relation quality — a weak customer
            # whose parent treats it well renews even when the
            # parent has drifted out of the perf window.
            if _is_weak_team(career, customer):
                return rng.random() < 0.25 + 0.65 * relation_quality(
                    career, customer)
            return False
        return within(customer, supplier)
    return False


def bot_spontaneous_donations(career, rng=None):
    """v0.7.3: a bot parent may SPONTANEOUSLY donate to a supplied
    team that is struggling (bottom half of the constructors') and
    has a good reputation — no request needed. A small per-round
    probability; the amount scales with the customer's need and the
    parent's surplus (the parent keeps at least $5M). Reputation
    tiers for the CUSTOMER: low rep (under 30) → the parent will
    not willingly donate (probability ~0); mid rep (30-69) → low
    chance; high rep (70+) → low chance plus a slight donation-size
    boost on top of the amount the need/surplus system computes.
    Returns the list of (parent, customer, amount) donations made.
    Called once per race weekend, after bot_post_race — it does NOT
    replace the existing ai_act poverty donation (a rich parent
    giving $1-2M to its poorest supplied team under $5M)."""
    rng = rng or random
    n = len(career["teams"])
    if n < 2:
        return []
    made = []
    for parent in career["teams"]:
        if not parent.get("is_ai"):
            continue
        supplied = supplied_teams(career, parent)
        if not supplied:
            continue
        surplus = parent["money"] - BOT_POOR_MONEY
        if surplus <= 0:
            continue
        for customer in supplied:
            pos = constructor_pos(career, customer["id"])
            if pos <= n // 2:
                continue  # only a struggling customer (bottom half)
            rep = team_rep_of(customer)
            if rep < 30:
                continue  # low rep: the parent will not willingly donate
            # Need: how far below $5M the customer sits (0..1).
            need = max(0.0, min(1.0, (BOT_POOR_MONEY - customer["money"])
                                 / BOT_POOR_MONEY))
            if need <= 0:
                continue
            # Small per-round chance, higher when the customer is
            # needier and better reputed (mid rep ~0.06, high rep
            # ~0.12 at full need).
            rep_factor = 0.5 if rep < 70 else 1.0
            p = 0.12 * need * rep_factor
            if rng.random() >= p:
                continue
            amount = round(min(3.0, surplus * 0.05) * need, 2)
            if rep >= 70:
                amount = round(amount * 1.1, 2)  # high rep: slight boost
            amount = min(amount, surplus)
            if amount < 0.5:
                continue
            ok, _why = donate(career, parent["id"], customer["id"], amount)
            if ok:
                made.append((parent["id"], customer["id"], amount))
    return made


def bot_winter_relations(career, team, rng=None):
    """v0.6 bot parity for relationships, run for AI teams when a
    winter-break round opens (start_winter_break_round). Round 1
    only — proposals are made once per break, not every round:
    - renew a due relation the bot wants to keep (one per break);
    - a poor bot with no supplier asks the fastest team to supply it;
    - a bot supplier upgrades a close customer to junior when it has
      no junior yet;
    - a bot parent marks its best available market driver WANTED
      ($1.0M) for its junior team — or for a customer when it has no
      junior (v0.6.6: WANTED works for customers too, same rules).
    Proposals to a bot target are decided on the spot (see
    propose_relation); proposals to a human stay pending for the
    human to answer. (v0.6.6: the research cap is gone entirely —
    bot parents no longer set one.)"""
    rng = rng or random
    if career.get("wb_round") != 1:
        return
    # Renewals — the first due relation this team is in, if the bot
    # wants to keep it (partner within 60 perf, or the customer is poor).
    rels = []
    if team.get("sup_stage", 0) > 0:
        supplier = supplier_of(career, team)
        if supplier:
            rels.append((supplier, team))
    for supplied in supplied_teams(career, team):
        rels.append((team, supplied))
    for supplier, customer in rels:
        if (customer.get("relation_years") or 0) <= 0:
            keep = (abs(supplier["perf"] - customer["perf"]) <= BOT_PERF_WINDOW
                    or customer["money"] < BOT_POOR_MONEY)
            # v0.9.5 item 4: a weak customer with a good parent
            # wants to renew even outside the perf window; a
            # supply-loving parent pushes renewals too.
            if not keep and _is_weak_team(career, customer) \
                    and relation_quality(career, customer) >= 0.5:
                keep = True
            if not keep and team["id"] == supplier["id"] \
                    and supply_pull(team) > 0:
                keep = True
            if keep:
                other = supplier if team["id"] == customer["id"] else customer
                propose_relation(career, team["id"], other["id"], "renew",
                                 supplier_team_id=supplier["id"], years=2,
                                 rng=rng)
                break
    # A poor bot with no supplier asks the fastest team to supply it.
    if team.get("sup_stage", 0) == 0 and team["money"] < BOT_POOR_MONEY:
        others = [t for t in career["teams"] if t["id"] != team["id"]]
        if others:
            best = max(others, key=lambda t: (t["perf"], t["name"]))
            propose_relation(career, team["id"], best["id"], "customer",
                             supplier_team_id=best["id"], years=2, rng=rng)
    # v0.9.5 item 3: a bot that loves supplying others actively
    # offers supply to an independent team (the weakest by
    # standings), with a chance scaled by aggression. Saturation
    # still applies on the receiving side.
    pull = supply_pull(team)
    if pull > 0 and team.get("sup_stage", 0) == 0 \
            and not team.get("supplier_id") \
            and len(supplied_teams(career, team)) < 4:
        candidates = [t for t in career["teams"]
                      if t["id"] != team["id"]
                      and t.get("sup_stage", 0) == 0
                      and not supplied_teams(career, t)
                      and relation_cooldown_left(career, team["id"], t["id"]) <= 0]
        if candidates and rng.random() < 0.25 + 0.7 * pull:
            target = max(candidates,
                         key=lambda t: (constructor_pos(career, t["id"]),
                                        t["name"]))
            propose_relation(career, team["id"], target["id"], "customer",
                             supplier_team_id=team["id"], years=2, rng=rng)
    # A bot supplier upgrades a customer to junior (one junior max).
    # v0.8.1: a top-4 customer is never offered junior status, and a
    # customer climbing 2+ places over the last 4 races is skipped
    # too — the offer weighs the customer's constructors' position
    # and trend, not just how close their car is. Among the eligible
    # customers the pick is a weighted random draw (worse position =
    # more likely), so different careers promote different teams
    # instead of always the same one (McLaren to Mercedes, Haas to
    # Ferrari).
    if junior_team_of(career, team) is None:
        series = _season_positions_by_round(career)
        eligible = []
        for t in supplied_teams(career, team):
            if t.get("sup_stage") != 1:
                continue
            if abs(t["perf"] - team["perf"]) > BOT_PERF_WINDOW:
                continue
            if constructor_pos(career, t["id"]) < 5:
                continue
            if len(series) >= 2:
                back = series[-4] if len(series) >= 4 else series[0]
                climb = back.get(t["id"], series[-1][t["id"]]) \
                    - series[-1][t["id"]]
                if climb >= 2:
                    continue
            eligible.append(t)
        if eligible:
            weights = [constructor_pos(career, t["id"]) - 4
                       for t in eligible]
            total = sum(weights)
            pick = eligible[-1]
            roll = rng.random() * total
            acc = 0.0
            for t, w in zip(eligible, weights):
                acc += w
                if roll < acc:
                    pick = t
                    break
            propose_relation(career, team["id"], pick["id"], "junior",
                             supplier_team_id=team["id"], years=2, rng=rng)
    # Parent duties: a WANTED mark for the junior team — or for a
    # customer when there is no junior (v0.6.6: WANTED works for
    # customers too, same rules).
    junior = junior_team_of(career, team)
    mark_target = junior
    if mark_target is None:
        customers = [t for t in supplied_teams(career, team)
                     if t.get("sup_stage") == 1]
        if customers:
            customers.sort(key=lambda t: (-t["perf"], t["name"]))
            mark_target = customers[0]
    if mark_target is not None:
        wanted = mark_target.get("wanted") or []
        if len(wanted) < MAX_WANTED and team["money"] >= 1.0:
            marked = {w.get("driver_id") for w in wanted}
            pool = [d for d in career["drivers"]
                    if d["status"] in ("free", "f2") and d["id"] not in marked]
            if pool:
                pool.sort(key=lambda d: (-d["rep"], d["salary"], d["name"]))
                set_wanted(career, team["id"], pool[0]["id"], 1.0,
                           mark_target["id"])


def add_academy_driver(career, team_id, driver_id):
    """v0.4.2: add an unsigned driver (free agent or F2, aged 25 or
    under) to a team's Driver Academy. There is NO hard cap on
    academy size — the first 3 are free, and every driver beyond
    that costs an exponential fine per race (see
    academy_fine_per_race). The team pays 1/3 of the driver's
    salary per season (salary/36 after each race). The driver keeps
    their status (they still race in F2 / sit in the pool); the
    academy is an affiliation on top. Allowed between races and
    during the winter break. A driver already in an academy (any
    team's) cannot be added to another."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    d = get_driver(career, driver_id)
    if not d or d["status"] not in ("free", "f2"):
        return False, "Only unsigned drivers (free agents or F2) can join an academy."
    if d.get("academy_team_id"):
        other = get_team(career, d["academy_team_id"])
        return False, (f"{d['name']} is already in "
                       f"{other['name'] if other else 'an'}'s academy.")
    if d["age"] > ACADEMY_MAX_JOIN_AGE:
        return False, (f"Academy drivers must be {ACADEMY_MAX_JOIN_AGE} or under "
                       f"to join — {d['name']} is {d['age']}.")
    d["academy_team_id"] = team["id"]
    cost = round(d["salary"] / 3.0, 2)
    fine = academy_fine_per_race(career, team)
    note = ""
    if fine > 0:
        n = len(team_academy_drivers(career, team))
        note = (f" — this is academy driver #{n}, so the team now pays "
                f"a ${fine:.2f}M/race academy fine on top.")
    log_transfer(career, 
        f"{d['name']} joined {team['name']}'s Driver Academy")
    return True, (f"{d['name']} joined {team['name']}'s Driver Academy ✓ "
                  f"(costs ${cost:.2f}M/season — 1/3 of salary){note}")


def release_academy_driver(career, team_id, driver_id):
    """v0.4.2: release a driver from a team's Driver Academy — free,
    no fee. The driver keeps their status (F2 / free agent) and can
    be signed by anyone afterwards, academy-free."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    d = get_driver(career, driver_id)
    if not d or d.get("academy_team_id") != team["id"]:
        return False, "That driver is not in your academy."
    d["academy_team_id"] = None
    log_transfer(career, 
        f"{d['name']} left {team['name']}'s Driver Academy")
    return True, f"{d['name']} released from {team['name']}'s academy ✓"


def release_driver(career, team_id, driver_id):
    """v0.4.3: release (drop) a main or T&R driver — breaking their
    contract costs EXACTLY what breaking a main driver's contract
    costs (break_fee_for_driver: rounds_remaining x salary/12 +
    $2.0M, where rounds_remaining = rounds left this season +
    (years left after this season x 12)). The fee is shown upfront
    in the Drivers tab and charged on confirm. The driver becomes a
    free agent and KEEPS their championship points/wins/best finish;
    the points they scored FOR this team stay with the team (banked
    into points_kept — the same real-F1 rule as a replacement, see
    _release_driver). A main driver's seat becomes empty; a T&R
    driver just leaves the roster. Logged in Transfers. v0.6.5:
    allowed in the winter break too (Matthew: teams could not drop
    a driver there at all) — the fee uses the winter-break
    rounds_remaining (contract_left x 12 rounds, the full remaining
    contract), shown upfront the same way. An emptied main seat can
    then be filled with winter-break offers, or auto-fills at season
    start like any other empty seat."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if career.get("phase") not in ("round", "winter_break"):
        return False, "You can only release drivers between races."
    d = get_driver(career, driver_id)
    if not d or d.get("team_id") != team["id"] \
            or d.get("status") not in ("f1", "tr"):
        return False, "That driver is not one of your main or T&R drivers."
    # v0.7.1: an ill driver cannot be released while they recover —
    # their seat is being kept for them (their substitute covers it).
    if d.get("ill_until_round"):
        return False, (f"{d['name']} is {d.get('ill_label') or 'ill'} and "
                       f"cannot be released while they recover.")
    if junior_lock_active(career, d):
        return False, _junior_lock_refusal(career, team, d)
    fee = break_fee_for_driver(career, d)
    if fee > team["money"]:
        return False, f"Need ${fee:.2f}M to release {d['name']}."
    was_main = d["status"] == "f1"
    team["money"] -= fee
    if was_main:
        if team["driver1_id"] == d["id"]:
            team["driver1_id"] = None
        if team["driver2_id"] == d["id"]:
            team["driver2_id"] = None
    _release_driver(career, d, team)
    d["status"] = "free"
    _recompute_team_points(career, team)
    log_transfer(career, 
        f"{d['name']} released by {team['name']} (${fee:.2f}M break fee)")
    return True, f"{d['name']} released ✓ — ${fee:.2f}M break fee"


def swap_main_tr(career, team_id, seat, tr_driver_id):
    """v0.4: swap a main driver with a T&R driver — instant,
    between races (not during a race weekend; winter break too).
    v1.0.2: a swap costs a $0.25M fee (SWAP_FEE), charged to the
    team — bots pay it too. Like other charges it may take the
    team negative (interest then applies); it never blocks. The
    two simply swap
    roles: the main driver becomes T&R (keeping their contract and
    championship points), the T&R driver takes the main seat.
    Points rule (same as v0.2.1): the outgoing main driver's
    team_points are banked into the team's points_kept; the incoming
    driver starts with team_points 0 for this team; championship
    points/wins/best finish always follow the driver."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if career.get("phase") not in ("round", "winter_break"):
        return False, "You can only swap drivers between races."
    if seat not in (1, 2):
        return False, "Seat must be 1 or 2."
    slot = "driver1_id" if seat == 1 else "driver2_id"
    main = get_driver(career, team[slot]) if team[slot] else None
    if not main:
        return False, f"Seat {seat} is empty — promote a T&R driver instead."
    tr = get_driver(career, tr_driver_id)
    if not tr or tr.get("status") != "tr" or tr.get("team_id") != team["id"]:
        return False, "That driver is not one of your T&R drivers."
    # v0.7.1: an ill driver sitting in T&R cannot be swapped into a
    # race seat — they are recovering, not available to race.
    if tr.get("ill_until_round"):
        return False, (f"{tr['name']} is {tr.get('ill_label') or 'ill'} "
                       f"and cannot race until Round {tr['ill_until_round'] + 1}.")
    # v0.7.4: a T&R driver still racing in F2 (f2_tr) can only take
    # a main seat once their F2 season is over (the winter break) —
    # EXCEPT as an illness substitute: standing in for an ill driver
    # is the one in-season F1 race they may do. Here the seat is
    # occupied, so the swap is a stand-in only when the outgoing
    # main driver is themselves standing in for an ill driver
    # (same rule as promote_tr_to_main, v0.7.3).
    is_ill_standin = bool(main.get("ill_sub_for"))
    if not is_ill_standin:
        for drv in (main, tr):
            if junior_lock_active(career, drv):
                return False, _junior_lock_refusal(career, team, drv)
    if not is_ill_standin and junior_lock_active(career, tr):
        return False, _junior_lock_refusal(career, team, tr)
    if tr.get("f2_tr") and career.get("phase") != "winter_break" \
            and not is_ill_standin:
        return False, (f"{tr['name']} is still racing in F2 — they can "
                       f"only take a main seat once the F2 season ends "
                       f"(the winter break), unless they are standing in "
                       f"for an ill driver.")
    if tr.get("f2_tr") and career.get("phase") == "winter_break":
        # Leaving F2 for the main seat: the F2 tally must not carry
        # into F1 (same reset as promote_tr_to_main).
        tr["f2_tr"] = False
        tr["points"] = 0
        tr["season_wins"] = 0
        tr["season_podiums"] = 0
        tr["best_pos"] = None
        tr["best_finish_round"] = None
        tr["finish_sum"] = 0
        tr["finish_count"] = 0
        tr["f1_points"] = 0
        tr["f1_wins"] = 0
        tr["f1_podiums"] = 0
        tr["f1_best_pos"] = None
        tr["f1_best_finish_round"] = None
    # Outgoing main driver: bank their per-team points (real F1),
    # keep their contract and championship tally, become T&R.
    team["points_kept"] = team.get("points_kept", 0) + main.get("team_points", 0)
    main["team_points"] = 0
    main["last_team_id"] = None
    main["status"] = "tr"
    # Incoming T&R driver: take the seat, fresh per-team tally.
    tr["team_points"] = 0
    tr["last_team_id"] = None
    if not tr.get("f2_tr"):
        # A normal T&R driver becomes a main driver. An illness
        # stand-in still racing F2 stays a T&R driver (status "tr",
        # f2_tr) and only holds the seat while the ill driver is
        # out — restore_ill_driver sends them back (same pattern as
        # promote_tr_to_main).
        tr["status"] = "f1"
    team[slot] = tr["id"]
    # v0.7.1: if the outgoing main driver was a substitute standing
    # in for an ill driver, the stand-in role passes to the incoming
    # driver — the ill driver still needs someone in their seat.
    sub_for = main.get("ill_sub_for")
    sub_from = main.get("ill_sub_from")
    if sub_for:
        main["ill_sub_for"] = None
        main["ill_sub_from"] = None
        tr["ill_sub_for"] = sub_for
        tr["ill_sub_from"] = sub_from
        ill = get_driver(career, sub_for)
        if ill:
            ill["ill_sub_id"] = tr["id"]
    _recompute_team_points(career, team)
    # v1.0.2: the $0.25M swap fee.
    team["money"] = round(float(team["money"]) - SWAP_FEE, 2)
    log_transfer(career,
        f"{tr['name']} swapped with {main['name']} at {team['name']} "
        f"(${SWAP_FEE:.2f}M swap fee)")
    if tr.get("f2_tr"):
        # An illness stand-in still racing F2: they hold the seat
        # only while the ill driver is out.
        return True, (f"{tr['name']} swapped with {main['name']} ✓ "
                      f"({tr['name']} is standing in for Seat {seat}, "
                      f"{main['name']} is Test & Reserve; "
                      f"${SWAP_FEE:.2f}M swap fee)")
    return True, (f"{tr['name']} swapped with {main['name']} ✓ "
                  f"({tr['name']} is now Seat {seat}, {main['name']} is "
                  f"Test & Reserve; ${SWAP_FEE:.2f}M swap fee)")


def promote_tr_to_main(career, team_id, tr_driver_id, seat):
    """v0.4: promote one of the team's own T&R drivers into an empty
    main seat — free, keeps their contract. Used by the winter-break
    auto-fill (and by a manager with an empty seat mid-season)."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if seat not in (1, 2):
        return False, "Seat must be 1 or 2."
    slot = "driver1_id" if seat == 1 else "driver2_id"
    if team[slot]:
        return False, f"Seat {seat} is not empty."
    tr = get_driver(career, tr_driver_id)
    if not tr or tr.get("status") != "tr" or tr.get("team_id") != team["id"]:
        return False, "That driver is not one of your T&R drivers."
    # v0.7.1: an ill driver sitting in T&R cannot be promoted into
    # a race seat — they are recovering, not available to race.
    if tr.get("ill_until_round"):
        return False, (f"{tr['name']} is {tr.get('ill_label') or 'ill'} "
                       f"and cannot race until Round {tr['ill_until_round'] + 1}.")
    # v0.7.3: a T&R driver still racing in F2 (f2_tr) can only take
    # a main seat once their F2 season is over (the winter break) —
    # EXCEPT as an illness substitute: standing in for an ill driver
    # is the one in-season F1 race they may do. The seat is empty
    # here (checked above), so any ill driver on this team who owns
    # this seat makes the promotion a stand-in — even when their
    # recorded substitute is stale (released or poached away).
    is_ill_standin = any(
        d.get("team_id") == team["id"] and d.get("ill_until_round")
        and d.get("ill_seat") == seat
        for d in career["drivers"])
    if tr.get("f2_tr") and career.get("phase") != "winter_break" \
            and not is_ill_standin:
        return False, (f"{tr['name']} is still racing in F2 — they can "
                       f"only take a main seat once the F2 season ends "
                       f"(the winter break), unless they are standing in "
                       f"for an ill driver.")
    if tr.get("f2_tr") and career.get("phase") == "winter_break":
        # Leaving F2 for the main seat: the F2 tally must not carry
        # into F1 (it was already reset at the rollover, but clear
        # it here so the promotion is safe on its own).
        tr["f2_tr"] = False
        tr["points"] = 0
        tr["season_wins"] = 0
        tr["season_podiums"] = 0
        tr["best_pos"] = None
        tr["best_finish_round"] = None
        tr["finish_sum"] = 0
        tr["finish_count"] = 0
        tr["f1_points"] = 0
        tr["f1_wins"] = 0
        tr["f1_podiums"] = 0
        tr["f1_best_pos"] = None
        tr["f1_best_finish_round"] = None
    tr["team_points"] = 0
    tr["last_team_id"] = None
    if not tr.get("f2_tr"):
        # A normal T&R driver becomes a main driver. An illness
        # stand-in still racing F2 stays a T&R driver (status "tr",
        # f2_tr) and only holds the seat while the ill driver is
        # out — restore_ill_driver sends them back. Their F1
        # results go in the f1_* fields.
        tr["status"] = "f1"
    team[slot] = tr["id"]
    # v0.7.1: if this empty seat belongs to an ill driver whose
    # substitute is not yet recorded (an empty ill seat — e.g. their
    # substitute was released), the promoted driver becomes the
    # stand-in, so the ill driver's return still finds them.
    for d in career["drivers"]:
        if (d.get("team_id") == team["id"] and d.get("ill_until_round")
                and d.get("ill_seat") == seat and not d.get("ill_sub_id")):
            d["ill_sub_id"] = tr["id"]
            tr["ill_sub_for"] = d["id"]
            tr["ill_sub_from"] = "tr"
            break
    _recompute_team_points(career, team)
    log_transfer(career, 
        f"{tr['name']} promoted to a race seat at {team['name']}")
    return True, f"{tr['name']} promoted to Seat {seat} at {team['name']} ✓"


def _driver_slot(career, team, d):
    """The slot a driver holds on a team: ("seat", 1 | 2) for a main
    driver, ("tr", None) for a Test & Reserve driver, ("academy",
    None) for an academy junior — or None when the driver holds no
    slot on that team."""
    if d.get("team_id") == team["id"]:
        if d.get("status") == "f1":
            if team.get("driver1_id") == d["id"]:
                return ("seat", 1)
            if team.get("driver2_id") == d["id"]:
                return ("seat", 2)
        elif d.get("status") == "tr":
            return ("tr", None)
    if d.get("academy_team_id") == team["id"] and d.get("status") in ("free", "f2"):
        return ("academy", None)
    return None


def _detach_driver(career, d, team, slot):
    """Take a driver out of their slot on a team, without putting
    them anywhere yet. A driver leaving a main seat banks the points
    they scored FOR this team (real F1, like _release_driver) and
    their last team is recorded; a T&R driver just leaves the
    roster; an academy junior leaves the academy. Championship
    points/wins/best finish always follow the driver."""
    if slot is None:
        return
    kind = slot[0]
    if kind == "seat":
        team["points_kept"] = team.get("points_kept", 0) + d.get("team_points", 0)
        d["team_points"] = 0
        d["last_team_id"] = team["id"]
        # v0.7.1: record the slot they held, for the winter-break
        # re-sign offer.
        d["last_slot"] = "seat1" if team.get("driver1_id") == d["id"] else "seat2"
        if team.get("driver1_id") == d["id"]:
            team["driver1_id"] = None
        if team.get("driver2_id") == d["id"]:
            team["driver2_id"] = None
    elif kind == "tr":
        d["team_points"] = 0
        d["last_team_id"] = team["id"]
        # v0.7.1: record the slot they held, for the winter-break
        # re-sign offer.
        d["last_slot"] = "tr"
    elif kind == "academy":
        d["academy_team_id"] = None
    d["team_id"] = None


def _attach_driver(career, d, team, slot):
    """Put a driver into a slot on a team: ("seat", 1 | 2), ("tr",
    None) or ("academy", None). A driver entering a main seat or
    T&R starts with a fresh per-team tally; an academy junior
    promoted to a race seat signs a 2-year contract (the default
    signing length) on their existing salary. Signing a main or T&R
    contract ends the academy affiliation, wherever it was."""
    kind = slot[0]
    if kind in ("seat", "tr"):
        # v0.7.3: an F2 driver joining as T&R keeps racing F2
        # (f2_tr — their F2 tally stays in the plain fields); an F2
        # driver joining a MAIN seat leaves F2 (the F2 tally is
        # cleared and must not carry into F1). Callers must refuse
        # a mid-season main-seat move first (see
        # promote_junior_driver) — this only handles the state.
        if d.get("status") == "f2" or d.get("f2_tr"):
            if kind == "tr":
                d["f2_tr"] = True
                d.setdefault("f1_points", 0)
                d.setdefault("f1_wins", 0)
                d.setdefault("f1_podiums", 0)
                d.setdefault("f1_best_pos", None)
                d.setdefault("f1_best_finish_round", None)
            else:
                d["f2_tr"] = False
                d["points"] = 0
                d["season_wins"] = 0
                d["season_podiums"] = 0
                d["best_pos"] = None
                d["best_finish_round"] = None
                d["finish_sum"] = 0
                d["finish_count"] = 0
                d["f1_points"] = 0
                d["f1_wins"] = 0
                d["f1_podiums"] = 0
                d["f1_best_pos"] = None
                d["f1_best_finish_round"] = None
    if kind == "seat":
        team["driver1_id" if slot[1] == 1 else "driver2_id"] = d["id"]
        d["status"] = "f1"
        d["team_id"] = team["id"]
        d["team_points"] = 0
        d["last_team_id"] = None
        # v0.7.1: a fresh slot, so the slot they held on their old
        # team no longer applies.
        d["last_slot"] = None
        d["academy_team_id"] = None
        if not d.get("contract_left"):
            d["contract_left"] = 2
    elif kind == "tr":
        d["status"] = "tr"
        d["team_id"] = team["id"]
        d["team_points"] = 0
        d["last_team_id"] = None
        # v0.7.1: a fresh slot, so the slot they held on their old
        # team no longer applies.
        d["last_slot"] = None
        d["academy_team_id"] = None
        if not d.get("contract_left"):
            d["contract_left"] = 2
    elif kind == "academy":
        d["status"] = "free"
        d["team_id"] = None
        d["last_team_id"] = team["id"]
        d["academy_team_id"] = team["id"]
    # v0.8.0: a seat/T&R move is a team change (junior promotions
    # move a driver between the parent and the junior team) — the
    # happiness/loyalty relation with the new team resets or
    # averages, like a signing. Academy moves are affiliations, not
    # contracts, so they do not touch the relation.
    if kind in ("seat", "tr"):
        apply_signing_relation(career, d, team["id"])


def promote_junior_driver(career, parent_team_id, junior_driver_id,
                          target, swap_driver_id=None):
    """v0.6.6: the parent team takes a driver from its junior team
    into a main seat or T&R, any time (season or winter break),
    with NO contract break fee. Two modes:
    - STRAIGHT: the target main seat is empty (or the target is T&R,
      which has no seat limit) — the junior driver moves straight in
      and their old slot on the junior team empties.
    - SWAP: the target main seat is occupied — the occupant (or the
      parent driver named by swap_driver_id, a main or T&R driver)
      goes to the junior team and takes the junior driver's slot.
    The junior driver may be a main driver, a T&R driver, or an
    academy junior of the junior team — the parent effectively has
    four main seats instead of two. Contracts move with the driver;
    a driver leaving a main seat banks their per-team points with
    the old team (real F1, like swap_main_tr); a driver entering a
    main seat starts at 0 for the new team. target is ("seat", 1|2)
    or ("tr", None)."""
    parent = get_team(career, parent_team_id)
    if not parent:
        return False, "No such team."
    junior = junior_team_of(career, parent)
    if junior is None:
        return False, "You don't supply a junior team — promotions are for your junior team's drivers."
    if career.get("phase") not in ("round", "winter_break"):
        return False, "You can only promote drivers between races."
    if not (isinstance(target, (tuple, list)) and len(target) == 2):
        return False, "Pick a main seat or T&R for the driver."
    kind, seat = target[0], target[1]
    if kind == "seat":
        if seat not in (1, 2):
            return False, "Seat must be 1 or 2."
    elif kind != "tr":
        return False, "Target must be a main seat or T&R."
    d = get_driver(career, junior_driver_id)
    if not d:
        return False, "No such driver."
    # v0.7.1: an ill driver is recovering, not available to be
    # promoted — their seat is being kept for them at their own team.
    if d.get("ill_until_round"):
        return False, (f"{d['name']} is {d.get('ill_label') or 'ill'} and "
                       f"cannot be promoted while they recover.")
    junior_slot = _driver_slot(career, junior, d)
    if junior_slot is None:
        return False, "That driver is not one of your junior team's drivers."
    # The swap partner (only when the target seat is occupied).
    swap = None
    if kind == "seat":
        slot = "driver1_id" if seat == 1 else "driver2_id"
        occupant = get_driver(career, parent[slot]) if parent[slot] else None
        if occupant is not None:
            # v0.9.0 (7): the swap partner is ALWAYS the seat's
            # occupant — the old picker let the player name a
            # DIFFERENT driver (e.g. the Seat 2 driver for a Seat 1
            # move), and the occupant was then orphaned: _attach
            # overwrote the seat, leaving the occupant with status
            # "f1" and a team_id but no seat — the "disappearing"
            # driver. A swap_driver_id that is not the occupant is
            # refused outright now; the picker shows "Seat 1
            # (Name)" so the player always sees who they swap with.
            if swap_driver_id and swap_driver_id != occupant["id"]:
                return False, (f"The driver swapping out of Seat {seat} "
                               f"is {occupant['name']} — pick the seat, "
                               "not a different driver.")
            swap = occupant
    elif swap_driver_id:
        return False, "T&R has no seat limit — no swap is needed to move a driver there."
    # v0.7.3: a junior driver still racing in F2 (status "f2", or a
    # T&R driver still racing F2 — f2_tr) can only take a main seat
    # once their F2 season is over (the winter break); mid-season
    # they may only move to T&R. The same applies to the swap
    # partner going the other way into the junior team's main seat.
    if kind == "seat" and (d.get("status") == "f2" or d.get("f2_tr")) \
            and career.get("phase") != "winter_break":
        return False, (f"{d['name']} is still racing in F2 — they can "
                       f"only join {parent['name']} as Test & Reserve "
                       f"until the F2 season ends (main seats open in "
                       f"the winter break).")
    if (swap is not None and junior_slot[0] == "seat"
            and (swap.get("status") == "f2" or swap.get("f2_tr"))
            and career.get("phase") != "winter_break"):
        return False, (f"{swap['name']} is still racing in F2 — they "
                       f"cannot take a main seat at {junior['name']} "
                       f"until the F2 season ends.")
    # Move the junior driver out of their old slot.
    _detach_driver(career, d, junior, junior_slot)
    # The swap partner takes the junior driver's old slot.
    if swap is not None:
        swap_slot = _driver_slot(career, parent, swap)
        _detach_driver(career, swap, parent, swap_slot)
        _attach_driver(career, swap, junior, junior_slot)
    # The junior driver takes the target slot on the parent team.
    _attach_driver(career, d, parent,
                   ("seat", seat) if kind == "seat" else ("tr", None))
    _recompute_team_points(career, parent)
    _recompute_team_points(career, junior)
    target_label = f"Seat {seat}" if kind == "seat" else "Test & Reserve"
    # v1.0.2: a main<->T&R swap (junior T&R up, parent main down)
    # costs the $0.25M swap fee, paid by the parent team.
    swap_fee = SWAP_FEE if (swap is not None
                            and junior_slot[0] == "tr") else 0.0
    if swap_fee:
        parent["money"] = round(float(parent["money"]) - swap_fee, 2)
    if swap is not None:
        log_transfer(career,
            f"{d['name']} swapped with {swap['name']} — "
            f"{d['name']} to {parent['name']} ({target_label}), "
            f"{swap['name']} to {junior['name']}"
            + (f" (${swap_fee:.2f}M swap fee)" if swap_fee else ""))
        return True, (f"{d['name']} swapped with {swap['name']} ✓ "
                      f"({d['name']} is now {target_label} at "
                      f"{parent['name']})")
    log_transfer(career, 
        f"{d['name']} promoted from {junior['name']} to "
        f"{parent['name']} ({target_label})")
    return True, (f"{d['name']} promoted to {target_label} at "
                  f"{parent['name']} ✓")


def force_junior_lineup(career, parent_team_id, driver_id, target,
                        rng=None):
    """v0.9.0 (8): the parent team FORCES a driver transfer into/out
    of its junior team — skipping the junior team's own decision
    (if the parent opts not to force, the junior team decides for
    itself, as before). Costs a $0.5M BRIBE, paid TO the junior team;
    the junior team still pays the driver's salary from then on.
    Works on a HUMAN or a bot junior team (the junior team is never
    asked). target is ("seat", 1|2), ("tr", None) or ("release", None):
    - INTO: the driver (a free agent, an F2 driver, or one of the
      parent's own main/T&R drivers) moves into the junior team's
      seat/T&R slot. An occupant of that slot is released to free
      agents — v1.0.0 (Matthew 2026-12-21): that displaced driver
      is a forced drop, so the PARENT pays their normal contract
      break cost on top of the $0.5M force fee. An F2 driver can
      only take a MAIN seat in the winter break (same rule as
      promotions); T&R is fine mid-season.
    - OUT (release): a driver currently on the junior team is
      released to free agents. The parent pays the driver's normal
      contract break cost plus the $0.5M force fee to the junior
      team.
    A driver already on the junior team cannot be "forced in" to
    another junior slot (that is the junior team's own reshuffle) —
    pick Release to force them out. The driver is forced: no
    acceptance roll, no refusal. The junior team gets a notice and
    the move is logged in Transfers + Media."""
    parent = get_team(career, parent_team_id)
    if not parent:
        return False, "No such team."
    junior = junior_team_of(career, parent)
    if junior is None:
        return False, ("You don't supply a junior team — forcing a "
                       "lineup is for your junior team's drivers.")
    if career.get("phase") not in ("round", "winter_break"):
        return False, "You can only force a lineup between races."
    d = get_driver(career, driver_id)
    if not d:
        return False, "No such driver."
    # v0.7.1: an ill driver is recovering, not available to be moved.
    if d.get("ill_until_round"):
        return False, (f"{d['name']} is {d.get('ill_label') or 'ill'} and "
                       f"cannot be moved while they recover.")
    if not (isinstance(target, (tuple, list)) and len(target) == 2):
        return False, "Pick a seat, T&R, or Release for the driver."
    kind, seat = target[0], target[1]
    if kind == "seat" and seat not in (1, 2):
        return False, "Seat must be 1 or 2."
    if kind not in ("seat", "tr", "release"):
        return False, "Target must be a main seat, T&R, or Release."
    junior_slot = _driver_slot(career, junior, d)
    # v0.7.3: an F2 driver holding a T&R contract (f2_tr) is on the
    # team's T&R roster, but _driver_slot does not recognise them
    # (their status is "f2", not "tr") — treat them as T&R here.
    if junior_slot is None and d.get("f2_tr") \
            and d.get("team_id") == junior["id"]:
        junior_slot = ("tr", None)
    on_junior = junior_slot is not None and junior_slot[0] in ("seat", "tr")
    parent_slot = _driver_slot(career, parent, d)
    if parent_slot is None and d.get("f2_tr") \
            and d.get("team_id") == parent["id"]:
        parent_slot = ("tr", None)
    on_parent = parent_slot is not None and parent_slot[0] in ("seat", "tr")
    is_free_or_f2 = d.get("status") in ("free", "f2") \
        and not d.get("team_id")
    if kind == "release":
        if not on_junior:
            return False, (f"{d['name']} is not on {junior['name']} — "
                           "only a junior-team driver can be forced out.")
    else:
        if on_junior:
            return False, (f"{d['name']} is already on {junior['name']} — "
                           "pick Release to force them out, or pick a "
                           "driver from elsewhere to force in.")
        if not (on_parent or is_free_or_f2):
            return False, (f"{d['name']} is not available — pick a free "
                           "agent, an F2 driver, or one of your own drivers.")
        # v0.7.3: an F2 driver can only take a main seat once their
        # F2 season is over (the winter break); mid-season they may
        # only move to T&R.
        if kind == "seat" and (d.get("status") == "f2" or d.get("f2_tr")) \
                and career.get("phase") != "winter_break":
            return False, (f"{d['name']} is still racing in F2 — they can "
                           f"only join {junior['name']} as Test & Reserve "
                           "until the F2 season ends.")
    # The bill: $0.5M force fee to the junior team, plus the
    # contract break cost (paid by the parent) of any driver fully
    # dropped to free agency — the release target, or the seat
    # occupant displaced by a forced-in driver.
    dropped = None
    if kind == "release":
        dropped = d
    elif kind == "seat":
        slot_key = "driver1_id" if seat == 1 else "driver2_id"
        if junior[slot_key]:
            dropped = get_driver(career, junior[slot_key])
    break_fee = break_fee_for_driver(career, dropped) if dropped else 0.0
    # (No v1.0.2 swap fee here: a displaced occupant is dropped
    # to free agency with break cost paid, not swapped.)
    total_bill = round(JUNIOR_FORCE_BRIBE + break_fee, 2)
    if float(parent.get("money") or 0.0) < total_bill:
        return False, (f"This forced move costs ${total_bill:.2f}M "
                       f"(${JUNIOR_FORCE_BRIBE:.2f}M force fee"
                       + (f" + ${break_fee:.2f}M contract break cost "
                          f"for {dropped['name']}" if dropped else "")
                       + f") — {parent['name']} only has "
                       f"${float(parent.get('money') or 0.0):.2f}M.")
    parent["money"] = round(float(parent["money"]) - total_bill, 2)
    junior["money"] = round(float(junior["money"]) + JUNIOR_FORCE_BRIBE, 2)

    def _force_out(driver, team, slot):
        """Release a driver to free agents (the parent has already
        paid the break cost + force fee above — the bribe
        is the price). A T&R driver still racing in F2 goes back to
        plain F2; everyone else becomes a free agent."""
        _release_driver(career, driver, team)
        if team.get("driver1_id") == driver["id"]:
            team["driver1_id"] = None
        if team.get("driver2_id") == driver["id"]:
            team["driver2_id"] = None
        if driver.get("f2_tr"):
            driver["status"] = "f2"
            driver["f2_tr"] = False
        else:
            driver["status"] = "free"

    if kind == "release":
        _force_out(d, junior, junior_slot)
        _recompute_team_points(career, junior)
        log_transfer(career,
                     f"{d['name']} was forced out of {junior['name']} "
                     f"by {parent['name']} (released to free agents)")
        add_media_entry(
            career,
            f"{parent['name']} have forced {d['name']} out of "
            f"{junior['name']} — the driver is a free agent.",
            "transfer")
        add_team_notice(
            career, junior["id"],
            f"{parent['name']} forced {d['name']} out of your "
            "lineup (released to free agents). "
            f"${JUNIOR_FORCE_BRIBE:.2f}M bribe received.")
        return True, (f"{d['name']} was forced out of {junior['name']} "
                      f"(released to free agents) ✓ — "
                      f"${JUNIOR_FORCE_BRIBE:.2f}M bribe paid to "
                      f"{junior['name']}.")
    # INTO: free the target slot first (its occupant is released).
    displaced = None
    if kind == "seat":
        slot = "driver1_id" if seat == 1 else "driver2_id"
        occupant = get_driver(career, junior[slot]) if junior[slot] else None
        if occupant is not None:
            displaced = occupant
            _force_out(occupant, junior, ("seat", seat))
    # Detach the driver from where they are (a parent seat/T&R, or
    # nothing for a free/F2 driver).
    if on_parent:
        _detach_driver(career, d, parent, parent_slot)
    _attach_driver(career, d, junior,
                   ("seat", seat) if kind == "seat" else ("tr", None))
    _recompute_team_points(career, parent)
    _recompute_team_points(career, junior)
    target_label = f"Seat {seat}" if kind == "seat" else "Test & Reserve"
    log_transfer(career,
                 f"{d['name']} was forced into {junior['name']} by "
                 f"{parent['name']} ({target_label})"
                 + (f" — {displaced['name']} released to free agents"
                    if displaced else ""))
    add_media_entry(
        career,
        f"{parent['name']} have forced {d['name']} into "
        f"{junior['name']} ({target_label}) — the junior team had no "
        "say in it.",
        "transfer")
    add_team_notice(
        career, junior["id"],
        f"{parent['name']} forced {d['name']} into your lineup "
        f"({target_label}). "
        f"${JUNIOR_FORCE_BRIBE:.2f}M bribe received — you pay "
        "their salary from now on.")
    return True, (f"{d['name']} was forced into {junior['name']} "
                  f"({target_label}) ✓ — ${JUNIOR_FORCE_BRIBE:.2f}M bribe "
                  f"paid to {junior['name']}.")


def _slot_of_any(career, team, d):
    """_driver_slot plus the f2_tr T&R recognition force_junior_lineup
    needed (an F2 driver holding a T&R contract has status "f2")."""
    slot = _driver_slot(career, team, d)
    if slot is None and d.get("f2_tr") and d.get("team_id") == team["id"]:
        slot = ("tr", None)
    return slot


def _release_to_free(career, driver, team):
    """Release a driver to free agency (no break fee): an F2 driver
    holding a T&R contract goes back to plain F2, everyone else
    becomes a free agent. Shared by the junior-lineup moves."""
    _release_driver(career, driver, team)
    if team.get("driver1_id") == driver["id"]:
        team["driver1_id"] = None
    if team.get("driver2_id") == driver["id"]:
        team["driver2_id"] = None
    if driver.get("f2_tr"):
        driver["status"] = "f2"
        driver["f2_tr"] = False
    else:
        driver["status"] = "free"
    driver["team_id"] = None
    driver["academy_team_id"] = None


def junior_lock_active(career, driver):
    """v1.0.0 (Matthew 2026-12-21, provisional): a forced swap
    scoped within the junior team locks both drivers, and a
    driver demoted from the parent into the junior team is locked
    the same way, for the rest
    of the season — the junior team cannot drop or swap out a
    locked driver; only the parent can make changes relating to
    them. The lock is the season year on the driver, cleared at
    season rollover (end_of_season), so the winter break into the
    next season is unlocked. Illness stand-in substitution is not
    a lineup decision and is never blocked by the lock."""
    return bool(driver) and driver.get("junior_lock_year") is not None \
        and driver.get("junior_lock_year") == career.get("year")


def _junior_lock_refusal(career, team, driver):
    parent = None
    if team.get("supplier_id") and team.get("sup_stage") == 2:
        parent = get_team(career, team["supplier_id"])
    return (f"{driver['name']} is locked into {team['name']}'s lineup "
            f"for the rest of the season by "
            f"{parent['name'] if parent else 'the parent team'}'s "
            f"forced swap — only the parent team can change "
            f"{driver['name']}'s role this season.")


def junior_lineup_action(career, parent_team_id, driver_id, target_team,
                         target_kind, target_seat=None, mode="replace"):
    """v1.0.0 item 1: the parent manages its junior team's lineup
    like its own, plus cross-team moves. One forced action, always
    costing the $0.5M junior-forcing bribe paid TO the junior team
    (the junior team — human or bot — is never asked and cannot
    refuse). The moved driver keeps their contract years left and
    salary; the team holding them pays that salary in full (main
    seats and T&R alike — only Academy contracts are part-paid).

    Matthew (2026-12-21): fully DROPPING a driver by force —
    target_kind "release", or a "replace" that sends the displaced
    main driver to free agency — costs the normal contract break
    cost (break_fee_for_driver) paid by the PARENT team, on top of
    the $0.5M force-action fee. Swapping / promoting / demoting
    (nobody leaves a team) costs the $0.5M fee only. Dropping an
    Academy junior has no contract to break, so fee only.

    target_team is "junior" or "parent"; target_kind is "seat"
    (target_seat 1|2), "tr", "academy" or "release" (junior driver
    dropped to free agency). mode is:
    - "swap": the target seat's occupant takes the moved driver's
      old slot (promote junior T&R -> junior main swapping the main
      driver down to T&R; cross-team swaps either way);
    - "replace": the occupant is released to free agency;
    - "add": T&R / Academy targets (no occupant to displace).
    The driver may come from the junior team (any role), the parent
    team (any role — demotions and cross-swaps), or, into the
    junior team only, free agency / F2. Academy targets only take
    unsigned young drivers (free / F2 / academy juniors), like the
    normal academy rule. An F2 driver takes a main seat only in
    the winter break, as everywhere else."""
    parent = get_team(career, parent_team_id)
    if not parent:
        return False, "No such team."
    junior = junior_team_of(career, parent)
    if junior is None:
        return False, ("You don't supply a junior team — junior "
                       "lineup management is for your junior team.")
    if career.get("phase") not in ("round", "winter_break"):
        return False, "You can only manage the junior lineup between races."
    d = get_driver(career, driver_id)
    if not d:
        return False, "No such driver."
    if d.get("ill_until_round"):
        return False, (f"{d['name']} is {d.get('ill_label') or 'ill'} and "
                       f"cannot be moved while they recover.")
    if target_team not in ("junior", "parent"):
        return False, "Pick the junior team or your own team."
    if target_kind not in ("seat", "tr", "academy", "release"):
        return False, "Pick a main seat, T&R, Academy, or Release."
    if target_kind == "seat" and target_seat not in (1, 2):
        return False, "Seat must be 1 or 2."
    if mode not in ("swap", "replace", "add"):
        return False, "Pick swap, replace, or add."
    target = junior if target_team == "junior" else parent
    junior_slot = _slot_of_any(career, junior, d)
    parent_slot = _slot_of_any(career, parent, d)
    if junior_slot is not None:
        source, source_slot = junior, junior_slot
    elif parent_slot is not None:
        source, source_slot = parent, parent_slot
    else:
        source, source_slot = None, None
    external = source is None and d.get("status") in ("free", "f2") \
        and not d.get("team_id") \
        and d.get("academy_team_id") in (None, junior["id"], parent["id"])
    if target_kind == "release":
        if junior_slot is None:
            return False, (f"{d['name']} is not on {junior['name']} — "
                           "only a junior-team driver can be dropped.")
    else:
        if source is None and not external:
            return False, (f"{d['name']} is not available — pick a "
                           f"{junior['name']} driver, one of your own "
                           "drivers, or a free agent / F2 driver.")
        if external and target_team == "parent":
            return False, ("Sign free agents to your own team in the "
                           "Driver Market — forced moves into your "
                           "team are for junior-team drivers.")
        if source is target and target_kind != "seat" \
                and source_slot[0] == target_kind:
            return False, f"{d['name']} is already in that role at {target['name']}."
        if source is target and target_kind == "seat" \
                and source_slot == ("seat", target_seat):
            return False, f"{d['name']} already holds Seat {target_seat}."
        if target_kind == "academy":
            if source_slot is not None and source_slot[0] in ("seat", "tr"):
                return False, ("A contracted main / T&R driver cannot "
                               "be moved into the Academy — the Academy "
                               "is for unsigned young drivers.")
            if d["age"] > ACADEMY_MAX_JOIN_AGE:
                return False, (f"{d['name']} is too old for the Academy "
                               f"(joining age limit {ACADEMY_MAX_JOIN_AGE}).")
        # F2 main-seat rule, both directions of a swap.
        if target_kind == "seat" and (d.get("status") == "f2"
                                      or d.get("f2_tr")) \
                and career.get("phase") != "winter_break":
            return False, (f"{d['name']} is still racing in F2 — they "
                           f"can only join {target['name']} as Test & "
                           "Reserve until the F2 season ends.")
    occupant = None
    if target_kind == "seat":
        slot_key = "driver1_id" if target_seat == 1 else "driver2_id"
        occupant = get_driver(career, target[slot_key]) \
            if target[slot_key] else None
        if occupant is not None and occupant["id"] == d["id"]:
            occupant = None
        if occupant is not None and mode == "add":
            mode = "replace"
        if occupant is not None and mode == "swap":
            if source is None:
                return False, ("A free agent / F2 driver has no slot "
                               "to swap into — use Replace instead.")
            if source_slot[0] == "seat" and (occupant.get("status") == "f2"
                                             or occupant.get("f2_tr")) \
                    and career.get("phase") != "winter_break":
                return False, (f"{occupant['name']} is still racing in "
                               "F2 and cannot take a main seat until "
                               "the F2 season ends.")
            if occupant.get("ill_until_round"):
                return False, (f"{occupant['name']} is "
                               f"{occupant.get('ill_label') or 'ill'} and "
                               "cannot be swapped while they recover.")
    # The bill: the $0.5M force-action fee (paid TO the junior
    # team) plus, when a driver is fully dropped to free agency
    # (release, or replace displacing the seat occupant), that
    # driver's normal contract break cost, paid by the parent.
    dropped = None
    if target_kind == "release" and junior_slot[0] in ("seat", "tr"):
        dropped = d
    elif occupant is not None and mode == "replace":
        dropped = occupant
    break_fee = break_fee_for_driver(career, dropped) if dropped else 0.0
    # v1.0.2: a forced main<->T&R swap also costs the $0.25M swap
    # fee, paid by the parent on top of the force fee.
    swap_fee = SWAP_FEE if (mode == "swap" and source_slot is not None
                            and {source_slot[0], target_kind}
                            == {"seat", "tr"}) else 0.0
    total_bill = round(JUNIOR_FORCE_BRIBE + break_fee + swap_fee, 2)
    if float(parent.get("money") or 0.0) < total_bill:
        return False, (f"This forced move costs ${total_bill:.2f}M "
                       f"(${JUNIOR_FORCE_BRIBE:.2f}M force fee"
                       + (f" + ${break_fee:.2f}M contract break cost "
                          f"for {dropped['name']}" if dropped else "")
                       + (f" + ${swap_fee:.2f}M swap fee"
                          if swap_fee else "")
                       + f") — {parent['name']} only has "
                       f"${float(parent.get('money') or 0.0):.2f}M.")
    parent["money"] = round(float(parent["money"]) - total_bill, 2)
    junior["money"] = round(float(junior["money"]) + JUNIOR_FORCE_BRIBE, 2)
    bill_txt = (f"${total_bill:.2f}M total (${JUNIOR_FORCE_BRIBE:.2f}M "
                f"force fee to {junior['name']}"
                + (f" + ${break_fee:.2f}M break cost for "
                   f"{dropped['name']}, paid by {parent['name']}"
                   if dropped else "")
                + (f" + ${swap_fee:.2f}M swap fee, paid by "
                   f"{parent['name']}" if swap_fee else "") + ")")

    if target_kind == "release":
        _release_to_free(career, d, junior)
        _recompute_team_points(career, junior)
        log_transfer(career,
                     f"{d['name']} was dropped from {junior['name']} "
                     f"by {parent['name']} (released to free agents)")
        add_media_entry(
            career,
            f"{parent['name']} have dropped {d['name']} from "
            f"{junior['name']} — the driver is a free agent.",
            "transfer")
        add_team_notice(
            career, junior["id"],
            f"{parent['name']} dropped {d['name']} from your lineup "
            f"(released to free agents). "
            f"${JUNIOR_FORCE_BRIBE:.2f}M force fee received; "
            f"{parent['name']} paid the contract break cost.")
        return True, (f"{d['name']} dropped from {junior['name']} "
                      f"(free agent) ✓ — {bill_txt}.")

    target_slot = ("seat", target_seat) if target_kind == "seat" \
        else (target_kind, None)
    displaced = None
    if occupant is not None and mode == "replace":
        displaced = occupant
        _release_to_free(career, occupant, target)
    if source is not None:
        _detach_driver(career, d, source, source_slot)
    if occupant is not None and mode == "swap":
        _detach_driver(career, occupant, target, ("seat", target_seat))
        _attach_driver(career, occupant, source, source_slot)
        if source is junior and target is junior:
            # v1.0.0 lock: both drivers in a forced within-junior
            # swap are locked for the rest of the season.
            d["junior_lock_year"] = career.get("year")
            occupant["junior_lock_year"] = career.get("year")
    _attach_driver(career, d, target, target_slot)
    if source is parent and target is junior:
        # v1.0.0 lock (Matthew 2026-12-21): a driver demoted from
        # the parent team into the junior team is locked the same
        # way — the junior cannot drop/swap them out this season;
        # only the parent can change them.
        d["junior_lock_year"] = career.get("year")
    _recompute_team_points(career, parent)
    _recompute_team_points(career, junior)
    target_label = {"seat": f"Seat {target_seat}",
                    "tr": "Test & Reserve",
                    "academy": "the Academy"}[target_kind]
    if occupant is not None and mode == "swap":
        text = (f"{d['name']} swapped with {occupant['name']} — "
                f"{d['name']} to {target['name']} ({target_label}), "
                f"{occupant['name']} to {source['name']}")
    else:
        text = (f"{d['name']} was moved to {target['name']} "
                f"({target_label}) by {parent['name']}"
                + (f" — {displaced['name']} released to free agents"
                   if displaced else ""))
    log_transfer(career, text)
    add_media_entry(
        career,
        f"{parent['name']} have reshuffled {junior['name']}'s lineup: "
        f"{text}.",
        "transfer")
    add_team_notice(
        career, junior["id"],
        f"{parent['name']} reshuffled the lineup: {text}. "
        f"${JUNIOR_FORCE_BRIBE:.2f}M force fee received.")
    return True, f"{text} ✓ — {bill_txt}."


def _recompute_team_points(career, team):
    """Team points: the points its current drivers scored FOR this
    team (team_points), plus points banked from departed drivers who
    scored for this team. A driver's championship total never counts
    here — it may include points scored for another team earlier in
    the season. The team's best finish is NOT recomputed here: it is
    the team's season record, tracked at race time (race.py) — a
    driver's best finish may have been scored for another team
    earlier in the season, and it must not inflate this team's
    record."""
    pts = team.get("points_kept", 0)
    for did in (team["driver1_id"], team["driver2_id"]):
        dd = get_driver(career, did) if did else None
        if dd:
            pts += dd.get("team_points", 0)
    team["points"] = pts


# ---------------------------------------------------------------------------
# AI — always results-based (points / position / points share / rep / titles).
# It never reads team perf, so it behaves identically whether the perf chart
# is on or off. This is the explicit chart-off requirement.
# ---------------------------------------------------------------------------

def _results_tier(career, team):
    """Front / mid / back by constructor position thirds (not perf)."""
    pos = constructor_pos(career, team["id"])
    n = len(career["teams"])
    if pos <= max(1, n // 3):
        return "front"
    if pos <= max(2, (2 * n) // 3):
        return "mid"
    return "back"


def ai_visible_score(driver, career):
    """From ContractOffer.choose_best_candidate's visible_score, simplified
    to results only: points share within the team, rep, championships, points,
    best finish. No perf anywhere."""
    pts = driver["points"]
    best = driver["best_pos"] if driver["best_pos"] is not None else 99
    rep = driver["rep"] + (driver["cha"] / 4.0)
    team = get_team(career, driver["team_id"]) if driver.get("team_id") else None
    if team and team["points"] > 0:
        share = pts / team["points"]
        overall = (share * 2.0) + (rep * 0.5) + (pts / 20.0)
    else:
        overall = 0.5 + (rep * 1.0)
    return (overall, pts, -best)


def ai_best_candidate(career, team, candidates):
    """Pick a signing target the way ContractOffer does, but on results:
    rank by rep/championships + source bonus (free agent 4, F2 2), then the
    tier picks from the top of the list."""
    if not candidates:
        return None
    tier = _results_tier(career, team)

    def exp_score(d):
        score = d["rep"] * 1.0 + (d["cha"] / 7.0)
        if d["status"] in ("free", "f2"):
            pass
        if d.get("team_id") == team["id"]:
            score *= 1.25
        return score

    def source_bonus(d):
        if d["status"] == "free":
            return 4
        if d["status"] == "f2":
            return 2
        return 0

    ranked = sorted(candidates, key=lambda d: (exp_score(d), source_bonus(d)),
                    reverse=True)
    if tier == "front":
        picks = [ranked[0]]
    elif tier == "mid":
        picks = [ranked[0], ranked[0]] + ranked[1:3]
    else:
        picks = ranked[:3]
    return random.choice(picks)


def _ai_season_plan(career, team, kind):
    """v0.8.1: whether a bot team plans a T&R ("tr") or academy
    ("academy") signing this season — a stable per-(team, year)
    coin flip, ~40% of teams each season. The bots used to sign a
    T&R driver AND an academy junior every single season, which is
    what made the transfers list essay-length. The plan is a crc32
    of team+year+kind (not the career rng), so it needs no new saved
    field and behaves the same for old saves."""
    key = f"{team['id']}:{career.get('year')}:{kind}".encode()
    return zlib.crc32(key) % 10 < 4


def bot_academy_step(career, team, rng=None, salaries=0.0, charges=0.0,
                     plan_gated=True):
    """v0.4.2 bot parity, extracted in v0.8.5 so the manager assistant
    can use the same decision point: an AI team may add one young
    unsigned driver to its Driver Academy per season (youngest
    cheapest, rounds 1-6), when it can comfortably afford it
    (salaries + charges + a $10M buffer). Bots never exceed 3
    academy drivers — they avoid the exponential academy fine
    entirely. v0.8.1: only ~40% of bot teams plan an academy signing
    in a given season (see _ai_season_plan) — plan_gated=True keeps
    that gate for bots; the assistant calls with plan_gated=False
    (it acts every round, since the player is paying for it). Sets
    ai_academy_signed on a successful signing, so at most one
    academy signing happens per team per season either way."""
    # v1.0.0 item 12: a Full house bot (auxiliary trait) keeps
    # signing academy juniors until it hits its target roster —
    # no season-plan gate, no one-per-season cap, a smaller money
    # buffer, and level 5 even accepts the 4th-driver fine. The
    # trait only steers bot-run teams (the manager assistant
    # calling this for a human team keeps the baseline behaviour).
    fh_level = trait_level(team, "full_house") \
        if (team.get("is_ai") or not team.get("owner_player_id")) else 0
    _tr_target, academy_target = full_house_targets(team)
    if fh_level:
        academy_cap = academy_target
        buffer = max(2.0, 10.0 - 1.5 * fh_level)
        gated = False
        last_round = 10
    else:
        academy_cap = ACADEMY_FINE_FREE_COUNT
        buffer = 10.0
        gated = plan_gated
        last_round = 6
    if ((fh_level or not team.get("ai_academy_signed"))
            and (not gated
                 or _ai_season_plan(career, team, "academy"))
            and len(team_academy_drivers(career, team)) < academy_cap
            and career.get("round", 1) <= last_round
            and team["money"] > salaries + charges + buffer):
        young = [d for d in career["drivers"]
                 if d["status"] in ("free", "f2")
                 and d["age"] <= ACADEMY_MAX_JOIN_AGE
                 and not d.get("academy_team_id")]
        if young:
            young.sort(key=lambda d: (d["salary"], d["age"], d["name"]))
            ok, _why = add_academy_driver(career, team["id"], young[0]["id"])
            if ok:
                team["ai_academy_signed"] = True


# ---------------------------------------------------------------------------
# v0.9.0 (1/18): manager assistant payment + debt interest helpers.
# ---------------------------------------------------------------------------

def queue_popup(career, team_id, title, message):
    """Queue a pop-up for the owning player — the server drains
    career["pending_popups"] after each broadcast and sends each one
    to the owning player's browser (see server.broadcast). Transient:
    never saved (see save_career) and never broadcast (see
    public_state). Used for the assistant payment pop-up and the
    debt warning."""
    career.setdefault("pending_popups", []).append(
        {"team_id": team_id, "title": title, "message": message})


def standard_setup_perf(career):
    """The standard joining perf — what a custom team starts at (from
    Main.py create_custom_team): (best + 5 x worst) / 6, heavily
    weighted to the back of the grid, so a new team starts as a
    backmarker. Used by every joining path (player or bot)."""
    perfs = sorted([t["perf"] for t in career["teams"]], reverse=True)
    if not perfs:
        return 150.0
    return (perfs[0] + 5 * perfs[-1]) / 6.0


def debt_interest_per_race(career, team, balance=None):
    """v0.9.0 (18): the interest due this race on a negative balance —
    5% of the debt, per race. balance is the balance to charge on: the
    money loop passes the balance the team carried INTO the race
    weekend (captured at the top of run_race_weekend, before the race
    prize / EPRG income lands — so the income cannot hide the debt).
    The default (no balance given) is the team's current money — the
    prospective figure the Finances tab shows. $0 when the balance is
    not negative."""
    if balance is None:
        balance = float(team.get("money") or 0.0)
    if balance >= 0:
        return 0.0
    return round(-balance * DEBT_INTEREST_RATE_PER_RACE, 2)


def assistant_cost_per_race(career, team):
    """v0.9.0 (1): the manager assistant's per-race cost — $0.2M when
    the toggle is on for a human-owned team, $0 otherwise."""
    if team.get("manager_assistant") and team.get("owner_player_id"):
        return ASSISTANT_COST_PER_RACE
    return 0.0


def per_race_charges_total(career, team):
    """v0.9.0 (1/18): EVERYTHING a team pays per race on top of main +
    T&R salaries — the extra charges (T&R fine, academy stipends,
    academy fine) + the manager assistant cost + the debt interest.
    The bot AI plans on this total (ai_act) and the Finances net is
    built from it, so the interest is always counted where spending
    is decided."""
    return round(
        extra_charges_per_race(career, team)["total"]
        + assistant_cost_per_race(career, team)
        + debt_interest_per_race(career, team), 2)


def mark_debt(career, team):
    """v0.9.0 (18): update a team's debt flag after its money moved.
    Returns True when the team JUST went negative (the flag flipped
    from False to True) — the caller queues the warning pop-up then.
    Returns False when the team was already in debt, or is not in
    debt (the flag clears when the balance is back at $0 or above)."""
    in_debt = float(team.get("money") or 0.0) < 0
    was = bool(team.get("in_debt"))
    team["in_debt"] = in_debt
    return in_debt and not was


def charge_assistant(career, team):
    """v0.9.0 (1): charge a human team $0.2M for the manager assistant
    for the CURRENT round — at the start of the round (called from
    open_new_round) or when the player toggles it on mid-round (called
    from set_manager_assistant). The round key stops double-charging:
    a round is only ever paid for once, however the toggle flips. A
    payment pop-up is queued at EVERY charge. If the team cannot
    afford it, the charge still goes through (money may go NEGATIVE —
    an explicit exception to the $0 money floor) and the toggle AUTO-
    DISABLES, with a note saying it was disabled because the team
    could not afford it. Returns (charged, message)."""
    if not team.get("manager_assistant") or not team.get("owner_player_id"):
        return False, ""
    key = _activity_round_key(career)
    if team.get("assistant_paid_key") == key:
        return False, ""
    team["assistant_paid_key"] = key
    # The money is NOT rounded here — the money loop never rounds
    # money either, and rounding a $0.2M charge to 2dp drifts the
    # balance by up to $0.005 vs an identical team without the
    # charge (round(13.695 − 0.2, 2) = 13.5, not 13.495).
    team["money"] = float(team.get("money") or 0.0) - ASSISTANT_COST_PER_RACE
    msg = (f"Manager assistant: ${ASSISTANT_COST_PER_RACE:.2f}M charged "
           f"for this round — balance ${team['money']:.2f}M.")
    if team["money"] < 0:
        team["manager_assistant"] = False
        msg += (" The assistant has been DISABLED because the team "
                "could not afford it.")
    if mark_debt(career, team):
        msg += (" Your team is now in debt — interest of "
                f"{int(DEBT_INTEREST_RATE_PER_RACE * 100)}% per race "
                "applies until the balance is back above $0.")
    queue_popup(career, team["id"], "Manager assistant — payment", msg)
    return True, msg


def set_manager_assistant(career, team_id, on):
    """v0.8.5: flip the manager assistant toggle for a team (per-team,
    persisted). When on, the bot auto-manages the team's academy
    (assistant_academy_step, at the same decision point bots use)
    and suggests its three best next moves each round
    (assistant_suggestions); it costs $0.2M per race, charged after
    each race while it is on. When off: no charges, no auto-moves,
    no suggestions. Never touches main seats or T&R."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    team["manager_assistant"] = bool(on)
    if on:
        msg = ("Manager assistant ON — your academy is "
               "auto-managed and you will get its three best "
               "next moves each round ($0.2M/race).")
        # v0.9.0 (1): toggling on mid-round still pays for that
        # round's tips — charge now, unless the round is already
        # paid for (toggled off and back on) or this is the winter
        # break (no race this round — the next round-1 charge
        # covers it). The charge itself queues the payment pop-up.
        if career.get("phase") in ("round", "qual_results", "race_results"):
            charged, charge_msg = charge_assistant(career, team)
            if charged:
                msg += " " + charge_msg
        return True, msg
    return True, "Manager assistant OFF — no more charges or auto-moves."


def assistant_academy_step(career, team, rng=None):
    """v0.8.5: the manager assistant's academy management for a
    HUMAN-owned team with the toggle on, at the same decision point
    bots use (once per round, before qualifying, in
    run_race_weekend). It hires through bot_academy_step with the
    season-plan gate OFF (the player is paying for it, so it acts
    every round) and the same affordability checks — and it FIRES:
    when the academy is full (3 drivers) and a strictly better young
    unsigned driver exists (younger/cheaper than the team's worst
    academy driver by the same (salary, age) order the bot hires
    with), it releases the worst and hires the better one. It only
    fires when the team can afford the hire that follows and has not
    already signed an academy driver this season — so a firing is
    never left unfilled. Never touches main seats or T&R."""
    rng = rng or random
    if not team.get("manager_assistant"):
        return
    salaries = salary_per_round(career, team)
    # v0.9.0 (18): the assistant's affordability uses the FULL
    # per-race charges (extra charges + debt interest) — so a team in
    # debt does not hire or fire academy drivers it cannot afford.
    charges = per_race_charges_total(career, team)
    academy = team_academy_drivers(career, team)
    if (len(academy) >= ACADEMY_FINE_FREE_COUNT
            and not team.get("ai_academy_signed")
            and career.get("round", 1) <= 6
            and team["money"] > salaries + charges + 10):
        young = [d for d in career["drivers"]
                 if d["status"] in ("free", "f2")
                 and d["age"] <= ACADEMY_MAX_JOIN_AGE
                 and not d.get("academy_team_id")]
        if young:
            young.sort(key=lambda d: (d["salary"], d["age"], d["name"]))
            best = young[0]
            worst = max(academy,
                        key=lambda d: (d["salary"], d["age"]))
            if (best["salary"], best["age"]) < (worst["salary"], worst["age"]):
                release_academy_driver(career, team["id"], worst["id"])
    bot_academy_step(career, team, rng=rng, salaries=salaries,
                     charges=charges, plan_gated=False)


def assistant_suggestions(career, team):
    """v0.8.5: the manager assistant's TOP 3 candidate next moves for
    a team, with its single recommended pick highlighted — the player
    acts manually, these are suggestions only. Covers main-seat /
    T&R management, R&D management, and finance tips from the team's
    exact financial situation. Every candidate is built from
    player-visible state only (money, contracts, happiness, pools,
    reliability, reg progress, standings) — never hidden perf, rep
    or ratings. Returns {"pick": {...} | None, "suggestions":
    [{category, text}, ...]} (top 3 by urgency, pick = the first)."""
    cands = []  # (score, category, text)

    def add(score, category, text):
        cands.append((score, category, text))

    # Main seats — an empty seat scores nothing, so it outranks all.
    for seat in (1, 2):
        slot = "driver1_id" if seat == 1 else "driver2_id"
        if not team.get(slot):
            best = _best_available_driver(career, statuses=("free",),
                                          team_id=team["id"])
            if best is not None:
                add(100, "seat",
                    f"Seat {seat} is empty — sign {best['name']} "
                    f"(the best free agent available) so the seat "
                    f"scores points.")
            else:
                add(100, "seat",
                    f"Seat {seat} is empty — sign a free agent so "
                    f"the seat scores points.")
    # Contracts ending this season.
    for slot in ("driver1_id", "driver2_id"):
        d = get_driver(career, team.get(slot)) if team.get(slot) else None
        if d and (d.get("contract_left") or 0) <= 1:
            add(80, "seat",
                f"Re-sign {d['name']} — their contract ends this "
                f"season.")
    # Unhappy drivers — an activity lifts them (skip if one was
    # already done with them this round).
    act_key = _activity_round_key(career)
    for d in [get_driver(career, team.get(s))
              for s in ("driver1_id", "driver2_id")]:
        if not d:
            continue
        lvl = rules_mod.happiness_level(happiness_with(d, team["id"]))
        if lvl <= 2 and d.get("activity_round") != act_key:
            add(75, "seat",
                f"Do an activity with {d['name']} — they are "
                f"{rules_mod.happiness_word(happiness_with(d, team['id']))} "
                f"with the team.")
    # Regulations — adapting outranks research (research only opens
    # once fully adapted).
    rv = reg_view(career, team)
    if rv["open"] and rv["unadapted_pct"] > 0:
        add(85, "reg",
            f"Adapt the car to the {rv['kind']} {rv['year'] or ''} "
            f"regulations — ${rv['adapt_cost']:.2f}M to finish adapting.")
    elif rv["open"]:
        add(55, "reg",
            "Invest in regulation research for next season — your "
            "car is fully adapted.")
    # Reliability — the one car stat the player sees, with its DNF
    # chance.
    rel = team.get("rel")
    if rel is not None and rel < 0.95:
        add(70, "rd",
            f"Invest in Reliability research — your reliability is "
            f"{rel * 100:.1f}% ({(1 - rel) * 100:.1f}% DNF per car).")
    # Money — tight or flush, from the team's exact funds.
    money = team.get("money") or 0.0
    if money < 5.0:
        add(65, "finance",
            f"Money is tight (${money:.2f}M) — hold off on big "
            f"signings and bank the race prize money.")
    # Banked research waiting to be converted.
    banked = (team.get("perf_res") or 0.0) + (team.get("reli_res") or 0.0)
    if banked > 2.0:
        add(65, "rd",
            f"Develop Parts ($1M) — you have {banked:.2f} banked "
            f"research to convert into car pace.")
    # Test & Reserve — each one adds +25% research.
    if not team_tr_drivers(career, team):
        young = _filter_rehire_blocked(career, team, [
            d for d in career["drivers"]
            if d["status"] in ("free", "f2") and d["age"] <= 25
            and not (d.get("academy_team_id")
                     and d["academy_team_id"] != team["id"])])
        pick = _rep_weighted_pick(young, rng=random) if young else None
        if pick is not None:
            add(60, "tr",
                f"Sign {pick['name']} as a Test & Reserve driver — "
                f"each T&R driver adds +25% research.")
        else:
            add(60, "tr",
                "Sign a young Test & Reserve driver — each T&R "
                "driver adds +25% research.")
    # Fines — paying them every race is money out the door.
    charges = extra_charges_per_race(career, team)
    if charges["academy_fine"] > 0:
        add(55, "finance",
            f"You are paying ${charges['academy_fine']:.2f}M/race in "
            f"academy fines — release an academy driver to stop it.")
    if charges["tr_fine"] > 0:
        add(55, "finance",
            f"You are paying ${charges['tr_fine']:.2f}M/race in T&R "
            f"fines — release a T&R driver to stop it.")
    # Constructors' position — a backmarker needs pace.
    pos = constructor_pos(career, team["id"])
    if pos and pos >= 6:
        add(50, "rd",
            f"Invest in Performance research — you are P{pos} in "
            f"the constructors' championship.")
    if money > 20.0:
        add(45, "finance",
            f"You have ${money:.2f}M banked — put it to work in "
            f"research or a signing.")
    # Academy — cheap future talent.
    if not team_academy_drivers(career, team):
        young = [d for d in career["drivers"]
                 if d["status"] in ("free", "f2")
                 and d["age"] <= ACADEMY_MAX_JOIN_AGE
                 and not d.get("academy_team_id")]
        if young:
            young.sort(key=lambda d: (d["salary"], d["age"], d["name"]))
            add(40, "academy",
                f"Add {young[0]['name']} to your Driver Academy — "
                f"cheap future talent.")
        else:
            add(40, "academy",
                "Add a young driver to your Driver Academy — cheap "
                "future talent.")
    cands.sort(key=lambda c: -c[0])
    top = [{"category": cat, "text": text}
           for _score, cat, text in cands[:3]]
    return {"pick": top[0] if top else None, "suggestions": top}


def bot_reg_plan(career, team):
    """v0.9.5 items 2-3: a bot's regulation-preparation plan for the
    upcoming reg change. Returns {major, adapt_estimate,
    research_target, target, have, still_needed} ($M figures).

    The floor for every bot: adapt fully and invest meaningfully in
    reg research (more into a major change). Traits move the
    research target and (via bot_reg_protected) how early the bot
    banks the money. Before regs open, the adaptation estimate
    comes from the bot's own perf + its constructors' position
    (standings-visible info only): a major change adapts the whole
    car; a minor change adapts roughly the part of the car above
    the back of the grid, estimated from position."""
    params = trait_params(team)
    if team.get("reg_pending"):
        kind = career.get("pending_reg_kind") or career.get("next_reg_kind")
    else:
        kind = career.get("next_reg_kind")
    major = kind == "Major"
    research_target = REG_RESEARCH_OPTIMUM["major" if major else "minor"] \
        * params["research_frac"]
    banked = float(team.get("reg_research") or 0.0)
    if team.get("reg_pending"):
        unadapted = float(team.get("reg_unadapted") or 0.0)
        initial = float(team.get("reg_unadapted_initial") or 0.0)
        adapted_since = max(0.0, initial - unadapted)
        adapt_estimate = unadapted * REG_ADAPT_COST_PER_POINT
        have = adapted_since * REG_ADAPT_COST_PER_POINT + banked
        target = have + adapt_estimate + max(0.0, research_target - banked)
    else:
        perf = float(team.get("perf") or 0.0)
        if major:
            adapt_estimate = perf * REG_ADAPT_COST_PER_POINT
        else:
            n_teams = max(1, len(career["teams"]))
            pos = constructor_pos(career, team["id"])
            share = max(0.0, min(1.0, (n_teams - pos + 1) / n_teams)) * 0.6
            adapt_estimate = perf * REG_ADAPT_COST_PER_POINT * share
        have = banked
        target = adapt_estimate + research_target
        # v1.0.0 item 12: multi-season saving — while a minor
        # change is next, save-leaning bots also bank toward the
        # following MAJOR change's adaptation bill (the whole car
        # at the adaptation cost), scaled by their horizon param.
        # This is what lets a level-5 saver arrive at a major
        # change with a war chest instead of starting from zero.
        if not major and params["horizon"] > 0:
            target += perf * REG_ADAPT_COST_PER_POINT * params["horizon"]
    return {
        "major": major,
        "adapt_estimate": round(adapt_estimate, 2),
        "research_target": round(research_target, 2),
        "target": round(target, 2),
        "have": round(have, 2),
        "still_needed": round(max(0.0, target - have), 2),
    }


def bot_reg_protected(career, team, plan=None):
    """v0.9.5 items 2-3: how much of the bot's money is protected
    for reg preparation right now — the savings ramp: the bot aims
    to have banked target x progress^ramp_exp by this round, where
    progress runs 0 at round 1 to 1 at season end. Save-for-future
    bots ramp early (low exponent); invest-now bots ramp late."""
    plan = plan or bot_reg_plan(career, team)
    params = trait_params(team)
    if career.get("phase") == "winter_break":
        progress = 1.0
    else:
        n = season_length(career)
        progress = max(0.0, min(1.0, (career.get("round", 1) - 1) / n))
    # v1.0.0 item 12: reserve_mult scales the protected amount —
    # a level-5 saver protects 2.2x the estimated bill (hoarding
    # well past it), a level-5 investor only 0.2x (the current car
    # comes first and the reg bill is next season's problem).
    saved_target = (plan["target"] * params["reserve_mult"]
                    * (progress ** params["ramp_exp"]))
    return max(0.0, saved_target - plan["have"])


def ai_act(career, team, rng=None):
    """One AI turn for a round, from Main.py's AI block.

    Spends the remainder after salaries on research, develops when the
    banked research is large enough, sets tuning from results, and puts a
    share into reg research. Uses money / points / position only.
    v0.9.5: reg preparation comes first once regs are open (adapt
    fully, then research toward the trait-scaled target), and
    current-car research spends only what is left after the reg
    savings ramp — bots no longer drift into a reg change broke.
    """
    rng = rng or random
    if team["money"] is None:
        return
    # v0.6 bot parity: a supplier with > $20M donates $1–2M to its
    # poorest supplied team with < $5M, at most once per round
    # (ai_act runs once per team per round). Done first, so the
    # research budget below is planned on the post-donation bank.
    poor_supplied = [t for t in supplied_teams(career, team)
                     if t["money"] < BOT_POOR_MONEY]
    if team["money"] > BOT_RICH_MONEY and poor_supplied:
        poor_supplied.sort(key=lambda t: (t["money"], t["name"]))
        donate(career, team["id"], poor_supplied[0]["id"],
               round(rng.uniform(1.0, 2.0), 2))
    salaries = salary_per_round(career, team)
    # v0.4.2: the funds a bot plans with are what's left after
    # salaries AND the per-race extra charges (T&R fine, academy
    # stipends, academy fine) — otherwise a team with 4 T&R drivers
    # would spend money the fine then takes away.
    # v0.9.0 (18): the bot is AWARE of the debt interest — the full
    # per-race charges total (extra charges + assistant + interest)
    # is what it plans on, so a team in debt plans on less, and a
    # team in debt never signs a T&R driver or an academy junior or
    # spends on research (the gates below all fail when money is
    # below $0). Bots already never spend money they do not have
    # (every spend refuses when amount > money); the interest is the
    # one charge that can still push them negative, through the race
    # money loop — and the gates below keep them from digging deeper.
    charges = per_race_charges_total(career, team)
    temp_funds = team["money"] - salaries - charges
    in_debt = float(team.get("money") or 0.0) < 0
    # v0.4 bot parity: fill an empty main seat before the race, from
    # the best available free agent (highest reputation). An empty
    # seat scores nothing, so this is the first priority. v0.7.3:
    # mid-season, an F2 driver can only join as T&R — a main seat
    # is filled from free agents only (see _best_available_driver).
    for seat in (1, 2):
        slot = "driver1_id" if seat == 1 else "driver2_id"
        if not team[slot]:
            best = _best_available_driver(career, statuses=("free",),
                                            team_id=team["id"])
            if best is not None:
                # v0.6: a junior team prefers a WANTED driver when
                # signing — the reward is a cash bounty, and the
                # driver is still judged on their real stats (see
                # _wanted_pick). v0.7.3: the WANTED pool for a main
                # seat is free agents only mid-season, like the
                # best-available pick above.
                pool = _filter_rehire_blocked(career, team, [
                    d for d in career["drivers"]
                    if d["status"] == "free"
                    and not (d.get("academy_team_id")
                             and d["academy_team_id"] != team["id"])])
                wanted = _wanted_pick(career, team, pool)
                if wanted is not None:
                    best = wanted
                else:
                    # v0.9.7 item 3a: the seat goes to an elite
                    # free agent MOST LIKELY, not always — a
                    # rep-weighted pick scaled by anti-rust
                    # urgency, so a sidelined star is strongly
                    # favoured but a new name can still land it.
                    best = _weighted_sample(
                        pool,
                        [market_candidate_weight(career, d) for d in pool],
                        1, rng)[0] if pool else best
                sign_driver(career, team["id"], best["id"], seat,
                            contract_years=ai_contract_years(best))
    # v0.4 bot parity: optional T&R signing, preferring young, cheap
    # talent — one T&R driver, signed early in the season, for the
    # +25% research bonus. Only when the team can comfortably afford
    # it (salaries + a buffer), and only once per season. v0.7.3:
    # the pick is probability-weighted by reputation (see
    # _rep_weighted_pick) — bots prefer the high-rep / top-of-F2
    # drivers for promotion now, not the cheapest youngster.
    # v0.8.1: only ~40% of bot teams plan a T&R signing in a given
    # season (see _ai_season_plan) — the transfers list was drowning
    # in one-per-team-per-season T&R signings.
    # v1.0.0 item 12: a Full house bot signs T&R drivers up to
    # its target roster (level 4-5: 3 T&R drivers, accepting the
    # extra-driver fine for the research multiplier), without the
    # season-plan gate and deeper into the season.
    fh_level = trait_level(team, "full_house")
    tr_target, _academy_target = full_house_targets(team)
    if fh_level:
        tr_wanted = len(team_tr_drivers(career, team)) < tr_target
        tr_gate = True
        tr_last_round = 10
        tr_buffer = max(2.0, 10.0 - 1.5 * fh_level)
    else:
        tr_wanted = not team_tr_drivers(career, team)
        tr_gate = _ai_season_plan(career, team, "tr")
        tr_last_round = 6
        tr_buffer = 10.0
    if (tr_wanted
            and tr_gate
            and career.get("round", 1) <= tr_last_round
            and not in_debt
            and team["money"] > salaries + charges + tr_buffer):
        young = [d for d in career["drivers"]
                 if d["status"] in ("free", "f2") and d["age"] <= 25
                 and not (d.get("academy_team_id")
                          and d["academy_team_id"] != team["id"])]
        if young:
            # v0.6: a junior team prefers a WANTED driver as a T&R
            # signing too (same cash-bounty preference as above).
            pick = _wanted_pick(career, team, young) \
                or _rep_weighted_pick(young, rng=rng)
            sign_tr_driver(career, team["id"], pick["id"],
                           contract_years=ai_contract_years(pick))
    # v0.4.2 bot parity: an AI team may add one young unsigned
    # driver to its Driver Academy per season — see bot_academy_step
    # (v0.8.5: extracted so the manager assistant can use the same
    # decision point). Bots keep the ~40% season-plan gate.
    bot_academy_step(career, team, rng=rng, salaries=salaries,
                     charges=charges, plan_gated=True)
    # v0.9.5 items 2-3: regulation preparation. Once regs are open
    # it is spent FIRST (the floor: adapt fully — under-adaptation
    # also costs reliability at the rollover — then research toward
    # the trait-scaled target). Current-car research below spends
    # only the funds left after the reg savings ramp.
    params = trait_params(team)
    if reg_open_for(career, team) and not in_debt:
        plan = bot_reg_plan(career, team)
        avail = team["money"] - salaries - charges - 1
        unadapted = float(team.get("reg_unadapted") or 0.0)
        if unadapted > 0 and avail > 0:
            points = min(unadapted, avail / REG_ADAPT_COST_PER_POINT)
            if points > 0:
                do_reg_adapt(career, team["id"], points=points)
        if float(team.get("reg_unadapted") or 0.0) <= 0:
            want = plan["research_target"] - float(team.get("reg_research") or 0.0)
            if want > 0:
                avail = team["money"] - salaries - charges - 1
                spend = min(want, max(0.0, avail) * params["research_share"])
                if spend > 0.05:
                    do_reg_research(career, team["id"], round(spend, 2))
    plan = bot_reg_plan(career, team)
    protected = bot_reg_protected(career, team, plan)
    spendable = max(0.0, team["money"] - salaries - charges - protected)
    # v1.0.0 item 12: the Primary trait sets what share of the
    # spendable money goes into the current car each round — a
    # level-5 Aggressive investor spends ~every cent above its
    # (small) reserve, a level-5 saver only a trickle.
    jitter = 0.8 + rng.random() * 0.4
    round_funds = max(0.0, spendable - 1) * params["spend_frac"] * jitter
    round_funds = min(round_funds, spendable)
    if round_funds > 0.5:
        # v0.4: the T&R research bonus applies to bots too — each
        # T&R driver adds +25% to the research POOL gained, for the
        # same money spent (the pool is what the investment buys).
        mult = research_multiplier(career, team)
        # v0.5.3: bots put most of their research into Performance
        # (50-75%, was 0-50%) — the old split starved the perf pool,
        # so the car barely developed. Reliability gets the rest.
        # v0.6.6: the research cap is gone entirely — no cap clamp
        # on a bot junior's research spend any more.
        perf_money = round_funds * (0.50 + rng.random() * 0.25)
        reli_money = round_funds - perf_money
        team["perf_res"] += perf_money * mult
        team["reli_res"] += reli_money * mult
        team["perf_res_gross"] = float(team.get("perf_res_gross") or 0.0) + perf_money
        team["reli_res_gross"] = float(team.get("reli_res_gross") or 0.0) + reli_money
        team["money"] -= round_funds
        # v0.5.3: bots develop whenever the banked research is worth
        # converting (combined pool > 2.0) — the old 50% coin flip
        # meant they often sat on a good pool and never developed.
        if (team["perf_res"] + team["reli_res"]) > 2.0:
            # v0.5: bots develop with the same driver factor as humans
            # (their main + T&R drivers contribute) — bot parity.
            team["perf"] = min(PERF_MAX, team["perf"] + (
                add_perf_gain(team["perf"], team["perf_res"])
                * team_dev_factor(career, team)))
            team["perf_res"] = 0.0
            team["perf_res_gross"] = 0.0
            team["reli_res_gross"] = 0.0
            # v0.6.1: the reliability cap is 1.0 (was 0.99), so a bot
            # team can reach "all good" too — 0% DNF chance.
            team["rel"] = max(0.5, min(1.0, team["rel"] + add_rel_gain(team["reli_res"])))
            team["reli_res"] = 0.0
            team["money"] -= 1
    # Tuning from results: if the lead driver scored >70% of team points.
    if career["round"] >= 3 and team["points"] > 0:
        drivers = team_drivers(career, team)
        lead = max((d["points"] for d in drivers), default=0)
        if lead / team["points"] > 0.70:
            team["tuning"] = 1 if constructor_pos(career, team["id"]) >= 4 else 3
        else:
            team["tuning"] = 0
    else:
        team["tuning"] = 0
    # v0.9.5: regulation preparation moved above (spent before
    # current-car research, with the savings ramp protecting the
    # reg budget through the season).


def record_bot_drop(career, team, driver):
    """v1.0.2: a bot team remembers a driver it dropped for poor
    performance — {driver_id: {rep, year}} on the team (persisted,
    server-only). The memory stops the drop/rehire loop that
    drained backmarker budgets: see bot_rehire_blocked."""
    if not team or not driver:
        return
    team.setdefault("bot_dropped", {})[driver["id"]] = {
        "rep": float(driver.get("rep") or 0.0),
        "year": career.get("year"),
    }


def bot_rehire_blocked(career, team, driver):
    """v1.0.2: may this bot team NOT rehire this driver? Blocked
    for the rest of the season they were dropped and the next
    season, UNLESS the driver's rep is now higher than when they
    were dropped (they have earned another look). Callers apply
    the "little/no other options" escape: when every candidate is
    blocked, the blocked ones become eligible again."""
    rec = (team.get("bot_dropped") or {}).get(driver["id"]) if team else None
    if not rec:
        return False
    year = career.get("year") or 0
    if year > (rec.get("year") or 0) + 1:
        return False
    return float(driver.get("rep") or 0.0) <= float(rec.get("rep") or 0.0)


def _filter_rehire_blocked(career, team, candidates):
    """Drop rehire-blocked drivers from a bot's candidate list —
    unless that would leave nobody (little/no other options)."""
    if not candidates or not team:
        return candidates
    kept = [d for d in candidates
            if not bot_rehire_blocked(career, team, d)]
    return kept or candidates


def _rep_weighted_pick(candidates, rng=None):
    """v0.7.3: pick one candidate probability-weighted by hidden
    reputation — high-rep drivers are favoured, but a lower-rep
    driver can still be picked (no hard cutoff). Weight = rep^2,
    so a rep-4.5 driver weighs ~20x a rep-1.0 driver. Bots only —
    players never see rep. This is the fix for bots targeting
    bottom-of-F2 drivers for promotion/signing: they now prefer
    the drivers leading or near the top of F2."""
    rng = rng or random
    if not candidates:
        return None
    weights = [max(0.1, d.get("rep", 2.0)) ** 2 for d in candidates]
    return rng.choices(candidates, weights=weights, k=1)[0]


def _best_available_driver(career, statuses=("free", "f2"), team_id=None):
    """Best free-agent / F2 driver by reputation (bots may use rep;
    players never see it). Ties: cheaper salary, then name. None when
    nobody is available. v0.7.3: statuses limits the pool — a main
    seat mid-season is filled from free agents only (an F2 driver
    can only join as T&R until the F2 season ends). v0.8.0: with
    team_id, another team's academy junior is excluded — a bot
    cannot hold the secret meeting a poach needs, so the signing
    would fail and the seat would stay empty."""
    cands = [d for d in career["drivers"]
             if d["status"] in statuses
             and not (team_id and d.get("academy_team_id")
                      and d["academy_team_id"] != team_id)]
    # v1.0.2: a bot does not rehire a driver it dropped (see
    # bot_rehire_blocked) while other options exist.
    if team_id:
        cands = _filter_rehire_blocked(
            career, get_team(career, team_id), cands)
    if not cands:
        return None
    cands.sort(key=lambda d: (-d["rep"], d["salary"], d["name"]))
    return cands[0]


def bot_post_race(career, rng=None):
    """v0.4 bot parity: dropping a driver for really bad performance,
    and using the swap. After each race from round 6 onward, if a bot
    team's main driver has 0 points this season AND an average finish
    of 18th or worse, the bot acts:
      - if the team has a T&R driver, SWAP the underperforming main
        driver with the (highest-rep) T&R driver (free, same points
        rules as a player swap);
      - otherwise DROP the driver (contract broken — the team pays
        break_cost(); if it cannot afford the break fee, it does not
        drop) and the seat becomes empty to fill via the market /
        winter break.
    v0.4.3: the same rule can also RELEASE a T&R driver — a T&R
    driver never races, so only one with race stats from an earlier
    main-seat stint this season (swapped out) can trigger it. The
    team pays the same break fee as for a main driver.
    Never in the last 2 rounds of a season (round >= 11). At most one
    action per team per race (the worst underperformer). Applies to
    AI teams only, not to disconnected humans' teams. Every action is
    logged in the Transfers log (History & Rumours)."""
    rng = rng or random
    if career.get("round", 1) < 6 or career.get("round", 1) >= season_length(career) - 1:
        return
    for team in career["teams"]:
        if not team["is_ai"]:
            continue
        worst = None
        worst_avg = 0.0
        for seat in (1, 2):
            slot = "driver1_id" if seat == 1 else "driver2_id"
            d = get_driver(career, team[slot]) if team[slot] else None
            if not d:
                continue
            # v0.7.1: a substitute standing in for an ill driver is
            # temporary cover — the bot never drops them for poor
            # results (the ill driver's seat is being kept for them).
            if d.get("ill_sub_for"):
                continue
            count = d.get("finish_count", 0)
            if count == 0:
                continue
            avg = d.get("finish_sum", 0) / count
            if d.get("points", 0) == 0 and avg >= 18.0:
                if worst is None or avg > worst_avg:
                    worst, worst_avg = (seat, d), avg
        if worst is None:
            # v0.4.3 bot parity: a T&R driver who raced earlier this
            # season (swapped out of a main seat) and meets the SAME
            # bad-performance rule — 0 points, average finish 18th
            # or worse — can be released outright. A T&R driver
            # never races, so only one with race stats from an
            # earlier main-seat stint can trigger it. The team pays
            # the same break fee as for a main driver; if it cannot
            # afford it, it does not release. (One action per team
            # per race, as above — this only runs when no main
            # driver was acted on.)
            bad_tr = None
            bad_tr_avg = 0.0
            # v0.7.1: only FIT T&R drivers — an ill driver recovering
            # in T&R is never released for poor results.
            for tr in active_tr_drivers(career, team):
                count = tr.get("finish_count", 0)
                if count == 0:
                    continue
                avg = tr.get("finish_sum", 0) / count
                if tr.get("points", 0) == 0 and avg >= 18.0:
                    if bad_tr is None or avg > bad_tr_avg:
                        bad_tr, bad_tr_avg = tr, avg
            if bad_tr is None:
                # v0.9.7 item 3b: no 0-points case — a clearly
                # underperforming main driver may still be replaced
                # from the market (own T&R, junior team, then a
                # signing/poach), cost-aware and probabilistic.
                bot_market_replacement(career, team, rng)
                continue
            fee = break_fee_for_driver(career, bad_tr)
            if fee > team["money"]:
                continue  # cannot afford the break fee: do not release
            team["money"] -= fee
            record_bot_drop(career, team, bad_tr)
            _release_driver(career, bad_tr, team)
            bad_tr["status"] = "free"
            _recompute_team_points(career, team)
            log_transfer(career, 
                f"{bad_tr['name']} released by {team['name']} "
                f"(poor results, ${fee:.2f}M break fee)")
            continue
        seat, d = worst
        # v0.7.1: only FIT T&R drivers — an ill driver recovering in
        # T&R is never swapped into a race seat.
        trs = active_tr_drivers(career, team)
        if trs:
            trs.sort(key=lambda x: (-x["rep"], x["name"]))
            # swap_main_tr logs the swap in the Transfers log.
            swap_main_tr(career, team["id"], seat, trs[0]["id"])
            continue
        fee = break_fee_for_driver(career, d)
        if fee > team["money"]:
            continue  # cannot afford the break fee: do not drop
        slot = "driver1_id" if seat == 1 else "driver2_id"
        team["money"] -= fee
        record_bot_drop(career, team, d)
        _release_driver(career, d, team)
        d["status"] = "free"
        team[slot] = None
        _recompute_team_points(career, team)
        log_transfer(career, 
            f"{d['name']} dropped by {team['name']} (poor results, ${fee:.2f}M break fee)")


# ---------------------------------------------------------------------------
# v0.9.7 item 3: driver-market awareness / anti-rusting
# ---------------------------------------------------------------------------
# Elite drivers must not wither on the sidelines for seasons (the
# Antonelli case: a 4x champion sat as a frontrunner's T&R driver
# for three years, never promoted, never poached) — but high-rep
# drivers must not automatically displace everyone either, and
# poaching stays uncommon. Everything here is probabilistic and
# judged from the bots' established information class: standings-
# visible signals (points, finishes, constructors' position), the
# bot's own state, and driver reputation as the market signal.
# Rep itself never reaches player-facing UI.
#
# Judgment calls (Matthew invited them; all correctable):
#   elite = rep percentile >= 0.85 in the market field (main-seat,
#     T&R and free-agent drivers);
#   anti-rust urgency = 1 + 0.6 x seatless seasons (capped at 3
#     seasons -> x2.8), multiplying interest/initiation chances;
#   struggling = struggle score >= 0.50 (points share vs teammate
#     60% + average-finish gap vs teammate 40%, needs 6 finishes);
#   a replacement alternative must beat the incumbent by 0.5 rep
#     (or be elite); a team takes a driver-requested meeting when
#     the driver beats the seat's incumbent by 0.3 rep (or the
#     incumbent is struggling and the driver is simply better);
#   bots keep a $3M buffer after any market move;
#   driver-initiated meetings: drivers at percentile >= 0.70 who
#     are seatless (T&R/free) may ask, as may elite main-seat
#     drivers at bottom-third teams; chance per round =
#     0.02 x urgency x 4 x percentile^3 (cap 0.30); at most 2 new
#     requests per round grid-wide; a refused/expired request
#     cools the driver down for 4 rounds; unanswered human
#     requests expire after 2 rounds (mid-season) or at the
#     winter-break round's end;
#   target band: a driver targets teams placed no worse than
#     round((1 - percentile) x grid) + 2, widened by field
#     saturation (+1 at 6 seated rivals within 0.2 rep, +2 at 9).
MARKET_ELITE_PERCENTILE = 0.85
MARKET_INITIATE_PERCENTILE = 0.70
DRIVER_MEETING_COOLDOWN_ROUNDS = 4
DRIVER_MEETING_EXPIRY_ROUNDS = 2
MARKET_MAX_REQUESTS_PER_ROUND = 2
STRUGGLE_MIN_RACES = 6
STRUGGLE_ACT_SCORE = 0.50
STRUGGLE_WB_RELEASE_SCORE = 0.65
MARKET_UPGRADE_MARGIN = 0.5
MARKET_MEETING_MARGIN = 0.3
MARKET_MIN_BUFFER = 3.0


def market_field(career):
    """The drivers in the F1 market: main-seat, T&R and free-agent
    drivers (F2 drivers are juniors — they reach seats through the
    normal promotion paths, not the elite market)."""
    return [d for d in career["drivers"]
            if d.get("status") in ("f1", "tr", "free")]


def driver_rep_percentile(career, d):
    """Where a driver's reputation sits in the current market
    field, 0..1 (1 = the best-regarded driver out there)."""
    field = market_field(career)
    if not field:
        return 0.0
    rep = d.get("rep", 2.0)
    below = sum(1 for o in field if o.get("rep", 2.0) < rep)
    equal = sum(1 for o in field if o.get("rep", 2.0) == rep)
    return (below + 0.5 * equal) / len(field)


def is_elite_driver(career, d):
    return driver_rep_percentile(career, d) >= MARKET_ELITE_PERCENTILE


def anti_rust_urgency(d):
    """How hard the market works to place a driver, from their
    consecutive seasons without a main seat: x1.0 fresh, up to
    x2.8 after three sidelined seasons."""
    return 1.0 + 0.6 * min(int(d.get("seatless_seasons") or 0), 3)


def market_candidate_weight(career, d):
    """A bot's interest weight for a seat candidate: reputation
    squared (the _rep_weighted_pick convention) scaled by the
    anti-rust urgency, so an elite driver MOST LIKELY leads the
    wish list without ever being guaranteed the seat."""
    return max(0.1, d.get("rep", 2.0)) ** 2 * anti_rust_urgency(d)


def _weighted_sample(candidates, weights, k, rng):
    """Sample up to k candidates without replacement, weighted —
    the elite usually leads, upsets still happen."""
    pool = list(zip(candidates, weights))
    out = []
    while pool and len(out) < k:
        total = sum(w for _d, w in pool)
        if total <= 0:
            break
        roll = rng.random() * total
        acc = 0.0
        for i, (d, w) in enumerate(pool):
            acc += w
            if roll <= acc:
                out.append(d)
                pool.pop(i)
                break
        else:
            out.append(pool[-1][0])
            pool.pop()
    return out


def driver_struggle_score(career, team, d):
    """How badly a main driver is underperforming, 0..1, from
    standings-visible signals only: their share of the team's
    points vs their teammate (60%) and their average-finish gap
    vs their teammate (40%). Needs STRUGGLE_MIN_RACES finishes
    from both drivers — one bad stretch is not a sacking."""
    mates = [o for o in team_drivers(career, team) if o["id"] != d["id"]]
    races = int(d.get("finish_count") or 0)
    if races < STRUGGLE_MIN_RACES or not mates:
        return 0.0
    mate = mates[0]
    total_pts = (d.get("team_points") or 0) + (mate.get("team_points") or 0)
    if total_pts > 0:
        share = (d.get("team_points") or 0) / total_pts
        share_term = max(0.0, min(1.0, (0.35 - share) / 0.35))
    else:
        share_term = 0.0
    mate_races = int(mate.get("finish_count") or 0)
    if mate_races >= STRUGGLE_MIN_RACES:
        gap = (d.get("finish_sum", 0) / races) - (mate.get("finish_sum", 0) / mate_races)
        finish_term = max(0.0, min(1.0, (gap - 2.0) / 6.0))
    else:
        finish_term = 0.0
    return 0.6 * share_term + 0.4 * finish_term


def _last_season_struggle(career, team, d):
    """The winter-break version of the struggle judgement, from
    the last-season snapshot: the driver's points share vs their
    snapshot teammate for this team. 0 when the snapshot has no
    usable pair."""
    snap = career.get("last_season") or {}
    rows = [r for r in (snap.get("drivers") or [])
            if r.get("team_id") == team["id"]]
    mine = next((r for r in rows if r.get("id") == d["id"]), None)
    mates = [r for r in rows if r.get("id") != d["id"]]
    if not mine or not mates:
        return 0.0
    mate = max(mates, key=lambda r: r.get("points") or 0)
    total = (mine.get("points") or 0) + (mate.get("points") or 0)
    if total <= 0:
        return 0.0
    share = (mine.get("points") or 0) / total
    return max(0.0, min(1.0, (0.35 - share) / 0.35))


def _clearly_better(career, candidate, incumbent):
    """Is the candidate a clear upgrade on the incumbent? A rep
    margin of MARKET_UPGRADE_MARGIN, or the candidate is elite
    and simply better."""
    if candidate["rep"] >= incumbent["rep"] + MARKET_UPGRADE_MARGIN:
        return True
    return (candidate["rep"] > incumbent["rep"]
            and is_elite_driver(career, candidate))


def _market_move_affordable(career, team, d, seat):
    """The full bill for putting driver d into seat `seat` of this
    team mid-season — break/poach fees + bribe + meeting setup —
    leaves the bot its buffer."""
    q = sign_cost(career, team["id"], d["id"], ("seat", seat))
    if not q:
        return False
    total = q["total"] + bribe_want_for(career, team["id"], d)
    if is_poach(career, team["id"], d):
        total += MEETING_COST
    return team["money"] - total >= MARKET_MIN_BUFFER


def bot_market_replacement(career, team, rng):
    """v0.9.7 item 3b: a bot whose main driver is clearly
    underperforming considers replacing them — first from its own
    T&R drivers, then its junior team, then the market (a free
    agent, or a poach behind a secret meeting). Cost-aware and
    probabilistic: replacement pressure grows with the struggle
    score, so a driver having one bad stretch is not churned.
    Returns True when the bot acted."""
    if career.get("phase") != "round":
        return False
    for seat in (1, 2):
        slot = "driver1_id" if seat == 1 else "driver2_id"
        d = get_driver(career, team[slot]) if team[slot] else None
        if not d or d.get("ill_sub_for") or d.get("ill_until_round"):
            continue
        score = driver_struggle_score(career, team, d)
        if score < STRUGGLE_ACT_SCORE:
            continue
        # 1) Own T&R drivers — the free swap.
        trs = [t for t in active_tr_drivers(career, team)
               if _clearly_better(career, t, d)]
        if trs:
            if rng.random() < 0.10 + 0.35 * score:
                trs.sort(key=lambda x: (-market_candidate_weight(career, x),
                                        x["name"]))
                swap_main_tr(career, team["id"], seat, trs[0]["id"])
                return True
            return False
        # 2) The junior team's drivers — the parent's right.
        junior = junior_team_of(career, team)
        if junior is not None:
            cands = [x for x in team_drivers(career, junior)
                     + active_tr_drivers(career, junior)
                     if _clearly_better(career, x, d)]
            if cands:
                if rng.random() < 0.10 + 0.35 * score:
                    cands.sort(key=lambda x: (-market_candidate_weight(career, x),
                                              x["name"]))
                    ok, _why = promote_junior_driver(
                        career, team["id"], cands[0]["id"], ("seat", seat),
                        swap_driver_id=d["id"])
                    if ok:
                        return True
                return False
        # 3) The market: the best clearly-better free agent, or a
        # poach when an elite is sitting elsewhere. Poaching stays
        # uncommon — the meeting, the fees and the buffer all gate
        # it, and the chance roll is the same struggle pressure.
        free = _filter_rehire_blocked(career, team, [
            x for x in career["drivers"]
            if x["status"] == "free" and not x.get("ill_until_round")
            and not (x.get("academy_team_id")
                     and x["academy_team_id"] != team["id"])
            and _clearly_better(career, x, d)])
        poachable = [x for x in career["drivers"]
                     if x["status"] in ("f1", "tr")
                     and x.get("team_id") and x["team_id"] != team["id"]
                     and not x.get("ill_until_round")
                     and is_elite_driver(career, x)
                     and _clearly_better(career, x, d)
                     and meeting_cooldown_left(career, team["id"], x["id"]) == 0]
        best_free = max(free, key=lambda x: market_candidate_weight(career, x),
                        default=None)
        best_poach = max(poachable,
                         key=lambda x: market_candidate_weight(career, x),
                         default=None)
        target = None
        if best_poach is not None and (best_free is None
                                       or best_poach["rep"] > best_free["rep"]):
            target = best_poach
        elif best_free is not None:
            target = best_free
        if target is None:
            continue
        if not _market_move_affordable(career, team, target, seat):
            continue
        if rng.random() >= 0.10 + 0.35 * score:
            return False
        bribe = bribe_want_for(career, team["id"], target)
        if is_poach(career, team["id"], target):
            if agreed_meeting(career, team["id"], target["id"],
                              ("seat", seat)) is None:
                ok, _why = request_meeting(
                    career, team["id"], target["id"], ("seat", seat),
                    bribe=bribe, rng=rng)
                if not ok:
                    return False
            if agreed_meeting(career, team["id"], target["id"],
                              ("seat", seat)) is None:
                return False  # refused — cooldown applies
        ok, _why = sign_driver(career, team["id"], target["id"], seat,
                               contract_years=ai_contract_years(target))
        return bool(ok)
    return False


# --- driver-initiated secret meetings (item 3c) ----------------------------

def _driver_meeting_cooldown_left(career, driver_id):
    return int((career.get("driver_meeting_cooldowns") or {}).get(driver_id, 0))


def _set_driver_meeting_cooldown(career, driver_id):
    career.setdefault("driver_meeting_cooldowns", {})[driver_id] = \
        DRIVER_MEETING_COOLDOWN_ROUNDS


def _driver_meeting_target(career, d):
    """The team (and seat) an under-seated driver asks for a secret
    meeting with, or None. Rep-aware and relative: the driver's
    percentile sets the band of teams they would consider (a great
    driver does not approach a backmarker), field saturation
    widens the band downward, and the seat must be plausible —
    empty, expiring, held by a clearly weaker driver, or held by
    a struggling one. A main-seat driver only ever moves UP."""
    pct = driver_rep_percentile(career, d)
    grid = len(career["teams"])
    band = max(2, int((1.0 - pct) * grid + 0.5) + 2)
    rivals = sum(1 for o in market_field(career)
                 if o["id"] != d["id"] and o.get("status") == "f1"
                 and o.get("rep", 2.0) >= d.get("rep", 2.0) - 0.2)
    if rivals >= 9:
        band += 2
    elif rivals >= 6:
        band += 1
    band = min(band, grid)
    current_pos = (constructor_pos(career, d["team_id"])
                   if d.get("team_id") else None)
    in_wb = career.get("phase") == "winter_break"
    best = None
    for team in career["teams"]:
        if d.get("team_id") and team["id"] == d["team_id"]:
            continue
        pos = constructor_pos(career, team["id"])
        if pos > band:
            continue
        if (d.get("status") == "f1" and current_pos is not None
                and pos >= current_pos):
            continue  # a main-seat driver never moves down
        for seat in (1, 2):
            slot = "driver1_id" if seat == 1 else "driver2_id"
            occ = get_driver(career, team[slot]) if team[slot] else None
            plausible = False
            if occ is None:
                plausible = True
            elif in_wb and (occ.get("contract_left") or 0) <= 0:
                plausible = True
            elif occ.get("rep", 2.0) <= d.get("rep", 2.0) - 0.6:
                plausible = True
            elif driver_struggle_score(career, team, occ) >= STRUGGLE_ACT_SCORE:
                plausible = True
            if not plausible:
                continue
            # Prefer the best-placed team, then the most
            # replaceable seat (empty first, else the weaker
            # incumbent — the seat the driver can actually take).
            key = (pos, occ.get("rep", 2.0) if occ else 0.0)
            if best is None or key < best[0]:
                best = (key, team, seat)
    if best is None:
        return None
    return best[1], best[2]


def _driver_meeting_eligible(career, d):
    """May this driver ask for a meeting at all? Seatless drivers
    (T&R / free) at or above the initiate percentile, and elite
    main-seat drivers stuck at bottom-third teams. Not while ill,
    not with a request already pending, not on cooldown."""
    if d.get("status") not in ("f1", "tr", "free"):
        return False
    if d.get("ill_until_round") or d.get("ill_sub_for"):
        return False
    if _driver_meeting_cooldown_left(career, d["id"]) > 0:
        return False
    if any(r.get("driver_id") == d["id"]
           for r in career.get("driver_meeting_requests") or []):
        return False
    pct = driver_rep_percentile(career, d)
    if d.get("status") in ("tr", "free"):
        return pct >= MARKET_INITIATE_PERCENTILE
    # A main-seat driver: only an elite at a bottom-third team
    # looks upward.
    if pct < MARKET_ELITE_PERCENTILE or not d.get("team_id"):
        return False
    grid = len(career["teams"])
    return constructor_pos(career, d["team_id"]) > (2 * grid) / 3


def _accept_driver_meeting(career, req, rng):
    """A team agrees to meet the driver who asked. The team pays
    the $0.5M setup (it is the side that would sign — the reading
    Matthew approved), the usual leak roll applies, and an agreed
    meeting is stored so the normal signing/approach path opens.
    A bot team then acts at once: mid-season it signs the driver
    into the seat; in the winter break it adds the approach.
    Returns True when the meeting was set up."""
    team = get_team(career, req["team_id"])
    d = get_driver(career, req["driver_id"])
    if not team or not d:
        return False
    seat = int(req.get("seat") or 1)
    poach = is_poach(career, team["id"], d)
    bribe = bribe_want_for(career, team["id"], d)
    if poach:
        if team["money"] < MEETING_COST:
            return False
        team["money"] = round(team["money"] - MEETING_COST, 2)
        if career.get("phase") == "winter_break":
            paid = career.setdefault("wb_meeting_paid", {})
            paid[team["id"]] = round(float(paid.get(team["id"], 0.0))
                                     + MEETING_COST, 2)
        career.setdefault("meetings", []).append({
            "requester_team_id": team["id"], "driver_id": d["id"],
            "target": "seat", "seat": seat, "bribe": bribe,
            "year": career.get("year"), "round": career.get("round"),
        })
        if rng.random() < MEETING_LEAK_CHANCE:
            _meeting_leak(career, team, d,
                              d.get("team_id") or d.get("academy_team_id"))
    is_bot = team.get("is_ai") or not team.get("owner_player_id")
    if is_bot:
        if career.get("phase") == "winter_break":
            offers = list((career.get("wb_offers") or {}).get(team["id"]) or [])
            if not any(o.get("driver_id") == d["id"] for o in offers):
                offers.append({"driver_id": d["id"], "target": "seat",
                               "seat": seat,
                               "years": ai_contract_years(d, rng=rng),
                               "bribe": bribe})
                # Re-submit so the approach is priced (and any
                # prior payment refunded) exactly like a normal
                # submission. If the seat is no longer empty the
                # submission fails and the meeting simply stays
                # agreed for a later round.
                submit_winter_offers(career, team["id"], offers)
        elif career.get("phase") == "round":
            sign_driver(career, team["id"], d["id"], seat,
                        contract_years=ai_contract_years(d))
    return True


def _bot_evaluate_driver_meeting(career, req, rng):
    """A bot team weighs a driver's meeting request: its current
    lineup vs the driver, the full poach cost, the seat situation.
    Accepts probabilistically — a bigger upgrade is more likely to
    get the meeting — and only when the money works."""
    team = get_team(career, req["team_id"])
    d = get_driver(career, req["driver_id"])
    if not team or not d:
        return False
    seat = int(req.get("seat") or 1)
    slot = "driver1_id" if seat == 1 else "driver2_id"
    occ = get_driver(career, team[slot]) if team[slot] else None
    in_wb = career.get("phase") == "winter_break"
    if occ is not None and not (in_wb and (occ.get("contract_left") or 0) <= 0):
        margin = d.get("rep", 2.0) - occ.get("rep", 2.0)
        struggling = driver_struggle_score(career, team, occ) >= STRUGGLE_ACT_SCORE
        if margin < MARKET_MEETING_MARGIN and not (struggling and margin > 0):
            return False
        p = 0.35 + 0.5 * min(1.0, max(0.0, margin))
    else:
        # An empty (or expiring) seat: any driver worth a seat
        # gets a hearing, the better the driver the likelier.
        p = 0.45 + 0.15 * max(0.0, d.get("rep", 2.0) - 3.0)
    if in_wb:
        # Winter-break approaches target empty seats only; an
        # occupied seat with a live contract cannot be approached.
        if occ is not None and (occ.get("contract_left") or 0) > 0:
            return False
        q = sign_cost(career, team["id"], d["id"], ("seat", seat))
        if not q:
            return False
        total = q["poach_fee"] + bribe_want_for(career, team["id"], d) + MEETING_COST
        if team["money"] - total < MARKET_MIN_BUFFER:
            return False
    elif not _market_move_affordable(career, team, d, seat):
        return False
    if rng.random() >= min(0.9, p):
        return False
    return _accept_driver_meeting(career, req, rng)


def _expire_driver_meeting_requests(career, force=False):
    """Drop requests that have run out of time (unanswered human
    requests expire after DRIVER_MEETING_EXPIRY_ROUNDS; force=True
    at a winter-break round's end). Expiry cools the driver down."""
    keep = []
    for req in career.get("driver_meeting_requests") or []:
        expired = force or (
            career.get("phase") == "round"
            and int(career.get("round") or 0) > int(req.get("expires_round") or 0))
        if expired:
            _set_driver_meeting_cooldown(career, req["driver_id"])
        else:
            keep.append(req)
    career["driver_meeting_requests"] = keep


def driver_meeting_step(career, rng=None):
    """v0.9.7 item 3c: one round of driver-initiated secret
    meetings. Under-seated drivers may ask a suitable team for a
    meeting; bot teams answer at once, human teams get a private
    notice and answer in the Driver Market. Runs at each round
    open and at each winter-break round open (after the bots'
    approaches, so an accepted meeting can join them)."""
    rng = rng or random
    if career.get("phase") not in ("round", "winter_break"):
        return
    _expire_driver_meeting_requests(career)
    made = 0
    for d in market_field(career):
        if made >= MARKET_MAX_REQUESTS_PER_ROUND:
            break
        if not _driver_meeting_eligible(career, d):
            continue
        pct = driver_rep_percentile(career, d)
        p = min(0.30, 0.02 * anti_rust_urgency(d) * 4.0 * pct ** 3)
        if rng.random() >= p:
            continue
        target = _driver_meeting_target(career, d)
        if target is None:
            continue
        team, seat = target
        req = {
            "id": "dm-" + uuid.uuid4().hex[:10],
            "driver_id": d["id"], "team_id": team["id"], "seat": seat,
            "year": career.get("year"), "round": career.get("round"),
            "expires_round": int(career.get("round") or 0)
                             + DRIVER_MEETING_EXPIRY_ROUNDS,
        }
        made += 1
        if team.get("is_ai") or not team.get("owner_player_id"):
            if not _bot_evaluate_driver_meeting(career, req, rng):
                _set_driver_meeting_cooldown(career, d["id"])
        else:
            career.setdefault("driver_meeting_requests", []).append(req)
            add_team_notice(
                career, team["id"],
                f"{d['name']} has requested a secret meeting "
                f"with your team about Seat {seat} — answer "
                f"in the Driver Market tab.")


def respond_driver_meeting(career, team_id, request_id, accept, rng=None):
    """v0.9.7 item 3c: a human team answers a driver's meeting
    request. Accepting sets the meeting up (the team pays the
    setup when it is a poach; the leak roll applies) and the
    normal signing/approach path opens in the Driver Market.
    Declining cools the driver down."""
    rng = rng or random
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    req = next((r for r in career.get("driver_meeting_requests") or []
                if r["id"] == request_id), None)
    if not req:
        return False, "That request is gone (it may have expired)."
    if req["team_id"] != team["id"]:
        return False, "That request was not sent to your team."
    d = get_driver(career, req["driver_id"])
    career["driver_meeting_requests"] = [
        r for r in career.get("driver_meeting_requests") or []
        if r["id"] != request_id]
    if not accept:
        _set_driver_meeting_cooldown(career, req["driver_id"])
        return True, (f"Declined {d['name'] if d else 'the driver'}'s "
                      f"meeting request.")
    if not _accept_driver_meeting(career, req, rng):
        _set_driver_meeting_cooldown(career, req["driver_id"])
        return False, "The meeting could not be set up."
    return True, (f"Secret meeting agreed with {d['name'] if d else 'the driver'}"
                  f" — sign them from the Driver Market ✓")


# ---------------------------------------------------------------------------
# v0.7.1: random driver illness / injury
# ---------------------------------------------------------------------------

def _ill_driver_out_of_seat(career, team, ill):
    """Move an ill driver out of their race seat: the points they
    scored FOR this team stay banked with the team (real F1, like a
    swap) and they become a Test & Reserve driver while they
    recover — paid their full salary, still under contract. Only
    runs when they actually hold the seat."""
    seat = ill.get("ill_seat") or 1
    slot = "driver1_id" if seat == 1 else "driver2_id"
    if team.get(slot) != ill["id"]:
        return
    team["points_kept"] = team.get("points_kept", 0) + ill.get("team_points", 0)
    ill["team_points"] = 0
    team[slot] = None
    ill["status"] = "tr"


def _place_ill_substitute(career, team, ill, rng):
    """Put a substitute in the ill driver's seat for the rounds they
    miss, racing as a normal main driver. The stand-in comes from
    the team's Test & Reserve drivers — the highest-reputation fit
    one is the provisional pick (a human may swap them for another
    T&R driver for free with the normal swap); with no T&R drivers,
    the seat is filled the same way empty main seats are already
    auto-filled (one of the five worst-reputation free agents, at
    random, on a 1-year contract — see autofill_winter_break). The
    ill driver keeps their seat: they return when they recover.
    Returns True when a substitute was placed."""
    seat = ill.get("ill_seat") or 1
    slot = "driver1_id" if seat == 1 else "driver2_id"
    occupant = get_driver(career, team[slot]) if team[slot] else None
    if occupant is not None and occupant is not ill:
        return False  # the seat is held by someone else — not ours to fill
    trs = active_tr_drivers(career, team)
    if trs:
        trs.sort(key=lambda x: (-x["rep"], x["name"]))
        sub = trs[0]
        _ill_driver_out_of_seat(career, team, ill)
        ok, _why = promote_tr_to_main(career, team["id"], sub["id"], seat)
        if not ok:
            return False
        ill["ill_sub_id"] = sub["id"]
        sub["ill_sub_for"] = ill["id"]
        sub["ill_sub_from"] = "tr"
        return True
    free = [d for d in career["drivers"] if d["status"] == "free"]
    if not free:
        return False
    free.sort(key=lambda d: (d["rep"], d["salary"], d["name"]))
    pick = rng.choice(free[:5]) if len(free) > 1 else free[0]
    _ill_driver_out_of_seat(career, team, ill)
    _sign_driver_common(career, team, pick, 1)
    pick["status"] = "f1"
    pick["team_id"] = team["id"]
    team[slot] = pick["id"]
    _recompute_team_points(career, team)
    ill["ill_sub_id"] = pick["id"]
    pick["ill_sub_for"] = ill["id"]
    pick["ill_sub_from"] = "free"
    log_transfer(career, 
        f"{pick['name']} signed for {team['name']} "
        f"(standing in for {ill['name']})")
    return True


def roll_illness(career, rng=None):
    """v0.7.1: at the start of a round, each fit F1 main driver has
    a 0.5% chance of falling ill or injured (ILLNESS_CHANCE) — about
    one incident a season across the whole 22-driver grid. The
    driver misses 1-2 races (at random), the substitute fills the
    seat, and the illness is announced in the Transfers log (the
    dashboard shows the notice before qualifying). Both main
    drivers can fall ill at once — both seats get substitutes by
    the same rules. In-season rounds only."""
    rng = rng or random
    if career.get("phase") != "round":
        return []
    newly = []
    for team in career["teams"]:
        for seat in (1, 2):
            slot = "driver1_id" if seat == 1 else "driver2_id"
            d = get_driver(career, team[slot]) if team[slot] else None
            if not d or d.get("ill_until_round") is not None:
                continue
            if rng.random() >= ILLNESS_CHANCE:
                continue
            duration = rng.randint(ILLNESS_MIN_ROUNDS, ILLNESS_MAX_ROUNDS)
            last = min(career["round"] + duration - 1, season_length(career))
            d["ill_until_round"] = last
            d["ill_label"] = rng.choice(["ill", "injured"])
            d["ill_seat"] = seat
            placed = _place_ill_substitute(career, team, d, rng)
            missed = last - career["round"] + 1
            sub = (get_driver(career, d.get("ill_sub_id"))
                   if d.get("ill_sub_id") else None)
            note = (f"{d['name']} is {d['ill_label']} and will miss "
                    f"the next {missed} race{'s' if missed != 1 else ''}")
            if placed and sub:
                note += f" — {sub['name']} is standing in for them"
            elif not placed:
                note += " — no substitute available, the seat is empty"
            log_transfer(career, note)
            # v1.0.2: sickness/injury is an FIA Announcement.
            add_announcement(career, note + ".", kind="illness")
            newly.append(d)
    return newly


def restore_ill_driver(career, ill):
    """The ill driver's absence is over: they go back in their race
    seat and the substitute returns — to Test & Reserve if they came
    from there, or back to the free-agent pool if they were a
    free-agent fill. If the seat is now held by someone else (a
    mid-season signing took it), the returning driver joins Test &
    Reserve instead of displacing them. The contract is untouched
    throughout."""
    team = get_team(career, ill.get("team_id")) if ill.get("team_id") else None
    sub = (get_driver(career, ill.get("ill_sub_id"))
           if ill.get("ill_sub_id") else None)
    seat = None
    if team and sub:
        if team.get("driver1_id") == sub["id"]:
            seat = 1
        elif team.get("driver2_id") == sub["id"]:
            seat = 2
    if team and seat is None:
        # The substitute is gone (or was never in a seat): the first
        # empty seat, if any.
        for s in (1, 2):
            if not team.get("driver1_id" if s == 1 else "driver2_id"):
                seat = s
                break
    label = ill.get("ill_label") or "illness"
    if team and seat is not None:
        slot = "driver1_id" if seat == 1 else "driver2_id"
        if sub and team.get(slot) == sub["id"]:
            # Send the substitute back.
            if sub.get("ill_sub_from") == "free":
                _release_driver(career, sub, team)
                sub["status"] = "free"
                sub["contract_left"] = 0
            else:
                team["points_kept"] = (team.get("points_kept", 0)
                                       + sub.get("team_points", 0))
                sub["team_points"] = 0
                sub["status"] = "tr"
            sub["ill_sub_for"] = None
            sub["ill_sub_from"] = None
            team[slot] = None
        elif sub:
            # The substitute no longer holds the seat (poached or
            # dropped in the meantime) — their stand-in markers are
            # stale, so clear them.
            sub["ill_sub_for"] = None
            sub["ill_sub_from"] = None
        team[slot] = ill["id"]
        ill["status"] = "f1"
        ill["team_points"] = 0
        ill["last_team_id"] = None
        _recompute_team_points(career, team)
        log_transfer(career,
            f"{ill['name']} is back from {label} at {team['name']}")
        if career.get("phase") == "round":
            add_announcement(
                career,
                f"{ill['name']} is back from {label} at {team['name']}.",
                kind="illness")
    elif team:
        # No seat free — the returning driver joins Test & Reserve.
        ill["status"] = "tr"
        if sub:
            sub["ill_sub_for"] = None
            sub["ill_sub_from"] = None
        log_transfer(career,
            f"{ill['name']} is back from {label} — no race seat free "
            f"at {team['name']}, so they join Test & Reserve")
        if career.get("phase") == "round":
            add_announcement(
                career,
                f"{ill['name']} is back from {label} — no race seat "
                f"free at {team['name']}, so they join Test & Reserve.",
                kind="illness")
    ill["ill_until_round"] = None
    ill["ill_label"] = None
    ill["ill_seat"] = None
    ill["ill_sub_id"] = None
    return team is not None


def restore_ill_drivers(career, force=False):
    """Bring back every driver whose absence has ended (the current
    round is past their last missed round). At the season rollover
    every ill driver comes back (force=True) — no illness carries
    across a season."""
    for d in [x for x in career["drivers"]
              if x.get("ill_until_round") is not None]:
        if force or career["round"] > d["ill_until_round"]:
            restore_ill_driver(career, d)


def ensure_ill_substitutes(career, rng=None):
    """Safety net at the start of a race weekend: any ill driver
    whose seat is not held by their substitute (the substitute was
    released, dropped or poached away in the meantime) gets a fresh
    one by the same rules. Guards (release/sign refuse ill drivers)
    should prevent it, but the race must never run with an ill
    driver's seat held by nobody."""
    rng = rng or random
    for team in career["teams"]:
        for d in [x for x in career["drivers"]
                  if x.get("team_id") == team["id"]
                  and x.get("ill_until_round") is not None]:
            seat = d.get("ill_seat") or 1
            slot = "driver1_id" if seat == 1 else "driver2_id"
            sub = (get_driver(career, d.get("ill_sub_id"))
                   if d.get("ill_sub_id") else None)
            if sub and team.get(slot) == sub["id"]:
                continue
            if not team.get(slot):
                _place_ill_substitute(career, team, d, rng)


def open_new_round(career, rng=None):
    """A new round opens: bring back drivers whose illness has run
    its course, then roll illness for the round about to be raced.
    v0.9.0 (1): the manager assistant is paid at the START of each
    round, for every human-owned team with the toggle on — so the
    tips for the round about to be raced are never free (see
    charge_assistant)."""
    restore_ill_drivers(career)
    for team in career["teams"]:
        if team.get("manager_assistant") and team.get("owner_player_id"):
            charge_assistant(career, team)
    events = roll_illness(career, rng=rng)
    # v0.9.7 item 3c: under-seated drivers may ask a suitable team
    # for a secret meeting as the round opens (bots answer at
    # once, so an accepted meeting can sign before the race).
    driver_meeting_step(career, rng=rng)
    return events


# ---------------------------------------------------------------------------
# Simultaneous advance + race weekend
# ---------------------------------------------------------------------------

def human_teams(career):
    return [t for t in career["teams"] if t["owner_player_id"] is not None]


def all_humans_advanced(career):
    """True when EVERY human team has advanced — connected or not.
    v0.6.4: a disconnected player counts as NOT advanced (pending),
    never as advanced and never excluded from the count. The weekend
    must not start until every human has advanced (or the host uses
    the host override — see host_skip_advance)."""
    for team in human_teams(career):
        if team["id"] not in career["advanced"]:
            return False
    return True


def advance_team(career, team_id, rng=None):
    """A human hits Advance. Returns (advanced_ok, race_ran, message)."""
    team = get_team(career, team_id)
    if not team:
        return False, False, "No such team."
    if career["phase"] != "round":
        return False, False, "Not in a racing round right now."
    # v0.8.0: the advance gate — a team with an empty main seat
    # cannot advance (the server turns this into a pop-up naming
    # the empty seat).
    blockers = advance_blockers(career, team_id)
    if blockers:
        return False, False, ("Cannot advance yet — " + ", ".join(blockers)
                              + " is empty. Fill the seat first.")
    if team["id"] not in career["advanced"]:
        career["advanced"].append(team["id"])
    if all_humans_advanced(career):
        run_race_weekend(career, rng=rng)
        return True, True, "Qualifying complete — results are in."
    return True, False, "Waiting for the other teams to advance."


def host_skip_advance(career, player_id, is_host, rng=None):
    """v0.6.4: the host's override for the Advance — starts the race
    weekend now even though not every human has advanced. This is the
    escape hatch when a human has disconnected and is not coming
    back (the advance itself waits for ALL humans, connected or
    not). Host-only, like host_skip_results. v0.8.0: the advance
    gate blocks the host too — no team with an empty main seat can
    start a weekend."""
    if not is_host:
        return False, False, "Only the host can start the weekend."
    if career["phase"] != "round":
        return False, False, "Not in a racing round right now."
    blockers = advance_blockers(career)
    if blockers:
        return False, False, ("Cannot advance yet — " + ", ".join(blockers)
                              + " is empty. Fill the seat first.")
    run_race_weekend(career, rng=rng)
    return True, True, "Host started the race weekend — qualifying is in."


def results_voters(career):
    """Player ids that must vote NEXT at the current results stage:
    the owners of ALL human teams, connected or not. v0.6.4: a
    disconnected player counts as NOT voted (pending), never as voted
    and never excluded from the denominator — the vote must not
    complete until every human has voted (or the host skips it).
    Bots never vote."""
    return [t["owner_player_id"] for t in human_teams(career)]


def all_results_voted(career):
    """True when every required voter has voted. With no human teams
    at all (an all-AI career) there is nobody to wait for, so the
    stage advances — the same as before."""
    voters = results_voters(career)
    voted = set(career.get("results_vote") or [])
    return all(v in voted for v in voters)


def advance_results_stage(career, rng=None):
    """Move one results stage forward. qual -> race results page;
    race -> back to dashboards (next round, or winter break at season end).
    Returns True if the stage actually advanced."""
    if career.get("phase") == "qual_results":
        career["phase"] = "race_results"
        career["results_stage"] = "race"
        career["results_vote"] = []
        return True
    if career.get("phase") == "race_results":
        career["results_vote"] = []
        career["results_stage"] = None
        complete_race_weekend(career, rng=rng)
        return True
    return False


def check_results_vote(career, rng=None):
    """Advance the results stage if the vote is complete. Returns True if
    it advanced. Called after every vote and host skip. v0.6.4: a
    disconnect no longer completes the vote — the disconnected voter
    is still pending, so this is now a no-op when anyone is missing."""
    if career.get("phase") not in ("qual_results", "race_results"):
        return False
    if all_results_voted(career):
        return advance_results_stage(career, rng=rng)
    return False


def vote_next(career, player_id, rng=None):
    """A human votes NEXT on the current results page. Returns
    (ok, advanced, message). Votes are stored by player_id, so a
    reconnecting player keeps their vote."""
    if career.get("phase") not in ("qual_results", "race_results"):
        return False, False, "There is no results vote right now."
    if player_id not in results_voters(career):
        return False, False, "You have no team in this career, so you cannot vote."
    if player_id in (career.get("results_vote") or []):
        return True, False, "Your NEXT vote is already recorded."
    career.setdefault("results_vote", []).append(player_id)
    advanced = check_results_vote(career, rng=rng)
    total = len(results_voters(career))
    voted = len(career.get("results_vote") or [])
    if advanced:
        return True, True, "Everyone voted NEXT — moving on."
    return True, False, f"NEXT vote recorded ({voted}/{total}) ✓"


def host_skip_results(career, player_id, is_host, rng=None):
    """The host's override: advances the results stage immediately. Only
    the host may call it (the button is only ever sent to the host).
    v0.6.4: the server enforces this too — a non-host gets an error
    and the stage does not move."""
    if not is_host:
        return False, False, "Only the host can skip the vote."
    if career.get("phase") not in ("qual_results", "race_results"):
        return False, False, "There is no results vote to skip right now."
    advanced = advance_results_stage(career, rng=rng)
    return True, advanced, "Host skipped the vote — moving on."


# ---------------------------------------------------------------------------
# v0.9.5 item 9: the calendar-length vote. At the start of round
# floor(N/2) teams vote on next season's length; results are
# released at round floor(N/2)+1 (the same round regulation
# research opens). Only submitted votes count; plurality wins; a
# tie for first keeps the current length.
# ---------------------------------------------------------------------------

def bot_calendar_vote(career, team, rng):
    """A bot's calendar vote: drawn toward an 18-round season with
    RNG influence (v1.0.2: was 16; the attraction is shrunk so the
    vote is 30% more random — the falloff scale widens 3.0 -> 3.9,
    i.e. the pull toward 18 is divided by 1.3). Each option's
    weight falls off with its distance from 18; the bot picks by
    weight."""
    n = season_length(career)
    options = calendar_vote_options(n)
    weights = []
    for delta in options:
        length = n + delta
        weights.append(2.718281828 ** (-abs(length - 18) / 3.9))
    total = sum(weights)
    roll = rng.random() * total
    acc = 0.0
    for delta, w in zip(options, weights):
        acc += w
        if roll <= acc:
            return delta
    return options[-1]


def open_calendar_vote(career, rng=None):
    """Open this season's calendar vote (bots vote immediately;
    humans vote during the round). Idempotent per season.
    v0.9.7 item 4: a bot team with a cheats bot-vote edit votes
    exactly that delta (no RNG on top); unedited bots vote by the
    usual formula."""
    rng = rng or random
    # v1.0.0 item 4: voting Off in career setup locks the season
    # length for the whole career — no vote ever opens.
    if not career.get("voting_on", True):
        return None
    vote = career.get("calendar_vote")
    if vote and vote.get("year") == career.get("year"):
        return vote
    n = season_length(career)
    vote = {
        "year": career.get("year"),
        "options": calendar_vote_options(n),
        "votes": {},
        "resolved": False,
        "result_delta": None,
        "counts": None,
    }
    edits = career.get("cheat_bot_votes") or {}
    for team in career["teams"]:
        if team.get("is_ai") or not team.get("owner_player_id"):
            edited = edits.get(team["id"])
            if edited in vote["options"]:
                vote["votes"][team["id"]] = edited
            else:
                vote["votes"][team["id"]] = bot_calendar_vote(career, team, rng)
    career["calendar_vote"] = vote
    return vote


def bot_vote_editing_locked(career):
    """v0.9.7 item 4: cheats bot-vote editing is open from season
    start until this season's calendar vote has resolved; after
    that it stays locked until the new season (edits clear at the
    rollover in start_next_season)."""
    vote = career.get("calendar_vote")
    return bool(vote and vote.get("year") == career.get("year")
                and vote.get("resolved"))


def cheat_set_bot_vote(career, team_id, delta):
    """v0.9.7 item 4: the cheats menu sets (or clears, delta None)
    one bot team's calendar vote. The edit is honoured exactly
    when the vote opens. Editing locks once the vote has resolved.
    Returns (ok, message)."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if not career.get("voting_on", True):
        return False, "Calendar voting is off for this career."
    if not (team.get("is_ai") or not team.get("owner_player_id")):
        return False, "Only bot teams' votes can be edited."
    if bot_vote_editing_locked(career):
        return False, ("The calendar vote has already happened — "
                       "bot votes unlock next season.")
    edits = career.setdefault("cheat_bot_votes", {})
    if delta is None:
        edits.pop(team_id, None)
        # Clearing during the open window re-rolls the bot's vote
        # by formula, so the cast vote matches the cleared state.
        vote = career.get("calendar_vote")
        if (vote and vote.get("year") == career.get("year")
                and not vote.get("resolved")):
            vote["votes"][team_id] = bot_calendar_vote(career, team, random)
        return True, f"{team['name']} will vote by formula again ✓"
    try:
        delta = int(delta)
    except (TypeError, ValueError):
        return False, "Vote must be one of the listed options."
    if delta not in calendar_vote_options(season_length(career)):
        return False, "Vote must be one of the listed options."
    edits[team_id] = delta
    # If the vote is already open (bots vote at open), the edit
    # replaces the bot's cast vote too — editing stays meaningful
    # right up to the resolution.
    vote = career.get("calendar_vote")
    if (vote and vote.get("year") == career.get("year")
            and not vote.get("resolved")):
        vote["votes"][team_id] = delta
    length = season_length(career) + delta
    return True, f"{team['name']} will vote for a {length}-round season ✓"


def cast_calendar_vote(career, team_id, delta):
    """A human team casts (or changes) its calendar vote while the
    poll is open. Returns (ok, message)."""
    if not career.get("voting_on", True):
        return False, "Calendar voting is off for this career."
    vote = career.get("calendar_vote")
    if not vote or vote.get("year") != career.get("year") or vote.get("resolved"):
        return False, "The calendar vote is not open."
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    try:
        delta = int(delta)
    except (TypeError, ValueError):
        return False, "Vote must be one of the listed options."
    if delta not in vote.get("options", []):
        return False, "Vote must be one of the listed options."
    vote.setdefault("votes", {})[team_id] = delta
    length = season_length(career) + delta
    return True, f"Vote cast: a {length}-round season next year ✓"


def resolve_calendar_vote(career):
    """Tally the calendar vote: plurality of submitted votes wins; a
    tie for first (or no votes) keeps the current length. Sets
    next_season_length and posts the result to Media."""
    vote = career.get("calendar_vote")
    if not vote or vote.get("resolved"):
        return
    n = season_length(career)
    counts = {str(d): 0 for d in vote.get("options", [])}
    for delta in (vote.get("votes") or {}).values():
        if str(delta) in counts:
            counts[str(delta)] += 1
    best = max(counts.values()) if counts else 0
    winners = [int(d) for d, c in counts.items() if c == best and best > 0]
    result_delta = winners[0] if len(winners) == 1 else 0
    vote["resolved"] = True
    vote["result_delta"] = result_delta
    vote["counts"] = counts
    career["next_season_length"] = n + result_delta
    tally = ", ".join(
        f"{n + int(d)} rounds: {c}" for d, c in sorted(counts.items(),
                                                       key=lambda kv: int(kv[0])))
    add_media_entry(career,
                    f"Calendar poll result: the {career['year'] + 1} season "
                    f"will run {n + result_delta} rounds ({tally}).",
                    kind="news")
    # v1.0.2: the result is an FIA Announcement (the old Calendar
    # vote dashboard section is gone; voting controls live in the
    # FIA section while the poll is open).
    add_announcement(
        career,
        f"Calendar vote result: the {career['year'] + 1} season will "
        f"run {n + result_delta} rounds ({tally}).",
        kind="calendar_vote")


def tick_relation_cooldowns(career):
    """v0.9.5 item 4: one round passes for supply-offer rejection
    cooldowns (race rounds and winter-break rounds both count)."""
    cds = career.get("relation_cooldowns") or {}
    for key in list(cds):
        cds[key] = int(cds[key]) - 1
        if cds[key] <= 0:
            del cds[key]
    career["relation_cooldowns"] = cds


def complete_race_weekend(career, rng=None):
    """After the race-results vote: next round, or season end.
    v0.6.6: the just-finished race counts as a round for pending
    contract-break notices — the tick happens here, once per round."""
    _tick_relation_notices(career)
    # v0.8.0: a finished round also ticks the secret-meeting cooldowns.
    tick_meeting_cooldowns(career)
    # v0.9.5 item 4: and the supply-offer rejection cooldowns.
    tick_relation_cooldowns(career)
    career["advanced"] = []
    career["results_vote"] = []
    career["results_stage"] = None
    if career["round"] >= season_length(career):
        end_of_season(career, rng=rng)
    else:
        career["round"] += 1
        career["phase"] = "round"
        set_circuit_for_round(career)
        # v0.9.5 item 9: the calendar vote opens at the start of
        # round floor(N/2); its result is released (and regulation
        # research opens) at round floor(N/2)+1.
        if career["round"] >= vote_open_round(career):
            open_calendar_vote(career, rng=rng)
        if career["round"] >= reg_open_round(career):
            resolve_calendar_vote(career)
            if not any(t.get("reg_pending") for t in career["teams"]):
                init_reg_state(career)
        # v0.7.1: a new round opens — bring back drivers whose
        # illness has run its course, then roll illness for the
        # round about to be raced.
        open_new_round(career, rng=rng)


def run_race_weekend(career, rng=None):
    """AI acts, then qualifying, then the race, then money. v0.1: the round
    does NOT advance here — the room goes to the qualifying results page
    first (phase 'qual_results'), and only the NEXT votes move it on."""
    rng = rng or random
    # v0.9.0 (18): the debt each team carries INTO this weekend — the
    # interest is 5% of it (see the money loop below). Captured before
    # the race runs, so the race prize / EPRG income cannot hide the
    # debt: a team that enters the weekend in the red pays interest
    # for that race, even if the income then pulls it back above $0.
    debt_at_weekend_start = {t["id"]: float(t.get("money") or 0.0)
                             for t in career["teams"]}
    # v0.7.1: before anything acts, make sure every ill driver's
    # seat is covered — a substitute released, dropped or poached
    # away since the illness started gets a fresh one by the same
    # rules. This must run BEFORE ai_act: a bot team with an empty
    # ill seat would otherwise fill it with the best available
    # driver, not the illness stand-in.
    ensure_ill_substitutes(career, rng=rng)
    # v0.6.4: the bot AI acts ONLY for teams that are genuinely AI
    # (no human owner). A human-owned team is NEVER bot-driven just
    # because its player is temporarily disconnected — the bot used
    # to set its Tuning and spend its research money while the
    # player was away (Tuning 1 -> 3, mystery research pools).
    for team in career["teams"]:
        if team["is_ai"] or not team.get("owner_player_id"):
            ai_act(career, team, rng=rng)
        elif team.get("manager_assistant"):
            # v0.8.5: the manager assistant manages a human team's
            # academy at the same decision point bots use (never
            # main seats or T&R — see assistant_academy_step).
            assistant_academy_step(career, team, rng=rng)
    # Constructor order at the start of the weekend (for EPRG).
    standings_before = race_mod.constructor_standings(career)
    pos_before = {t["id"]: i + 1 for i, t in enumerate(standings_before)}
    points_dist = update_points_dist(len(career["drivers"]) and
                                     len([d for d in career["drivers"]
                                          if d["status"] == "f1"]))
    gp = circuit_for_round(career["round"])
    qual = race_mod.simulate_qual(career, rng=rng)
    # v0.4: qualifying head-to-head for the winter-break review — the
    # driver who out-qualified their teammate in this session gains
    # one. Tracked per season (reset at season end).
    for team in career["teams"]:
        d1 = get_driver(career, team["driver1_id"]) if team["driver1_id"] else None
        d2 = get_driver(career, team["driver2_id"]) if team["driver2_id"] else None
        if d1 and d2 and d1.get("qual_pos") is not None and d2.get("qual_pos") is not None:
            if d1["qual_pos"] < d2["qual_pos"]:
                d1["season_qual_h2h"] = d1.get("season_qual_h2h", 0) + 1
            elif d2["qual_pos"] < d1["qual_pos"]:
                d2["season_qual_h2h"] = d2.get("season_qual_h2h", 0) + 1
            # v0.7.1 (a): the teammate comparison for QUALIFYING,
            # Elo-style (K half the race weight). Both drivers
            # qualified, so both have a qual_pos — no DNFs to skip
            # here. The expectation uses the reps going into the
            # weekend (no rep change has run yet).
            race_mod.apply_teammate_elo(
                d1, d2, d1["qual_pos"], d2["qual_pos"],
                rules_mod.DRIVER_REP_K_QUALI)
    leader = qual[0][0]["qual_time"] if qual else 0
    career["last_qual"] = [
        result_row(d, t, i + 1,
                   "LEADER" if i == 0 else f"+{d['qual_time'] - leader:.3f}s")
        for i, (d, t) in enumerate(qual)]
    race_entries, dnf_entries = race_mod.simulate_race(career, laps=gp["laps"], rng=rng)
    race_mod.apply_race_results(career, race_entries, points_dist, dnf_entries)
    # v1.0.2: standings frozen frame — every driver who raced
    # (finishers and DNFs) now carries this team's colours in the
    # standings until they race for another team.
    for _d, _t in list(race_entries) + list(dnf_entries):
        _d["standings_team_id"] = _t["id"]
    # v0.7.0: a race win lifts the winning team's hidden reputation
    # (+0.3) — the paddock notices winners, and it is the only
    # in-race rep movement (the season-end updates happen in
    # end_of_season).
    if race_entries:
        adjust_team_rep(race_entries[0][1], TEAM_REP_WIN_BONUS)
    # v0.6.6: the junior income share — after each race a junior
    # team pays 15% of its RACE PRIZE money (per-car prize only:
    # 1.95 - 0.025*pos per finishing car — not EPRG, not the
    # season-end payout) to its parent team. The prize was just paid
    # inside apply_race_results, so it is recomputed here from the
    # finishers. The last-race figures reset every race (a junior
    # with no finishers pays 0); the season totals accumulate.
    race_prizes = {}
    for pos, (d, t) in enumerate(race_entries, start=1):
        race_prizes[t["id"]] = round(
            race_prizes.get(t["id"], 0.0) + 1.95 - 0.025 * pos, 2)
    for team in career["teams"]:
        team["junior_share_last_race"] = 0.0
        team["junior_share_received_last_race"] = 0.0
    for team in career["teams"]:
        if team.get("sup_stage") != 2:
            continue
        parent = supplier_of(career, team)
        if not parent:
            continue
        share = round(race_prizes.get(team["id"], 0.0) * JUNIOR_INCOME_SHARE, 2)
        team["junior_share_last_race"] = share
        team["junior_share_season"] = round(
            float(team.get("junior_share_season") or 0.0) + share, 2)
        parent["junior_share_received_last_race"] = share
        parent["junior_share_received_season"] = round(
            float(parent.get("junior_share_received_season") or 0.0) + share, 2)
        if share > 0:
            team["money"] = round(team["money"] - share, 2)
            parent["money"] = round(parent["money"] + share, 2)
            # v0.8.1: the money moves, but the payment is NOT a
            # transfer — it used to spam the transfers list once per
            # race per junior team. The Finances tab shows the share.
    leader_time = race_entries[0][0]["race_time"] if race_entries else 0
    career["last_race"] = [
        result_row(d, t, i + 1,
                   "LEADER" if i == 0 else f"+{d['race_time'] - leader_time:.3f}s",
                   points=points_dist[i] if i < len(points_dist) else 0,
                   gl=(d.get("qual_pos") or 0) - (i + 1))
        for i, (d, t) in enumerate(race_entries)]
    # v0.6.1: DNF drivers are listed after the finishers — "DNF"
    # instead of a position/gap, 0 points, best-qualified first.
    dnf_entries = sorted(dnf_entries, key=lambda e: e[0].get("qual_pos") or 99)
    career["last_race"] += [
        result_row(d, t, "DNF", "DNF", points=0)
        for d, t in dnf_entries]
    # F2 race in parallel.
    f2_order = race_mod.simulate_f2(career, rng=rng)
    for pos, d in enumerate(f2_order, start=1):
        # v0.4: F2 drivers track wins / best finish / best-finish
        # round too, so the F2 standings use the same sort as F1.
        if d.get("best_pos") is None or pos < d["best_pos"]:
            d["best_pos"] = pos
            d["best_finish_round"] = career["round"]
        if pos == 1:
            d["season_wins"] = d.get("season_wins", 0) + 1
        if pos <= 3:
            d["season_podiums"] = d.get("season_podiums", 0) + 1
        d["finish_sum"] = d.get("finish_sum", 0) + pos
        d["finish_count"] = d.get("finish_count", 0) + 1
        if pos <= len(points_dist):
            d["points"] += points_dist[pos - 1]
        new_rep = ((2 - (pos / (len(f2_order) * 2)) * 1) * 1 + d["rep"] * 11) / 12
        d["rep"] = new_rep
        d["race_pos"] = pos
    # v0.4 bot parity: after each race, a bot team may drop or swap
    # a main driver for really bad performance (0 pts, avg finish
    # 18th or worse, from round 6, never in the last 2 rounds).
    bot_post_race(career, rng=rng)
    # v0.7.3: a bot parent may spontaneously donate to a struggling,
    # well-reputed supplied team (no request needed) — see
    # bot_spontaneous_donations. Small per-round chance, amount by
    # need and surplus.
    bot_spontaneous_donations(career, rng=rng)
    # Money: salaries out, per-race gains (EPRG) in. v0.4.2: the
    # per-race extra charges go out too — the T&R fine, the academy
    # stipends (1/3 salary per season), and the academy fine.
    for team in career["teams"]:
        team["money"] -= salary_per_round(career, team)
        team["money"] -= extra_charges_per_race(career, team)["total"]
        # v0.9.0 (18): interest on the debt carried into the weekend
        # — 5% of the negative balance at the weekend start, charged
        # here in the money loop alongside salaries and the other
        # per-race charges. The debt flag / warning below is evaluated
        # on the FINAL balance (after EPRG), so a team the income
        # pulls back to positive is not warned. Bots pay it too.
        interest = debt_interest_per_race(
            career, team, balance=debt_at_weekend_start[team["id"]])
        if interest > 0:
            team["money"] -= interest
        team["debt_interest_last_race"] = interest
        team["money"] += finance_estimates(pos_before[team["id"]])["eprg"]
        # v0.9.0 (1): the assistant is NO LONGER charged here — it is
        # paid at the START of the round (see open_new_round /
        # charge_assistant), so toggling it off before race end can
        # never dodge the charge.
        if mark_debt(career, team):
            queue_popup(career, team["id"], "⚠️ Your team is in debt",
                        f"{team['name']} is ${team['money']:.2f}M in debt — "
                        f"interest of {int(DEBT_INTEREST_RATE_PER_RACE * 100)}% "
                        "per race applies until the balance is back "
                        "above $0. Spend carefully.")
    # Sort drivers within each team by points scored FOR this team
    # (Main.py swaps D1/D2) and re-sort the team list into
    # constructor order. v0.2.1: team_points, not championship points
    # — a newcomer must not become Driver 1 on points scored elsewhere.
    for team in career["teams"]:
        d1 = get_driver(career, team["driver1_id"]) if team["driver1_id"] else None
        d2 = get_driver(career, team["driver2_id"]) if team["driver2_id"] else None
        if d1 and d2 and d2.get("team_points", 0) > d1.get("team_points", 0):
            team["driver1_id"], team["driver2_id"] = team["driver2_id"], team["driver1_id"]
            # v0.8.1: tuning follows the DRIVER, not the seat — flip
            # the tuning sign so it keeps favouring the same driver
            # (and the disadvantaged driver's tuning_against_streak
            # keeps accumulating instead of resetting). Without this,
            # a flip-flopping seat order silently moved the tuning
            # between drivers and neither driver's happiness moved.
            team["tuning"] = -int(team.get("tuning") or 0)
    career["teams"] = race_mod.constructor_standings(career)
    # Full Grand Prix record for history (revisit any previous GP).
    if career["last_race"]:
        top = career["last_race"][:3]
        career["race_history"].append({
            "year": career["year"], "round": career["round"],
            "circuit": gp["name"], "laps": gp["laps"],
            "qual": list(career["last_qual"]),
            "race": list(career["last_race"]),
            # v0.3: team_id too, so the history grid can colour each
            # finisher by the team they raced for at the time.
            "top3": [{"driver": r["driver"], "team": r["team"],
                      "team_id": r.get("team_id")} for r in top],
        })
    # To the qualifying results page — the NEXT votes take it from here.
    # v0.8.0: after every race, driver happiness/loyalty update and
    # the media rumours are written (both read the race_history that
    # was just appended above).
    update_driver_happiness(career, rng=rng)
    generate_media_rumours(career, rng=rng)
    # v0.8.2: championship clinch — did a driver or team JUST become
    # mathematically uncatchable at the end of THIS race? Transient:
    # stored on the career so the clients can celebrate after the
    # race-results NEXT vote, and stripped before any save.
    career["celebration"] = detect_championship_clinch(career)
    # v1.0.2: a championship clinch is an FIA Announcement.
    _cel = career["celebration"]
    if _cel:
        if _cel.get("driver"):
            add_announcement(
                career,
                f"{_cel['driver']['name']} has clinched the "
                f"{career['year']} Drivers' Championship.",
                kind="championship")
        if _cel.get("team"):
            add_announcement(
                career,
                f"{_cel['team']['name']} has clinched the "
                f"{career['year']} Constructors' Championship.",
                kind="championship")
    career["phase"] = "qual_results"
    career["results_stage"] = "qual"
    career["results_vote"] = []


def detect_championship_clinch(career):
    """v0.8.2: the championship celebration trigger. A title is
    clinched at the end of THIS race when the leader's gap over P2
    now exceeds the maximum points still available in the remaining
    races, AND it did not already exceed the maximum available
    before this race. The final race always decides the title if it
    was not decided before it. Driver max is 25/race, team max is
    43/race (25+18). Pre-race points are the current points minus
    what last_race awarded. Because a decided gap can only stay
    decided (the pre-race gap next race is this race's post-race
    gap, against a smaller maximum), a clinch can never fire twice.
    Returns the celebration dict, or None. The trophy count is the
    driver's cumulative career championships (d["cha"], seeded from
    the real record and incremented at end_of_season) PLUS this one
    — cha is still the count BEFORE this title when the clinch is
    detected at race end, since the increment happens at the season
    rollover. (v0.8.2 counted champion_history rows instead, which
    only go back to 2010 — Hamilton showed 7 after winning his 8th
    in 2026, because his 2008 title has no row.)"""
    race_rows = career.get("last_race") or []
    race_pts = {}
    team_race_pts = {}
    for r in race_rows:
        pts = r.get("points") or 0
        if r.get("driver_id"):
            race_pts[r["driver_id"]] = pts
        if r.get("team_id"):
            team_race_pts[r["team_id"]] = team_race_pts.get(r["team_id"], 0) + pts
    rounds_left_after = season_length(career) - career["round"]
    rounds_left_before = rounds_left_after + 1
    is_final = career["round"] >= season_length(career)

    def _clinch(order, now_pts, pre_pts, max_per_race):
        """order: ids in post-race standing order. Returns the
        clinching id, or None."""
        if len(order) < 2:
            return None
        first, second = order[0], order[1]
        gap_now = now_pts[first] - now_pts[second]
        if gap_now <= max_per_race * rounds_left_after and not is_final:
            return None
        # Pre-race order: same drivers sorted by pre-race points
        # (post-race order breaks ties — a tie on pre-race points is
        # a 0 gap, which can never have been "decided before").
        pre_order = sorted(order, key=lambda i: (-pre_pts.get(i, 0), order.index(i)))
        pfirst, psecond = pre_order[0], pre_order[1]
        gap_before = pre_pts.get(pfirst, 0) - pre_pts.get(psecond, 0)
        if gap_before > max_per_race * rounds_left_before:
            return None
        return first

    drv = race_mod.driver_standings(career)
    drv_ids = [d["id"] for d in drv]
    now_d = {d["id"]: d["points"] for d in drv}
    pre_d = {d["id"]: now_d[d["id"]] - race_pts.get(d["id"], 0) for d in drv}
    drv_champ_id = _clinch(drv_ids, now_d, pre_d, 25)
    con = race_mod.constructor_standings(career)
    con_ids = [t["id"] for t in con]
    now_t = {t["id"]: t["points"] for t in con}
    pre_t = {t["id"]: now_t[t["id"]] - team_race_pts.get(t["id"], 0) for t in con}
    team_champ_id = _clinch(con_ids, now_t, pre_t, 43)
    if drv_champ_id is None and team_champ_id is None:
        return None
    # v0.8.5: how many rounds are left in the season AFTER the race
    # just raced — stored at detection time, because career["round"]
    # may already have advanced by the time the pop-up is shown.
    # A clinch in the final race reads 0 left.
    cel = {"year": career["year"], "round": career["round"],
           "rounds_left": rounds_left_after,
           "driver": None, "team": None}
    if drv_champ_id is not None:
        d = get_driver(career, drv_champ_id)
        tm = get_team(career, d["team_id"]) if d and d.get("team_id") else None
        if not tm and d and d.get("last_team_id"):
            tm = get_team(career, d["last_team_id"])
        # v0.8.3: trophies come from the driver's own cumulative
        # count (d["cha"]) + this title — never by counting history
        # rows, which start at 2000 and miss pre-2000 titles
        # (Schumacher 1994/95).
        cel["driver"] = {
            "name": d["name"],
            "team": tm["name"] if tm else "",
            "team_id": tm["id"] if tm else None,
            "colour": tm["colour"] if tm else None,
            "trophies": (d.get("cha") or 0) + 1,
        }
    if team_champ_id is not None:
        tm = get_team(career, team_champ_id)
        cel["team"] = {"name": tm["name"], "team_id": tm["id"],
                       "colour": tm["colour"]}
    return cel


# ---------------------------------------------------------------------------
# Season rollover + winter break
# ---------------------------------------------------------------------------

def end_of_season(career, rng=None):
    """Champion, prize money, retirements, ageing, contracts, F2
    promotion. Leaves the career in winter_break — the 3-round offer
    flow (feature 6) — so humans AND bots fill empty seats one round
    at a time; nobody signs instantly at season end any more.

    v0.4: the regulation change is NOT applied here any more. The
    adaptation/research state was initialised at round 7 and stays
    pending through the winter break (teams can still adapt/research
    during it); start_next_season() applies it, so the winter break
    "last-minute R&D" has something to act on. career["next_reg_year"]
    / ["next_reg_kind"] already point at the change AFTER the season
    about to start (e.g. 2030 Major at the end of 2028); the pending
    change (into the new season) is recorded in pending_reg_* by
    init_reg_state at round 7.
    """
    rng = rng or random
    # v0.7.1: no illness carries across a season — every ill driver
    # comes back and their seat is theirs again, before any of the
    # standings / retirements / contracts below read the lineups.
    restore_ill_drivers(career, force=True)
    # v1.0.0 junior lock: clears at season rollover — the winter
    # break into the next season is unlocked.
    for d in career["drivers"]:
        d.pop("junior_lock_year", None)
    standings = race_mod.constructor_standings(career)
    # v0.2: driver_standings() also lists replaced drivers (free agents
    # with points), and v0.4.4: any driver who raced in F1 this season
    # (0 points included) — but the champion / retirements / ageing
    # below are for F1 drivers only.
    drivers = [d for d in race_mod.driver_standings(career)
               if d["status"] == "f1"]
    # v0.2: record this season's final driver order BEFORE the points
    # reset below, so the next season opens in this order (all on 0).
    career["prev_driver_order"] = [d["id"] for d in drivers]
    # v0.4: record this season's final constructors' order too — the
    # next season opens in this order, and the winter-break offer
    # resolution processes teams in this order (champion first).
    # v0.7.2: keep the PREVIOUS season's order first — the retirement
    # chance below needs each team's trajectory (places gained vs
    # last season), and this assignment overwrites it.
    prev_order = list(career.get("prev_team_order") or [])
    new_pos = {t["id"]: i + 1 for i, t in enumerate(standings)}
    old_pos = {tid: i + 1 for i, tid in enumerate(prev_order)}
    traj_by_team = {tid: old_pos.get(tid, new_pos[tid]) - new_pos[tid]
                    for tid in new_pos}
    top_perf = max((t.get("perf", 0.0) or 0.0 for t in career["teams"]),
                   default=0.0)
    career["prev_team_order"] = [t["id"] for t in standings]
    # v0.4: snapshot the season just finished for the winter-break
    # review (stats, final standings, head-to-head) — taken BEFORE
    # the points reset below, so it shows the real final numbers.
    # v0.7.3: the snapshot saves the FULL registered driver list —
    # every driver in the season's standings (main drivers, free
    # agents with points, substitutes and mid-season movers — anyone
    # who raced in F1 or scored), not just the main seats. Points /
    # wins / podiums / best finish come from the F1 tally (a T&R
    # driver still racing in F2 reads their f1_* fields, never
    # their F2 points), and the team is their last team. The
    # champion / retirements / ageing below still use the main-seat
    # list (drivers) only.
    all_drivers = race_mod.driver_standings(career)
    season_rows = []
    for d in all_drivers:
        tally = race_mod.f1_tally(d)
        season_rows.append({
            "id": d["id"], "name": d["name"],
            "team": (get_team(career, d.get("team_id")
                              or d.get("last_team_id")) or {}).get("name", ""),
            "team_id": d.get("team_id") or d.get("last_team_id"),
            "points": tally["points"],
            "wins": tally["wins"],
            "podiums": tally["podiums"],
            "best_pos": tally["best_pos"],
            "qual_h2h": d.get("season_qual_h2h", 0),
            "avg_finish": round(d.get("finish_sum", 0) / d["finish_count"], 1)
                          if d.get("finish_count") else None,
        })
    career["last_season"] = {
        "year": career["year"],
        "drivers": season_rows,
        "teams": [{
            "id": t["id"], "name": t["name"], "points": t["points"],
            "wins": t.get("season_wins", 0), "best_pos": t.get("best_pos"),
        } for t in standings],
    }
    if drivers:
        champ = drivers[0]
        champ["cha"] += 1
        champ_team = get_team(career, champ["team_id"])
        # v0.3: the champion-history row records age at the START of
        # the season just finished (ages tick up later in this
        # function), the champion's cumulative trophy count, and the
        # constructors' champion — which may differ from the driver's
        # team (e.g. 2021 Verstappen/Red Bull, Mercedes won the
        # constructors').
        constructors_champ = standings[0]["name"] if standings else ""
        career["champion_history"].append({
            "year": career["year"], "driver": champ["name"],
            "age": champ["age"],
            "team": champ_team["name"] if champ_team else "",
            "points": champ["points"],
            "trophies": champ["cha"],
            "winning_team": constructors_champ,
        })
        if champ_team:
            champ_team["c_wins"] += 1
    # v0.7.0: append the season snapshot for the clickable champion
    # years (season_snapshots, same shape as last_season minus the
    # per-driver stats the detail view does not need) — before the
    # points reset below, so it records the real final numbers.
    # v0.7.2: the live career is passed so the snapshot also captures
    # this season's relationships as they stood at season end.
    career.setdefault("season_snapshots", []).append(
        season_snapshot(career["last_season"], career))
    # v0.7.0: hidden team reputation moves at the season rollover.
    # Constructors' position: P1 +5, P6 0, P11 -5. Driver quality:
    # the average hidden rep of the team's two main drivers, centred
    # on 2.5 and halved (a 4.4-average lineup gains +0.95, a
    # 1.5-average one loses -0.5). One empty seat uses the filled
    # driver's rep; two empty seats skip the quality term. Teams
    # are read from the final standings order, before retirements
    # change the lineups below.
    for pos, team in enumerate(standings, start=1):
        adjust_team_rep(team, (6 - pos) * 1.0)
        mains = [d for d in team_drivers(career, team) if d]
        if mains:
            avg_rep = sum(d.get("rep", 2.0) for d in mains) / len(mains)
            adjust_team_rep(team, (avg_rep - 2.5) * 0.5)
    # v0.7.1 (c): driver reputation at the season rollover —
    # standings vs team, plus the championship bonus. Positions are
    # the FINAL standings: the full drivers' list (free agents with
    # points sort in too, so a replaced driver's position counts)
    # and the final constructors' order. A driver finishing well
    # above their team's place gains; well below loses (capped at
    # +/-0.15). The champion gains +0.5 — or +0.75 when their team
    # did NOT win the constructors' championship. This runs once,
    # here, on top of the per-race components (a) and (b) — no
    # double-counting.
    full_standings = race_mod.driver_standings(career)
    dpos = {d["id"]: i + 1 for i, d in enumerate(full_standings)}
    tpos = {t["id"]: i + 1 for i, t in enumerate(standings)}
    for d in drivers:
        tp = tpos.get(d.get("team_id"), len(standings))
        dp = dpos.get(d["id"], len(full_standings))
        delta = (tp - dp) * DRIVER_REP_SEASON_RATE
        delta = max(-DRIVER_REP_SEASON_CAP,
                    min(DRIVER_REP_SEASON_CAP, delta))
        race_mod.adjust_driver_rep(d, delta)
    if drivers:
        champ = drivers[0]
        champ_team = get_team(career, champ["team_id"])
        won_constructors = bool(
            standings and champ_team and standings[0]["id"] == champ_team["id"])
        bonus = (DRIVER_REP_CHAMPION_BONUS if won_constructors
                 else DRIVER_REP_CHAMPION_BONUS_NON_TOP)
        race_mod.adjust_driver_rep(champ, bonus)
    # F2 champion is promoted to the free-agent pool.
    # v0.7.3: a driver holding an F1 T&R contract while still
    # racing F2 (f2_tr) STAYS eligible for the F2 title — they can
    # win it while a T&R. The champion is the best driver still in
    # F2 (status "f2" or f2_tr). The champion also gets a +0.5 rep
    # boost, on top of the F2 race-result rep earned during the
    # season. A champion who is an f2_tr driver is forced OUT of F2
    # at the rollover but KEEPS their T&R contract (status stays
    # "tr", team kept); a plain F2 champion joins the free-agent
    # pool as before.
    f2_sorted = [d for d in race_mod.f2_standings(career)
                 if d["status"] == "f2" or d.get("f2_tr")]
    if f2_sorted:
        f2_champ = f2_sorted[0]
        race_mod.adjust_driver_rep(f2_champ, DRIVER_REP_F2_CHAMPION_BONUS)
        was_f2_tr = bool(f2_champ.get("f2_tr"))
        if was_f2_tr:
            f2_champ["f2_tr"] = False
            f2_champ["last_team_id"] = None
        else:
            f2_champ["status"] = "free"
            f2_champ["team_id"] = None
            f2_champ["last_team_id"] = None
        f2_champ["points"] = 0
        f2_champ["team_points"] = 0  # v0.2.1: F2 points never carry to F1
        f2_champ["season_wins"] = 0
        f2_champ["season_podiums"] = 0
        f2_champ["season_qual_h2h"] = 0
        f2_champ["best_pos"] = None
        f2_champ["best_finish_round"] = None
        f2_champ["finish_sum"] = 0
        f2_champ["finish_count"] = 0
        log_transfer(career, 
            f"{f2_champ['name']} won F2 and joins the free-agent pool"
            if not was_f2_tr else
            f"{f2_champ['name']} won F2 and leaves the feeder series "
            f"(stays Test & Reserve)")
    # Prize money (Main.py): 1st $12M, others 11 - 0.65*pos.
    # v1.0.2: prize money is the ONLY post-season cash injection —
    # EPSCI (the old local-version system prize money replaced) is
    # removed; both paying for the constructors' finish was a
    # double payment.
    # v0.9.3 (2): the formula lives in rules.prize_money_for_pos —
    # the Standings tab's Projected Prize column reads the same
    # numbers, so the projection matches what is paid here.
    for pos, team in enumerate(standings, start=1):
        team["money"] += rules_mod.prize_money_for_pos(pos)
    # Retirements (F1 drivers, then T&R drivers, then free agents).
    # v0.7.2: the chance now weighs the whole situation —
    # performance, car, reputation and the team's trajectory — and
    # there is no maximum age. v0.7.3: T&R drivers roll too, with
    # their F1 team's context (a T&R driver still racing in F2
    # reads their F1 tally — f1_tally — never their F2 points).
    # v0.7.5: custom retirements — when the master toggle is ON,
    # ONLY the toggled drivers retire (forced) and the random rolls
    # are skipped entirely. When it is OFF, the random rolls run as
    # before and every toggle is cleared.
    retired = []
    if career.get("custom_retirements"):
        for d in list(drivers):
            if d.get("retire_at_season_end"):
                retired.append(d)
        for team in career["teams"]:
            for d in team_tr_drivers(career, team):
                if d.get("retire_at_season_end"):
                    retired.append(d)
        for d in list(free_agents(career)):
            if d.get("retire_at_season_end"):
                retired.append(d)
        # v0.8.0: F2 drivers retire too when toggled — the custom
        # branch is the only retirement path that covers them
        # (random retirements never touch F2; the cleanup below
        # retires them through the same status/tallies reset).
        # An f2_tr driver is status "tr", so they are already in
        # the T&R loop above — this loop only adds plain F2 drivers.
        for d in list(f2_drivers(career)):
            if d.get("retire_at_season_end"):
                retired.append(d)
    else:
        for d in list(drivers):
            team = get_team(career, d["team_id"]) if d.get("team_id") else None
            pos = constructor_pos(career, d["team_id"]) if team else len(career["teams"])
            team_pts = team["points"] if team else 0
            if is_retiring(d["age"], d["cha"], pos, d["points"], team_pts,
                           rep=d.get("rep", 2.5),
                           wins=d.get("season_wins", 0) or 0,
                           trajectory=traj_by_team.get(d.get("team_id"), 0),
                           perf_gap=(top_perf - team["perf"]) if team else 0.0,
                           rng=rng):
                retired.append(d)
        for team in career["teams"]:
            for d in team_tr_drivers(career, team):
                tally = race_mod.f1_tally(d)
                if is_retiring(d["age"], d["cha"],
                               constructor_pos(career, team["id"]),
                               tally["points"], team["points"],
                               rep=d.get("rep", 2.5),
                               wins=tally["wins"] or 0,
                               trajectory=traj_by_team.get(team["id"], 0),
                               perf_gap=top_perf - team["perf"],
                               rng=rng):
                    retired.append(d)
        for d in list(free_agents(career)):
            # No team (worst position: last constructors' place), no
            # forced retirement at any age — the same gentle curve.
            chance = retirement_chance(d["age"], d["cha"], len(career["teams"]),
                                       d["points"], 0,
                                       rep=d.get("rep", 2.5),
                                       wins=d.get("season_wins", 0) or 0)
            if chance > 0 and rng.random() * 100 <= chance:
                retired.append(d)
        # v0.7.5: custom retirements off — every toggle resets.
        for d in career["drivers"]:
            d["retire_at_season_end"] = False
    for d in retired:
        team = get_team(career, d["team_id"]) if d.get("team_id") else None
        if team:
            if team["driver1_id"] == d["id"]:
                team["driver1_id"] = None
            if team["driver2_id"] == d["id"]:
                team["driver2_id"] = None
            d["last_team_id"] = team["id"]  # v0.2.1: record last team
        d["status"] = "retired"
        d["team_id"] = None
        # v0.4.2: a retired driver leaves their academy too.
        d["academy_team_id"] = None
    career["retired_this_season"] = [d["name"] for d in retired]
    # v0.7.3: EVERY retired driver is cleaned off the next season's
    # active standings, whatever they were at retirement — main,
    # T&R or free agent. Their season tallies are zeroed here, AFTER
    # the snapshot above (so they stay in the previous season's
    # history) and BEFORE the ageing loops below. The leak was the
    # free-agent loop skipping retired drivers (so their points and
    # f1_races stayed stale and driver_standings kept listing them
    # next season) and T&R retirees never being reset at all — a
    # retired main driver was reset by the main loop, which is why
    # grid retirees retired cleanly and the others did not.
    for d in retired:
        d["points"] = 0
        d["team_points"] = 0
        d["season_wins"] = 0
        d["season_podiums"] = 0
        d["season_qual_h2h"] = 0
        d["best_pos"] = None
        d["best_finish_round"] = None
        d["finish_sum"] = 0
        d["finish_count"] = 0
        d["f1_races"] = 0
        d["f1_points"] = 0
        d["f1_wins"] = 0
        d["f1_podiums"] = 0
        d["f1_best_pos"] = None
        d["f1_best_finish_round"] = None
        # v0.7.5: a retired driver's toggle is spent.
        d["retire_at_season_end"] = False
    # v0.9.5: retirees outside the main ageing loop below (T&R,
    # free-agent and F2 retirees — their status is already
    # "retired", so the free/F2/T&R loops all skip them) age here,
    # so every retired driver shows their post-rollover age (the
    # v0.7.5 convention the winter-break screen relies on).
    main_ids = {x["id"] for x in drivers}
    for d in retired:
        if d["id"] not in main_ids:
            d["age"] += 1
    # Ageing (v0.4.2: table-driven grow_rating, replacing DSUS),
    # salary recalc, contracts tick down, points reset.
    for i, d in enumerate(drivers):
        old_age = d["age"]
        d["age"] += 1
        d["contract_left"] = max(0, d["contract_left"] - 1)
        team = get_team(career, d["team_id"]) if d.get("team_id") else None
        team_pos = constructor_pos(career, d["team_id"]) if team else len(career["teams"])
        age_val = (d["age"] / 20) * 3.5
        pos_val = (len(drivers) - i) / len(drivers) * 8 if drivers else 0
        val = (d["salary"] * 0.6) + (age_val * 0.2) + (pos_val * 0.2)
        d["salary"] = max(0.5, min(10.0, val))
        d["mv"] = d["salary"]
        d["perf"] = grow_rating(old_age, d["perf"],
                                is_academy=bool(d.get("academy_team_id")),
                                rng=rng)
        d["points"] = 0
        d["team_points"] = 0  # v0.2.1: per-team tally resets with the season
        if d["status"] == "f1":
            # Still racing: last team is their current team (recorded
            # on departure instead). Retired drivers keep theirs.
            d["last_team_id"] = None
        d["season_wins"] = 0
        d["season_podiums"] = 0
        d["season_qual_h2h"] = 0
        d["best_pos"] = None
        d["best_finish_round"] = None
        d["finish_sum"] = 0
        d["finish_count"] = 0
        d["f1_races"] = 0
    for d in free_agents(career):
        if d not in retired:
            old_age = d["age"]
            d["age"] += 1
            d["perf"] = grow_rating(old_age, d["perf"],
                                    is_academy=bool(d.get("academy_team_id")),
                                    rng=rng)
            # v0.2: free agents' points reset with the season, like F1/F2
            # drivers — otherwise a replaced driver's stale points would
            # show in next season's standings.
            d["points"] = 0
            d["team_points"] = 0  # v0.2.1
            d["season_wins"] = 0
            d["season_podiums"] = 0
            d["season_qual_h2h"] = 0
            d["best_pos"] = None
            d["best_finish_round"] = None
            d["finish_sum"] = 0
            d["finish_count"] = 0
            d["f1_races"] = 0
    for d in f2_drivers(career):
        old_age = d["age"]
        d["age"] += 1
        d["perf"] = grow_rating(old_age, d["perf"],
                                is_academy=bool(d.get("academy_team_id")),
                                rng=rng)
        d["points"] = 0
        d["team_points"] = 0  # v0.2.1
        d["season_wins"] = 0
        d["season_podiums"] = 0
        d["season_qual_h2h"] = 0
        d["best_pos"] = None
        d["best_finish_round"] = None
        d["finish_sum"] = 0
        d["finish_count"] = 0
        d["f1_races"] = 0
    # v0.4: T&R drivers age and their contracts tick down too. An
    # expired T&R contract ends the affiliation — the driver becomes
    # a free agent (and is then available for winter-break offers).
    # Their salary is unchanged (no race results to re-price on).
    # Their season tallies reset too: a T&R driver may have raced
    # earlier in the season (then been swapped out), and a stale
    # best finish would otherwise sort them above every carried-over
    # driver when they return to a race seat next season.
    # v0.7.3: a T&R driver still racing in F2 (f2_tr) has their F1
    # tally (f1_*) reset here too — the F2 loop above resets the
    # plain (F2) fields. If their T&R contract expires, they go
    # back to being a plain F2 driver (not a free agent).
    for team in career["teams"]:
        for d in team_tr_drivers(career, team):
            old_age = d["age"]
            d["age"] += 1
            d["contract_left"] = max(0, d["contract_left"] - 1)
            d["perf"] = grow_rating(old_age, d["perf"],
                                    is_academy=bool(d.get("academy_team_id")),
                                    rng=rng)
            d["points"] = 0
            d["team_points"] = 0
            d["season_wins"] = 0
            d["season_podiums"] = 0
            d["season_qual_h2h"] = 0
            d["best_pos"] = None
            d["best_finish_round"] = None
            d["finish_sum"] = 0
            d["finish_count"] = 0
            d["f1_races"] = 0
            d["f1_points"] = 0
            d["f1_wins"] = 0
            d["f1_podiums"] = 0
            d["f1_best_pos"] = None
            d["f1_best_finish_round"] = None
            if d["contract_left"] <= 0:
                if d.get("f2_tr"):
                    d["f2_tr"] = False
                    d["status"] = "f2"
                else:
                    d["status"] = "free"
                d["team_id"] = None
                d["last_team_id"] = team["id"]
                # v0.7.1: record the slot they held, for the
                # winter-break re-sign offer.
                d["last_slot"] = "tr"
                log_transfer(career, 
                    f"{d['name']} left {team['name']} (T&R contract ended)")
    # Contracts that expired: the driver leaves the team and becomes a free agent.
    # v0.9.7 item 3d: anti-rust tracking — a season ended in a main
    # seat resets the counter; any other season (T&R, free agency,
    # F2) adds one. Captured here, while main-seat holders still
    # carry status "f1" (expiries below free them).
    for d in career["drivers"]:
        if d.get("status") == "f1":
            d["seatless_seasons"] = 0
        elif d.get("status") in ("tr", "free", "f2"):
            d["seatless_seasons"] = int(d.get("seatless_seasons") or 0) + 1
    for team in career["teams"]:
        for slot in ("driver1_id", "driver2_id"):
            did = team[slot]
            if not did:
                continue
            d = get_driver(career, did)
            if d and d["status"] == "f1" and d["contract_left"] <= 0 and d not in retired:
                # v0.2.1: leaving at contract end also records the last
                # team (and banks the per-team points, though the season
                # totals are reset just below anyway).
                _release_driver(career, d, team)
                d["status"] = "free"
                team[slot] = None
                log_transfer(career, 
                    f"{d['name']} left {team['name']} (contract ended)")
        if team["driver1_id"] is None and team["driver2_id"] is not None:
            team["driver1_id"], team["driver2_id"] = team["driver2_id"], None
        team["points"] = 0
        team["points_kept"] = 0  # v0.2: banked points reset with the season
        team["best_pos"] = None
        team["best_finish_round"] = None
        team["season_wins"] = 0
        team["tuning"] = 0
        # v0.4.2: the bot academy quota resets with the season.
        team["ai_academy_signed"] = False
    # v0.6: relation contracts tick down one year at season end — a
    # 2-year deal covers exactly two seasons, and is due for renewal
    # in the winter break that follows its last season (see
    # start_next_season, where an unrenewed due deal lapses).
    for team in career["teams"]:
        if team.get("sup_stage", 0) > 0 and team.get("relation_years", 0) > 0:
            team["relation_years"] -= 1
    # Refill the F2 grid from queued / pool rookies.
    refill_f2(career, rng=rng)
    # v0.8.0: agreed secret meetings expire at season end — a
    # meeting is for this season's move, not next year's. Cooldowns
    # expire too (a new season is a fresh start).
    career["meetings"] = []
    career["meeting_cooldowns"] = {}
    # v0.9.7 item 3c: pending driver meeting requests expire with
    # the season too (cooldowns clear with them).
    career["driver_meeting_requests"] = []
    career["driver_meeting_cooldowns"] = {}
    # v0.4: the regulation change into the new year is NOT applied
    # here — it waits for start_next_season(), after the winter
    # break's last-minute R&D. Record the new year and the NEXT
    # change (the one after the season about to start) for the UI.
    new_year = career["year"] + 1
    career["year"] = new_year
    career["season_index"] += 1
    career["next_reg_year"] = new_year + 1
    career["next_reg_kind"] = "Major" if (new_year + 1) % 4 == 2 else "Minor"
    career["round"] = season_length(career)
    # v0.9.5 item 3: while the Team Traits toggle is OFF, the game
    # reshuffles bot traits at the rollover (1-3 changes across the
    # grid). While ON, only the player changes them (in cheats).
    if not career.get("team_traits_custom"):
        auto_change_traits(career, rng=rng)
    # Winter break: 3 rounds of offers (feature 6). Round 1 starts
    # now — bot offers for round 1 are generated when the round opens.
    career["wb_round"] = 1
    career["wb_offers"] = {}
    career["wb_ready"] = []
    career["wb_done"] = False
    # v0.9.5 item 6: fresh approach state for the break.
    career["wb_phase"] = "approaches"
    career["wb_acceptances"] = {}
    career["wb_picks"] = {}
    career["wb_approach_paid"] = {}
    career["wb_meeting_paid"] = {}
    career["wb_last_results"] = []
    if career["season_index"] >= MAX_SEASONS:
        career["phase"] = "finished"
    else:
        career["phase"] = "winter_break"
        # v1.0.2: FIA Announcements are per-season — the finished
        # season's list clears here, so winter-break announcements
        # (team joining/leaving) belong to the season about to start.
        career["fia_announcements"] = []
        start_winter_break_round(career, rng=rng)


def refill_f2(career, rng=None):
    """Top the F2 grid back up to 22 from queued, then pool rookies."""
    rng = rng or random
    f2 = f2_drivers(career)
    while len(f2) < 22:
        nxt = next((d for d in career["drivers"] if d["status"] == "queued"), None)
        if nxt is None:
            nxt = next((d for d in career["drivers"] if d["status"] == "pool"), None)
        if nxt is None:
            break
        nxt["status"] = "f2"
        nxt["team_id"] = None
        f2.append(nxt)


def ai_contract_years(driver, rng=None):
    """v0.3: a bot team signing a driver also picks a contract length
    1–4 years. Rule (documented): bots commit longer to drivers they
    rate highly (rep is the bots' judgement of who's good) — rep 4+
    gets 4 years, rep 3+ gets 2–4, rep 2+ gets 1–3, below that 1–2.
    The draw uses the passed rng so tests stay deterministic."""
    rng = rng or random
    rep = driver.get("rep", 2.0)
    if rep >= 4.0:
        return 4
    if rep >= 3.0:
        return rng.randint(2, 4)
    if rep >= 2.0:
        return rng.randint(1, 3)
    return rng.randint(1, 2)


def empty_seats(career, team):
    return [s for s in (1, 2)
            if not team["driver1_id" if s == 1 else "driver2_id"]]


# ---------------------------------------------------------------------------
# Winter break — 3 rounds of offers (feature 6)
# ---------------------------------------------------------------------------

def wb_constructors_order(career):
    """Last season's final constructors' order (champion first) —
    the order winter-break offers are processed in, and the order a
    driver picks from. Falls back to the current constructor
    standings when there is no snapshot (migrated v5 save)."""
    snap = career.get("last_season") or {}
    order = [t["id"] for t in (snap.get("teams") or [])]
    if order:
        known = {t["id"] for t in career["teams"]}
        return [tid for tid in order if tid in known] + \
               [t["id"] for t in career["teams"] if t["id"] not in order]
    return [t["id"] for t in race_mod.constructor_standings(career)]


def winter_break_review(career, team_id=None):
    """v0.4.1: the last-season review for the winter-break card —
    final driver standings (top 5), final constructors (top 5), and
    the head-to-head of the given team's two main drivers LAST
    season. The head-to-head is read from the last_season snapshot,
    not the current lineup, so it still works when a driver has
    since left (e.g. Piastri after his McLaren contract ended):
    the team's current main drivers are preferred, and any gap is
    filled from the snapshot's other drivers for that team. No
    reputation is ever included — it is bot-only data."""
    snap = career.get("last_season") or {}
    drivers = list(snap.get("drivers") or [])
    teams = list(snap.get("teams") or [])
    h2h = []
    if team_id:
        team = get_team(career, team_id)
        by_id = {d["id"]: d for d in drivers}
        current = [team["driver1_id"], team["driver2_id"]] if team else []
        h2h = [by_id[did] for did in current if did in by_id]
        for d in drivers:
            if len(h2h) >= 2:
                break
            if d.get("team_id") == team_id and d not in h2h:
                h2h.append(d)
    return {
        "year": snap.get("year"),
        "drivers": drivers[:5],
        "teams": teams[:5],
        "head_to_head": h2h,
    }


def season_snapshot(season, career=None):
    """v0.7.0: strip a last_season-shaped dict down to the season
    snapshot stored in career['season_snapshots'] (and used by the
    clickable champion years) — the standings only, no per-driver
    head-to-head / average-finish stats.
    v0.7.2: when the live career is passed (the rollover, and the
    last_season fallback in get_season_detail), each team entry also
    captures that season's relationship state as it stood at season
    end — its supplier (id, name, customer/junior stage) and the
    teams it supplies (id, name, kind) — so the detail view shows
    the relationships AS THEY WERE that year, never the live ones.
    Snapshots built without a career (the migration rebuild of
    older saves) carry no relationship data; only the 2026 snapshot
    is backfilled, from the 2026 grid (see f1/saves.py).
    v0.9.1 (10): each driver entry also carries their cumulative
    championships (cha) AT SNAPSHOT TIME. The live driver dicts
    are the source — at the rollover the snapshot is built after
    end_of_season has already incremented the new champion, so
    the champion's snapshot cha includes this title. A snapshot
    built without a career falls back to the season row's own cha
    (0 for old data — get_season_detail derives it from
    champion_history instead)."""
    teams = [{
        "id": t["id"], "name": t["name"], "points": t["points"],
        "wins": t.get("wins", 0), "best_pos": t.get("best_pos"),
    } for t in (season.get("teams") or [])]
    if career is not None:
        live = {t["id"]: t for t in career.get("teams") or []}
        rel = {}
        for entry in teams:
            lt = live.get(entry["id"]) or {}
            sup = live.get(lt.get("supplier_id")) if lt.get("supplier_id") else None
            rel[entry["id"]] = {
                "supplier_id": sup["id"] if sup else None,
                "supplier_name": sup["name"] if sup else None,
                "sup_stage": int(lt.get("sup_stage") or 0),
            }
        for entry in teams:
            entry.update(rel[entry["id"]])
            entry["supplies"] = [{
                "id": t["id"], "name": t["name"],
                "kind": "junior" if rel[t["id"]]["sup_stage"] == 2 else "customer",
            } for t in teams if rel[t["id"]]["supplier_id"] == entry["id"]]
    live_drivers = {}
    if career is not None:
        live_drivers = {d["id"]: d for d in career.get("drivers") or []}

    def _snapshot_cha(d):
        live = live_drivers.get(d.get("id")) if d.get("id") else None
        if live is not None:
            return live.get("cha") or 0
        return d.get("cha") or 0

    return {
        "year": season.get("year"),
        "drivers": [{
            "name": d["name"], "team": d.get("team", ""),
            "team_id": d.get("team_id"), "points": d["points"],
            "wins": d.get("wins", 0), "podiums": d.get("podiums", 0),
            "best_pos": d.get("best_pos"),
            "cha": _snapshot_cha(d),
        } for d in (season.get("drivers") or [])],
        "teams": teams,
    }


def winter_break_recap(career):
    """v0.7.0: the 'Season {year} in review' panel for the top of
    the winter-break screen — Top 8 drivers and Top 5 constructors
    from the last_season snapshot, plus the round winners from
    race_history for the season just finished (winner = race pos 1;
    a 'DNF' pos is a string and can never equal 1, so it is simply
    never the winner). Returns empty lists when there is no
    snapshot yet (a season has never completed)."""
    snap = career.get("last_season") or {}
    year = snap.get("year")
    winners = []
    if year is not None:
        entries = sorted(
            (e for e in career.get("race_history") or []
             if e.get("year") == year and e.get("race")),
            key=lambda e: e.get("round") or 0)
        for e in entries:
            win = next((r for r in (e.get("race") or [])
                        if r.get("pos") == 1), None)
            if win:
                winners.append({
                    "round": e.get("round"), "circuit": e.get("circuit"),
                    "driver": win.get("driver"), "team": win.get("team"),
                    "team_id": win.get("team_id"),
                })
    return {
        "year": year,
        "drivers": list(snap.get("drivers") or [])[:8],
        "teams": list(snap.get("teams") or [])[:5],
        "winners": winners,
    }


# v0.9.3 (3): titles won BEFORE 2000 by drivers who still appear in
# the 2000+ standings — the champion-history rows start at 2000, so
# a champion with no row at or before the year would derive 0
# without this seed (Häkkinen 1998/99, Villeneuve 1997). A champion
# WITH rows needs no seed: their rows' trophies already count the
# pre-2000 titles (Schumacher's 2000 row is 3).
PRE_2000_TITLES = {"Mika Häkkinen": 2, "Jacques Villeneuve": 1}


def _cumulative_trophies(career, driver_name, year):
    """v0.9.1 (10): a driver's cumulative championships as of a
    year, derived from champion_history — the trophies of their
    most recent championship row at or before that year (0 if they
    were never champion before that year). The rows go back to
    2000 (v0.9.3), so Alonso's 2005/06 and Räikkönen's 2007 titles
    resolve; a champion whose titles are all pre-2000 (Häkkinen,
    Villeneuve) reads their PRE_2000_TITLES seed instead. Game
    years use the snapshot's cha instead, which is seeded from
    the real record."""
    best = 0
    best_year = None
    for r in career.get("champion_history") or []:
        if r.get("driver") != driver_name:
            continue
        y = r.get("year")
        if y is None or y > year:
            continue
        if best_year is None or y > best_year:
            best_year = y
            best = r.get("trophies") or 0
    return max(best, PRE_2000_TITLES.get(driver_name, 0))


def get_season_detail(career, year):
    """v0.7.0: the full standings for one season, for the clickable
    champion years. In-game years (2026+) come from
    season_snapshots (falling back to last_season for the season
    just finished, in case the snapshot was never written); real
    years 2000-2025 come from the baked-in REAL_STANDINGS. Returns
    {year, source, has_relations, drivers, constructors} — drivers
    carry pos, name, team, team_id (in-game only), points, wins and
    cha (cumulative championships AS OF that year, so the year view
    shows the same trophy count format as the live results);
    constructors carry pos, name, points, wins, plus the SNAPSHOT's
    relationship data (supplier_id, supplier_name, sup_stage,
    supplies) when the snapshot has it — or None when the year has
    no recorded standings. Team reputation is never part of a season
    detail."""
    try:
        year = int(year)
    except (TypeError, ValueError):
        return None
    if year >= 2026:
        snap = next((s for s in career.get("season_snapshots") or []
                     if s.get("year") == year), None)
        if snap is None and (career.get("last_season") or {}).get("year") == year:
            snap = season_snapshot(career["last_season"], career)
        if snap is None:
            return None
        # v0.7.2: constructors carry the SNAPSHOT's relationship data
        # (supplier + supplied teams as they were that year). A
        # snapshot built before v0.7.2 has none of these fields — the
        # detail then shows no relationship info at all, never the
        # live teams' current relations.
        has_relations = any("supplier_id" in t for t in (snap.get("teams") or []))
        return {
            "year": year, "source": "game", "has_relations": has_relations,
            "drivers": [{
                "pos": i + 1, "name": d["name"],
                "team": d.get("team", ""), "team_id": d.get("team_id"),
                "points": d["points"], "wins": d.get("wins", 0),
                # v0.9.1 (10): cumulative championships AS OF this
                # season — the snapshot's cha when it has one, else
                # derived from champion_history (covers snapshots
                # built before v0.9.1, which carry no cha).
                "cha": (d.get("cha") or 0)
                       or _cumulative_trophies(career, d["name"], year),
            } for i, d in enumerate(snap.get("drivers") or [])],
            "constructors": [{
                "pos": i + 1, "name": t["name"],
                "points": t["points"], "wins": t.get("wins", 0),
                "supplier_id": t.get("supplier_id"),
                "supplier_name": t.get("supplier_name"),
                "sup_stage": t.get("sup_stage"),
                "supplies": list(t.get("supplies") or []),
            } for i, t in enumerate(snap.get("teams") or [])],
        }
    real = REAL_STANDINGS.get(str(year))
    if not real:
        return None
    return {
        "year": year, "source": "real",
        "drivers": [{
            "pos": d.get("pos"), "name": d["name"],
            "team": d.get("team", ""), "team_id": None,
            "points": d["points"], "wins": d.get("wins", 0),
            # v0.9.1 (10): the baked standings carry no cha — derive
            # it from champion_history (Hamilton 2014 -> 2, 2020 -> 7).
            "cha": _cumulative_trophies(career, d["name"], year),
        } for d in (real.get("drivers") or [])],
        "constructors": [{
            "pos": c.get("pos"), "name": c["name"],
            "points": c["points"], "wins": c.get("wins", 0),
        } for c in (real.get("constructors") or [])],
    }


def start_winter_break_round(career, rng=None):
    """Open a winter-break round: bot teams make their approaches
    for this round (one round at a time, like humans — no more
    insta-signing the best drivers), and bot teams do last-minute
    regulation R&D (adapt, then research) while the change is
    pending. Human approaches are submitted by the players
    themselves. v0.9.5 item 6: each round starts in the
    "approaches" phase with fresh approach costs."""
    rng = rng or random
    career["wb_phase"] = "approaches"
    career["wb_acceptances"] = {}
    career["wb_picks"] = {}
    career["wb_approach_paid"] = {}
    career["wb_meeting_paid"] = {}
    # v0.9.0 (13/14): the grid changes FIRST — a cheats-forced join /
    # leave queued for this break, and the bot teams' leaving rolls
    # (spread evenly across the three WB rounds) — so a team that
    # joins gets its offers in this same round, and a team that
    # leaves frees its drivers for this round's offers.
    if career.get("wb_round", 1) == 1:
        process_cheat_grid_queue(career, rng=rng)
    bot_team_leave_roll(career, rng=rng)
    # v0.9.7 item 2: bots answer last round's counter-proposals
    # now (Matthew's following-round timing), before this round's
    # fresh proposals are made.
    resolve_pending_counter_proposals(career, rng=rng)
    for team in career["teams"]:
        if team["is_ai"]:
            bot_winter_offers(career, team, rng=rng)
            bot_winter_rd(career, team)
            # v0.6: bot relation proposals / renewals / caps / WANTED.
            bot_winter_relations(career, team, rng=rng)
    # v0.9.7 item 3c: driver-initiated meetings for this round —
    # after the bots' approaches, so a bot accepting a request can
    # add the approach to its round's list.
    driver_meeting_step(career, rng=rng)


def _bot_offer_bribe(career, team, pick):
    """v0.8.0: a bot bribes a happy driver up to the want, never an
    unhappy one (the want is $0 then — bribing an unhappy driver is
    wasted). Returns the bribe $M (0 when none), only when the team
    keeps at least $1M after paying it."""
    want = bribe_want_for(career, team["id"], pick)
    if want <= 0:
        return 0.0
    if team["money"] - want < 1.0:
        return 0.0
    return want


def wb_is_resign(career, team_id, d):
    """v0.9.5 item 6: an approach to re-sign the team's own expired
    driver (a free agent whose last team is this one). Re-sign
    approaches do not count toward the exponential approach cost."""
    return (d is not None and d.get("status") == "free"
            and d.get("last_team_id") == team_id)


def _wb_countable(approaches, career, team_id):
    """How many of a team's approaches count toward the approach
    cost (re-signs are free)."""
    n = 0
    for off in approaches or []:
        d = get_driver(career, off.get("driver_id"))
        if not wb_is_resign(career, team_id, d):
            n += 1
    return n


# v0.9.6 item 4: bot winter-break poaching — rare by design. A bot
# only considers it for a genuinely elite driver (near the top of
# the 1.0-5.0 rep scale), only into an empty main seat, only when
# the driver is a clear upgrade on the free pool, and only when the
# full upfront bill (meeting setup + poach fee + meeting bribe +
# the approach itself) leaves a comfortable buffer. Even then it
# usually passes (WB_POACH_CHANCE), and the secret meeting itself
# can fail — a failed setup means the 3-round winter-break
# cooldown, exactly like a player's.
WB_POACH_ELITE_REP = 4.0
WB_POACH_REP_MARGIN = 0.3
WB_POACH_MIN_BUFFER = 6.0
WB_POACH_CHANCE = 0.35


def _bot_wb_poach(career, team, seats, pool, rng):
    """v0.9.6 item 4: a bot's one possible winter-break poach this
    round. Returns (driver, seat) when the bot should approach a
    contracted elite driver for an empty main seat — with an
    agreed secret meeting already in place (the $0.5M setup paid) —
    or None. At most one meeting is requested per bot per round,
    and only for the best affordable candidate. Bots judge the
    target on reputation (their established market signal) plus
    their own money and seats — the same information class their
    other market decisions use."""
    if not seats:
        return None
    best_free_rep = max((d["rep"] for d in pool), default=0.0)
    # v0.9.7 item 3a/3d: the v0.9.6 gates, widened by the anti-rust
    # logic — elite now means rep >= WB_POACH_ELITE_REP OR top-
    # percentile in the field, and the longer an elite driver has
    # sat without a main seat, the smaller the margin they must
    # clear over the free pool and the likelier the bot is to act
    # (chance 0.35 -> up to 0.80). The empty-seat, full-bill and
    # buffer gates are unchanged, so poaching stays uncommon.
    cands = [d for d in career["drivers"]
             if d["status"] in ("f1", "tr")
             and d.get("team_id") and d["team_id"] != team["id"]
             and not d.get("ill_until_round")
             and (d["rep"] >= WB_POACH_ELITE_REP
                  or is_elite_driver(career, d))
             and d["rep"] >= best_free_rep + max(
                 0.0, WB_POACH_REP_MARGIN
                 - 0.1 * int(d.get("seatless_seasons") or 0))
             and meeting_cooldown_left(career, team["id"], d["id"]) == 0]
    if not cands:
        return None
    cands.sort(key=lambda d: (-market_candidate_weight(career, d),
                              d["salary"], d["name"]))
    seat = seats[0]
    for d in cands:
        q = sign_cost(career, team["id"], d["id"], ("seat", seat))
        if not q:
            continue
        bribe = _bot_offer_bribe(career, team, d)
        # The full upfront bill: meeting setup + poach fee + the
        # meeting bribe + this approach's own cost (it leads the
        # wish list, so it is the round's first countable approach).
        upfront = MEETING_COST + q["poach_fee"] + bribe \
            + approach_total_cost(1)
        if team["money"] - upfront < WB_POACH_MIN_BUFFER:
            continue
        # Worth it on paper — but poaching stays uncommon even
        # then, so the bot usually lets it pass. A long-sidelined
        # elite is the exception: the chance grows with their
        # seatless seasons (capped at 0.80).
        chance = min(0.80, WB_POACH_CHANCE
                     + 0.15 * int(d.get("seatless_seasons") or 0))
        if rng.random() >= chance:
            return None
        if agreed_meeting(career, team["id"], d["id"],
                          ("seat", seat)) is None:
            ok, _why = request_meeting(
                career, team["id"], d["id"], ("seat", seat),
                bribe=bribe, rng=rng)
            if not ok:
                continue
        if agreed_meeting(career, team["id"], d["id"],
                          ("seat", seat)) is not None:
            return d, seat
        return None  # the meeting was refused — cooldown applies
    return None


def bot_winter_offers(career, team, rng=None):
    """v0.4 bot parity, v0.9.5 item 6: a bot team's winter-break
    APPROACHES for one round. No fixed cap — the exponential
    approach cost is the limit, and bots are cost-aware: they
    approach their top candidates (two per empty seat, so a refusal
    still leaves an option) while the marginal cost stays inside a
    budget scaled to their bank. Approaches target EMPTY seats
    only (winter-break signings fill empty seats — the old
    full-lineup "improvement offer" never signed anyone under the
    old resolution and is gone). The normal pool is free agents /
    F2 drivers (never another team's academy junior); v0.9.6 item
    4 adds a rare exception — a bot may hold a secret meeting and
    approach a contracted elite driver when the poach is clearly
    worth the money (see _bot_wb_poach)."""
    rng = rng or random
    # v0.9.7 item 3b (winter-break side): a bot may release a
    # contracted main driver who badly struggled last season when
    # a clearly better alternative is on the market and the break
    # fee is affordable — the seat then fills through approaches
    # like any other empty seat. Rare by construction (score >=
    # 0.65, a clear upgrade waiting, money for the fee + buffer).
    if career.get("wb_round", 1) == 1:
        for seat in (1, 2):
            slot = "driver1_id" if seat == 1 else "driver2_id"
            inc = get_driver(career, team[slot]) if team[slot] else None
            if not inc or (inc.get("contract_left") or 0) <= 0:
                continue
            if _last_season_struggle(career, team, inc) < STRUGGLE_WB_RELEASE_SCORE:
                continue
            alts = [d for d in career["drivers"]
                    if d["status"] in ("free", "f2", "tr")
                    and d.get("team_id") != team["id"]
                    and not d.get("ill_until_round")
                    and _clearly_better(career, d, inc)]
            if not alts:
                continue
            fee = break_fee_for_driver(career, inc)
            if team["money"] - fee < MARKET_MIN_BUFFER:
                continue
            if rng.random() < 0.5:
                record_bot_drop(career, team, inc)
                release_driver(career, team["id"], inc["id"])
                break
    pool = _filter_rehire_blocked(career, team, [
        d for d in career["drivers"]
        if d["status"] in ("free", "f2")
        and not (d.get("academy_team_id")
                 and d["academy_team_id"] != team["id"])])
    pool.sort(key=lambda d: (-d["rep"], d["salary"], d["name"]))
    # A junior team prefers a WANTED driver (cash bounty): rank
    # wanted drivers first, then by reputation.
    wanted_ids = {w["driver_id"] for w in (team.get("wanted") or [])}
    pool.sort(key=lambda d: (0 if d["id"] in wanted_ids else 1,
                             -d["rep"], d["salary"], d["name"]))
    wish = []  # (driver, target, seat) in approach order
    seats = empty_seats(career, team)
    used = set()
    # v0.9.6 item 4: the rare bot poach is decided FIRST — an
    # agreed secret meeting with a contracted elite driver puts
    # them at the front of the wish list for their seat. The
    # meeting setup is already paid; the approach itself is
    # priced by the trimming below.
    poach = _bot_wb_poach(career, team, seats, pool, rng)
    if poach is not None:
        pd, pseat = poach
        wish.append((pd, "seat", pseat))
        used.add(pd["id"])
    for seat in seats:
        # v0.9.7 item 3a: approach candidates are sampled by
        # market weight (rep^2 x anti-rust urgency) instead of
        # taken in strict rep order — an elite candidate MOST
        # LIKELY leads the wish list, but a new name can still
        # edge in. A WANTED driver keeps their bounty preference,
        # and the bot's own expired driver who struggled last
        # season is deprioritised (item 3b: not re-signed by
        # default when they were clearly beaten).
        cands = [d for d in pool if d["id"] not in used]
        weights = []
        for d in cands:
            w = market_candidate_weight(career, d)
            if d["id"] in wanted_ids:
                w *= 4.0
            if wb_is_resign(career, team["id"], d) and \
                    _last_season_struggle(career, team, d) >= STRUGGLE_ACT_SCORE:
                w *= 0.4
            weights.append(w)
        for d in _weighted_sample(cands, weights, 2, rng):
            wish.append((d, "seat", seat))
            used.add(d["id"])
    # T&R: approach up to two young candidates (the bot picks one
    # from the acceptances). v0.4.2 fine rule: a 3rd+ T&R driver
    # only when the bank stays over $50M after a season of fines.
    # v0.8.1: only ~40% of bot teams plan a T&R signing.
    trs = active_tr_drivers(career, team)
    if _ai_season_plan(career, team, "tr"):
        fine_after = extra_driver_fine(len(trs) + 1, TR_FINE_FREE_COUNT)
        affordable = (len(trs) < TR_FINE_FREE_COUNT
                      or team["money"] - rounds_per_season(career) * fine_after > 50)
        if affordable:
            young = [d for d in pool if d["age"] <= 25 and d["id"] not in used]
            for d in young[:2]:
                wish.append((d, "tr", None))
                used.add(d["id"])
    # Cost-aware trimming: keep approaches in wish order while the
    # total approach cost stays inside the budget. A team with an
    # empty seat always keeps at least its first approach.
    budget = (max(1.0, team["money"] * 0.20) if seats
              else max(0.5, team["money"] * 0.10))
    offers = []
    countable = 0
    for d, target, seat in wish:
        is_resign = wb_is_resign(career, team["id"], d)
        if not is_resign:
            new_total = approach_total_cost(countable + 1)
            if new_total > budget and offers:
                continue
            if new_total > team["money"] and offers:
                continue
            countable += 1
        offers.append({"driver_id": d["id"], "target": target,
                       "seat": seat,
                       "years": ai_contract_years(d, rng=rng),
                       "bribe": _bot_offer_bribe(career, team, d)})
    cost = approach_total_cost(countable)
    # A bot taking over a team mid-round (a lobby kick) replaces
    # approaches a human already paid for — refund that payment
    # before charging the bot's own, so the team never pays twice.
    refund = float((career.get("wb_approach_paid") or {}).get(team["id"], 0.0))
    if refund > 0:
        team["money"] = round(team["money"] + refund, 2)
    if cost > 0:
        team["money"] = round(team["money"] - cost, 2)
    career.setdefault("wb_approach_paid", {})[team["id"]] = cost
    career.setdefault("wb_offers", {})[team["id"]] = offers


def bot_winter_rd(career, team):
    """v0.4 bot parity: last-minute regulation R&D during the winter
    break. Adapt first (up to what the team can afford, keeping a
    $1M buffer), then research toward the trait-scaled target.
    v0.9.5 items 2-3: the old "a tenth of the leftover" is gone —
    bots finish adapting and put a meaningful share of what is
    left into reg research (save-for-future bots most of all)."""
    if not team.get("reg_pending"):
        return
    if team["money"] is None:
        return
    unadapted = float(team.get("reg_unadapted") or 0.0)
    if unadapted > 0:
        budget = max(0.0, team["money"] - 1.0)
        points = min(unadapted, budget / REG_ADAPT_COST_PER_POINT)
        if points > 0:
            do_reg_adapt(career, team["id"], points=points)
    if float(team.get("reg_unadapted") or 0.0) <= 0:
        plan = bot_reg_plan(career, team)
        want = plan["research_target"] - float(team.get("reg_research") or 0.0)
        leftover = max(0.0, team["money"] - 1.0)
        if want > 0 and leftover > 0:
            spend = min(want, leftover * trait_params(team)["research_share"])
            if spend > 0.05:
                do_reg_research(career, team["id"], round(spend, 2))


def submit_winter_offers(career, team_id, offers):
    """A human team submits its APPROACHES for the current
    winter-break round (v0.9.5 item 6). offers is a list of
    {driver_id, target: 'seat'|'tr', seat: 1|2|null, years: 1-4,
    bribe?: $M}. There is no limit on the number of approaches —
    instead they cost money: the total for n countable approaches
    in a round is $0.5M x 2^(n-1), charged incrementally (re-signs
    of the team's own expired drivers are free; re-submitting
    re-prices the round's approaches, refunding removals).
    Approaches target EMPTY main seats only. Poaching a contracted
    driver (or another team's academy junior) needs an agreed
    secret meeting for that target, exactly like mid-season. A
    team with an empty main seat MUST include at least one
    main-seat approach. Returns (ok, message)."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if career.get("phase") != "winter_break":
        return False, "Not in winter break."
    if career.get("wb_phase") == "picking":
        return False, ("Approaches are closed for this round — the "
                       "drivers have responded. Pick from your acceptances.")
    if not isinstance(offers, list):
        return False, "Approaches must be a list."
    seen_drivers = set()
    cleaned = []
    total_bribe = 0.0
    total_poach = 0.0
    seat_approaches = 0
    for off in offers:
        if not isinstance(off, dict):
            return False, "Each approach needs a driver and a target."
        d = get_driver(career, off.get("driver_id"))
        if not d or d["status"] not in ("free", "f2", "f1", "tr"):
            return False, "That driver is not available for approaches."
        if d.get("ill_until_round"):
            return False, (f"{d['name']} is {d.get('ill_label') or 'ill'} and "
                           f"cannot be approached while they recover.")
        if d["status"] in ("f1", "tr") and d.get("team_id") == team["id"]:
            return False, f"{d['name']} already races for your team."
        if d["id"] in seen_drivers:
            return False, f"{d['name']} already has an approach from you this round."
        seen_drivers.add(d["id"])
        try:
            years = int(off.get("years", 2))
        except (TypeError, ValueError):
            return False, "Contract length must be 1–4 years."
        if not 1 <= years <= 4:
            return False, "Contract length must be 1–4 years."
        # v0.8.0: the optional bribe on an approach — an upfront
        # signing cost, paid only if the driver signs with this team.
        try:
            bribe = float(off.get("bribe") or 0.0)
        except (TypeError, ValueError):
            return False, "The bribe must be a number."
        if bribe < 0:
            return False, "The bribe cannot be negative."
        total_bribe += bribe
        target = off.get("target")
        if target == "seat":
            seat = off.get("seat")
            if seat not in (1, 2):
                return False, "A main-seat approach needs seat 1 or 2."
            # Winter-break signings fill empty seats (the established
            # rule) — an approach to an occupied seat cannot sign.
            slot = "driver1_id" if seat == 1 else "driver2_id"
            if team[slot]:
                occupant = get_driver(career, team[slot])
                return False, (f"Seat {seat} is occupied by "
                               f"{occupant['name'] if occupant else 'a driver'} "
                               f"— winter-break signings fill empty seats. "
                               f"Approach drivers for your empty seat, or "
                               f"for a T&R slot.")
            seat_approaches += 1
            tgt = ("seat", seat)
        elif target == "tr":
            seat = None
            tgt = ("tr", None)
        else:
            return False, "An approach must target a main seat or a T&R slot."
        # v0.9.5 item 6: poaching a contracted driver (or another
        # team's academy junior) needs an agreed secret meeting for
        # that target, exactly like mid-season. The poach fee + the
        # meeting's bribe must fit the team's money alongside this
        # round's bribes and approach cost (checked below).
        if is_poach(career, team_id, d):
            meeting = agreed_meeting(career, team_id, d["id"], tgt)
            if meeting is None:
                return False, (f"You need a secret meeting with {d['name']} "
                               f"before you can approach them — request one "
                               f"from the Driver Market.")
            q = sign_cost(career, team_id, d["id"], tgt)
            meeting_bribe = float(meeting.get("bribe") or 0.0)
            poach_fee = (q or {}).get("poach_fee", 0.0)
            total_poach += poach_fee + meeting_bribe
        cleaned.append({"driver_id": d["id"], "target": target,
                        "seat": seat, "years": years, "bribe": bribe})
    if empty_seats(career, team) and not seat_approaches:
        return False, "Your lineup is not full — approach at least one driver for a main seat."
    # v0.9.5 item 6: the exponential approach cost. Re-submitting
    # re-prices the round (removals refund); the bribes + poach fees
    # must still fit after the approach cost is paid.
    countable = _wb_countable(cleaned, career, team["id"])
    new_paid = approach_total_cost(countable)
    paid_so_far = float((career.get("wb_approach_paid") or {}).get(team["id"], 0.0))
    delta = round(new_paid - paid_so_far, 2)
    if team["money"] - delta < total_bribe + total_poach:
        return False, (f"Not enough money — the approach cost "
                       f"(${new_paid:.2f}M for {countable} approach"
                       f"{'es' if countable != 1 else ''}) plus "
                       f"${total_bribe + total_poach:.2f}M of bribes/fees "
                       f"exceeds your ${team['money'] + paid_so_far:.2f}M.")
    if delta:
        team["money"] = round(team["money"] - delta, 2)
    career.setdefault("wb_approach_paid", {})[team["id"]] = new_paid
    career.setdefault("wb_offers", {})[team["id"]] = cleaned
    return True, (f"Approaches submitted ({len(cleaned)}) — approach "
                  f"cost ${new_paid:.2f}M ✓")


def winter_next(career, team_id, rng=None):
    """A team hits NEXT for the current winter-break round.
    v0.9.5 item 6: each round has two phases. In the APPROACHES
    phase, NEXT locks the approaches; when every human is ready
    the drivers respond (acceptances) and the round moves to the
    PICKING phase. In the picking phase, NEXT confirms the team's
    picks; when every human is ready the signings resolve and the
    next round opens (or the break ends after round 3).
    Returns (ok, advanced, message)."""
    team = get_team(career, team_id)
    if not team:
        return False, False, "No such team."
    if career.get("phase") != "winter_break":
        return False, False, "Not in winter break."
    picking = career.get("wb_phase") == "picking"
    if not picking and empty_seats(career, team):
        mine = (career.get("wb_offers") or {}).get(team["id"]) or []
        if not any(o.get("target") == "seat" for o in mine):
            return False, False, "Your lineup is not full — approach at least one driver for a main seat."
    if team["id"] not in (career.get("wb_ready") or []):
        career.setdefault("wb_ready", []).append(team["id"])
    # Only human teams need to hit NEXT — bot teams act when the
    # round opens / when acceptances are computed.
    human_ids = [t["id"] for t in human_teams(career)]
    if not all(tid in (career.get("wb_ready") or []) for tid in human_ids):
        n = len([tid for tid in (career.get("wb_ready") or []) if tid in human_ids])
        return True, False, f"Winter break: waiting for the other teams ({n}/{len(human_ids)}) ✓"
    if not picking:
        # Approaches locked: drivers respond, bots pick, and the
        # round moves to the picking phase.
        compute_wb_acceptances(career, rng=rng)
        career["wb_phase"] = "picking"
        career["wb_ready"] = []
        return True, False, ("The drivers have responded — pick from "
                             "your acceptances, then hit NEXT.")
    # Picking confirmed: resolve the round's signings.
    resolve_winter_break_round(career, rng=rng)
    # v0.6.6: a resolved winter-break round counts as a round for
    # pending contract-break notices — the tick happens here, once
    # per winter-break round (even the last one, before the season
    # starts).
    _tick_relation_notices(career)
    # v0.8.0: a winter-break round counts as a round for the
    # secret-meeting cooldowns too. v0.9.5 item 4: and for the
    # supply-offer rejection cooldowns.
    tick_meeting_cooldowns(career)
    tick_relation_cooldowns(career)
    if career.get("wb_round", 1) >= WINTER_BREAK_ROUNDS:
        # v0.9.7 item 2: a counteroffer made in the final round
        # has no following round — bots answer it now, before the
        # season starts, so it is never left hanging.
        resolve_pending_counter_proposals(career, rng=rng, force=True)
        autofill_winter_break(career, rng=rng)
        career["wb_done"] = True
        return True, True, "Winter break complete — the new season is ready to start."
    career["wb_round"] = career.get("wb_round", 1) + 1
    career["wb_ready"] = []
    start_winter_break_round(career, rng=rng)
    return True, True, f"Winter-break round {career['wb_round']} — make your approaches."


def wb_preference_score(career, d, team_id, off):
    """v0.9.5 item 6: how much a driver prefers one team's approach
    (higher = more preferred). Primarily the team's constructors'
    standing (Matthew's rule), with team reputation and the
    driver's happiness with the team as contributing factors —
    plus the established bends: the rep quiet drop, the academy
    loyalty boost, a bribe that meets the driver's want, main seat
    over T&R, and a small pull toward longer contracts."""
    order = wb_constructors_order(career)
    pos = {tid: i + 1 for i, tid in enumerate(order)}
    fallback = len(order) + 1
    team = get_team(career, team_id)
    real = pos.get(team_id, fallback)
    eff = real + wb_rep_drop(team_rep_of(team))
    if d.get("academy_team_id") == team_id:
        eff = max(1, eff - ACADEMY_LOYALTY_BOOST)
    want = bribe_want_for(career, team_id, d)
    if want > 0 and float((off or {}).get("bribe") or 0.0) >= want:
        eff = max(1, eff - 1)
    score = -float(eff)
    if d.get("academy_team_id") == team_id:
        # The academy-first tie-break (v0.4): at equal effective
        # position the academy team wins its own junior.
        score += 0.25
    score += (happiness_with(d, team_id) - 3.0) * 0.5
    score += (team_rep_of(team) - 50.0) * 0.01
    score += 1.5 if (off or {}).get("target") == "seat" else -1.5
    score += 0.05 * int((off or {}).get("years") or 2)
    return score


def _wb_offer_winners(career, offers_by_team, exclude=None):
    """For each driver with winter-break approaches, the team the
    driver most prefers (wb_preference_score — standings first,
    then reputation and happiness). Returns {driver_id: team_id}.
    exclude is a set of (driver_id, team_id) pairs to skip."""
    winners = {}
    exclude = exclude or set()
    for team_id, offers in (offers_by_team or {}).items():
        for off in offers:
            did = off.get("driver_id")
            if (did, team_id) in exclude:
                continue
            d = get_driver(career, did)
            if not d:
                continue
            score = wb_preference_score(career, d, team_id, off)
            if did not in winners or score > winners[did][0]:
                winners[did] = (score, team_id)
    return {did: tid for did, (_score, tid) in winners.items()}


def _wb_driver_acceptances(career, d, approaches, rng):
    """v0.9.5 item 6: which teams a driver is willing to sign for.
    approaches is [(team_id, approach)] for this driver. A driver
    accepts approaches that are competitive with their best option
    (within 8 preference points — roughly 8 constructors' places):
    a driver keeps a midfield seat offer as a fallback while a top
    team courts them, but refuses a backmarker's approach when the
    front of the grid wants them. A driver with one approach
    always accepts it. Two established
    refusals still apply: an unhappy driver mostly turns down
    their old team's re-sign approach (70% / 90%), and a contracted
    driver will not move to a clearly worse situation than their
    current one (the secret meeting got them talking; the move
    still has to make sense)."""
    # A poach approach without an agreed secret meeting never
    # happened as far as the driver is concerned (submit refuses
    # these; this also covers offers injected by old saves).
    approaches = [(tid, off) for tid, off in approaches
                  if not is_poach(career, tid, d)
                  or agreed_meeting(career, tid, d["id"],
                                    (off.get("target"),
                                     off.get("seat")))]
    scored = [(tid, off, wb_preference_score(career, d, tid, off))
              for tid, off in approaches]
    if not scored:
        return set()
    best = max(s for _tid, _off, s in scored)
    accepted = {tid for tid, _off, s in scored
                if s >= best - 8.0}
    # Contracted drivers compare against staying put.
    if d.get("status") in ("f1", "tr") and d.get("team_id"):
        current_team = get_team(career, d["team_id"])
        if current_team is not None:
            stay_off = {"target": "seat" if d["status"] == "f1" else "tr",
                        "years": d.get("contract_left") or 1, "bribe": 0.0}
            stay = wb_preference_score(career, d, current_team["id"], stay_off)
            accepted = {tid for tid in accepted
                        if next(s for t2, _o, s in scored if t2 == tid)
                        >= stay - 2.0}
    # Re-sign declines (v0.8.0): unhappy drivers turn down their old
    # team most of the time.
    for tid in list(accepted):
        if d.get("last_team_id") != tid:
            continue
        lvl = rules_mod.happiness_level(happiness_with(d, tid))
        if lvl >= 3:
            continue
        p = RESIGN_DECLINE_VERY_UNHAPPY if lvl == 1 \
            else RESIGN_DECLINE_UNHAPPY
        if rng.random() < p:
            accepted.discard(tid)
            team = get_team(career, tid)
            team_name = team["name"] if team else "their old team"
            log_transfer(career,
                         f"{d['name']} turned down {team_name}'s approach")
            add_media_entry(
                career,
                f"{d['name']} has rejected a new deal at {team_name} — "
                f"the driver is understood to be unhappy there.",
                "transfer")
    return accepted


def compute_wb_acceptances(career, rng=None):
    """v0.9.5 item 6: drivers respond to this round's approaches.
    Fills career["wb_acceptances"] ({team_id: [accepted approach
    entries]}) and pre-fills bot teams' picks (bots rank by
    reputation). Human teams pick for themselves."""
    rng = rng or random
    offers_by_team = career.get("wb_offers") or {}
    by_driver = {}
    for team_id, offers in offers_by_team.items():
        for off in offers:
            by_driver.setdefault(off["driver_id"], []).append((team_id, off))
    acceptances = {tid: [] for tid in offers_by_team}
    for did, approaches in by_driver.items():
        d = get_driver(career, did)
        if not d:
            continue
        accepted = _wb_driver_acceptances(career, d, approaches, rng)
        for team_id, off in approaches:
            if team_id in accepted:
                acceptances.setdefault(team_id, []).append(off)
    career["wb_acceptances"] = acceptances
    picks = {}
    for team in career["teams"]:
        if team.get("is_ai") or not team.get("owner_player_id"):
            picks[team["id"]] = default_wb_picks(career, team["id"], rng=rng)
    career["wb_picks"] = picks
    return acceptances


def default_wb_picks(career, team_id, rng=None):
    """A team's default ranking of its acceptances: main-seat
    acceptances ranked by driver reputation (best first); T&R
    acceptances likewise — bots take one T&R driver, humans
    default to all they approached (they can trim in the picking
    phase). Returns {seat1: [driver_ids], seat2: [...], tr: [...]}.
    v0.9.7 item 3a/3d: with an rng, bot rankings add a small
    anti-rust bonus (a long-sidelined elite edges ahead) and a
    touch of noise, so the best-regarded driver MOST LIKELY leads
    without the outcome being a foregone conclusion. A driver the
    team holds an agreed secret meeting with (its poach target —
    the team already paid to approach them) ranks with a +0.5
    bonus, so the investment is not wasted on a coin flip.
    Without an rng the ranking stays the plain deterministic rep
    order."""
    team = get_team(career, team_id)
    accepted = (career.get("wb_acceptances") or {}).get(team_id) or []

    def _ranked(entries):
        def key(off):
            d = get_driver(career, off["driver_id"])
            if not d:
                return (0.0, "")
            score = d.get("rep", 2.0)
            if rng is not None:
                score += 0.15 * min(int(d.get("seatless_seasons") or 0), 3)
                if agreed_meeting(career, team_id, d["id"],
                                  ("seat", off.get("seat"))) is not None:
                    score += 0.5
                score += rng.uniform(-0.25, 0.25)
            return (-score, d["name"])
        return [o["driver_id"] for o in sorted(entries, key=key)]

    seat1 = _ranked([o for o in accepted
                     if o.get("target") == "seat" and o.get("seat") == 1])
    seat2 = _ranked([o for o in accepted
                     if o.get("target") == "seat" and o.get("seat") == 2])
    tr = _ranked([o for o in accepted if o.get("target") == "tr"])
    if team is not None and (team.get("is_ai")
                             or not team.get("owner_player_id")):
        tr = tr[:1]
    return {"seat1": seat1, "seat2": seat2, "tr": tr}


def submit_wb_picks(career, team_id, picks):
    """v0.9.5 item 6: a human team ranks its acceptances for the
    picking phase. picks is {seat1: [driver_ids best-first],
    seat2: [...], tr: [...]} — every id must be one of the team's
    acceptances for that slot. Returns (ok, message)."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    if career.get("phase") != "winter_break" \
            or career.get("wb_phase") != "picking":
        return False, "Picking is not open right now."
    if not isinstance(picks, dict):
        return False, "Picks must be a ranking per slot."
    accepted = (career.get("wb_acceptances") or {}).get(team_id) or []
    allowed = {
        "seat1": {o["driver_id"] for o in accepted
                  if o.get("target") == "seat" and o.get("seat") == 1},
        "seat2": {o["driver_id"] for o in accepted
                  if o.get("target") == "seat" and o.get("seat") == 2},
        "tr": {o["driver_id"] for o in accepted if o.get("target") == "tr"},
    }
    cleaned = {}
    seen = set()
    for slot in ("seat1", "seat2", "tr"):
        ids = picks.get(slot) or []
        if not isinstance(ids, list):
            return False, "Picks must be a ranking per slot."
        row = []
        for did in ids:
            if did not in allowed[slot]:
                d = get_driver(career, did)
                name = d["name"] if d else "That driver"
                return False, f"{name} did not accept your approach for that slot."
            if did in seen:
                return False, "A driver can only be ranked once."
            seen.add(did)
            row.append(did)
        cleaned[slot] = row
    career.setdefault("wb_picks", {})[team_id] = cleaned
    return True, "Picks saved ✓"


def _wb_match_signings(career):
    """v0.9.5 item 6: match teams' picks to drivers. Each slot
    (seat 1, seat 2, each ranked T&R place) claims its top-ranked
    remaining driver; a driver claimed by several slots keeps the
    team they most prefer (wb_preference_score) and rejects the
    rest, whose slots claim their next choice — deferred
    acceptance, so a team whose first pick goes elsewhere falls
    back to its next acceptance instead of losing the seat.
    Returns [(team_id, approach)] — the signings to execute."""
    offers_by_team = career.get("wb_offers") or {}
    acceptances = career.get("wb_acceptances") or {}
    picks_by_team = career.get("wb_picks") or {}

    def approach_for(team_id, did):
        for off in acceptances.get(team_id) or []:
            if off["driver_id"] == did:
                return off
        return None

    # Build the slots: (team_id, slot_key, ranked driver ids).
    slots = []
    for team_id in wb_constructors_order(career):
        team = get_team(career, team_id)
        if not team:
            continue
        picks = picks_by_team.get(team_id)
        if picks is None:
            picks = default_wb_picks(career, team_id)
        for seat in (1, 2):
            slot = "driver1_id" if seat == 1 else "driver2_id"
            if team[slot]:
                continue  # occupied seats cannot be signed into
            ranked = [did for did in (picks.get(f"seat{seat}") or [])
                      if approach_for(team_id, did) is not None]
            if ranked:
                slots.append({"team_id": team_id, "kind": "seat",
                              "seat": seat, "ranked": ranked, "next": 0,
                              "claim": None})
        for i, did in enumerate(picks.get("tr") or []):
            if approach_for(team_id, did) is None:
                continue
            slots.append({"team_id": team_id, "kind": "tr", "seat": None,
                          "ranked": [d2 for d2 in (picks.get("tr") or [])
                                     if approach_for(team_id, d2) is not None],
                          "next": i, "claim": None})
    # Deferred acceptance.
    held = {}  # driver_id -> slot index holding the claim
    changed = True
    while changed:
        changed = False
        for idx, slot in enumerate(slots):
            if slot["claim"] is not None:
                continue
            while slot["next"] < len(slot["ranked"]):
                did = slot["ranked"][slot["next"]]
                slot["next"] += 1
                d = get_driver(career, did)
                if not d:
                    continue
                off = approach_for(slot["team_id"], did)
                score = wb_preference_score(career, d, slot["team_id"], off)
                holder = held.get(did)
                if holder is None:
                    held[did] = idx
                    slot["claim"] = did
                    slot["score"] = score
                    changed = True
                    break
                other = slots[holder]
                if score > other.get("score", -999.0):
                    other["claim"] = None
                    held[did] = idx
                    slot["claim"] = did
                    slot["score"] = score
                    changed = True
                    break
                # Rejected: try the next ranked driver.
    signings = []
    for slot in slots:
        if slot["claim"] is not None:
            off = approach_for(slot["team_id"], slot["claim"])
            if off is not None:
                signings.append((slot["team_id"], off))
    return signings


def _wb_execute_signing(career, team, off):
    """Execute one matched winter-break signing (seat or T&R),
    charging poach fees / meeting bribes / the approach bribe as
    applicable. Returns True when the driver signed."""
    d = get_driver(career, off["driver_id"])
    if not d or d["status"] not in ("free", "f2", "f1", "tr"):
        return False
    if d["status"] in ("f1", "tr") and d.get("team_id") == team["id"]:
        return False
    tgt = ("seat", off["seat"]) if off["target"] == "seat" else ("tr", None)
    # Poach economics (contracted driver or another team's academy
    # junior): the fee + meeting bribe are paid before signing; if
    # the team can no longer afford them the signing is skipped.
    meeting = None
    academy_team = None
    source_team = None
    if is_poach(career, team["id"], d):
        meeting = agreed_meeting(career, team["id"], d["id"], tgt)
        if meeting is None:
            return False
        q = sign_cost(career, team["id"], d["id"], tgt)
        poach_fee = (q or {}).get("poach_fee", 0.0)
        meeting_bribe = float(meeting.get("bribe") or 0.0)
        if team["money"] < poach_fee + meeting_bribe:
            return False
        team["money"] = round(team["money"] - poach_fee - meeting_bribe, 2)
        if d.get("academy_team_id") and d["academy_team_id"] != team["id"]:
            academy_team = get_team(career, d["academy_team_id"])
        if d["status"] in ("f1", "tr") and d.get("team_id"):
            source_team = get_team(career, d["team_id"])
    if off["target"] == "seat":
        slot = "driver1_id" if off["seat"] == 1 else "driver2_id"
        if team[slot]:
            return False  # seat filled by an earlier signing
        ok, _why = sign_driver_wb(career, team, d, off["seat"], off["years"])
    else:
        ok, _why = sign_tr_driver_wb(career, team, d, off["years"])
    if not ok:
        return False
    if meeting is not None:
        career["meetings"] = [m for m in career.get("meetings") or []
                              if m is not meeting]
    if academy_team is not None:
        log_transfer(career,
                     f"{d['name']} left {academy_team['name']}'s academy "
                     f"(poached by {team['name']})")
        add_media_entry(
            career,
            f"{d['name']} has left {academy_team['name']} for "
            f"{team['name']} — a secret meeting sealed the move.",
            "transfer")
        add_team_notice(career, academy_team["id"],
                        f"{d['name']} left your team for {team['name']}.")
    if source_team is not None:
        add_media_entry(
            career,
            f"{d['name']} has left {source_team['name']} for "
            f"{team['name']} — a secret meeting sealed the move.",
            "transfer")
        add_team_notice(career, source_team["id"],
                        f"{d['name']} left your team for {team['name']}.")
    # The approach bribe is paid on signing (the submit check
    # already capped the round's bribes at the team's money).
    bribe = float(off.get("bribe") or 0.0)
    if bribe > 0 and team["money"] >= bribe:
        team["money"] = round(team["money"] - bribe, 2)
    return True


def resolve_winter_break_round(career, rng=None):
    """Resolve one winter-break round (v0.9.5 item 6): drivers
    accept the approaches they are willing to sign for, teams pick
    from their acceptances (ranked), conflicts go to the driver's
    preference, and the matched signings execute in constructors'
    order. Called by winter_next after the picking phase; also
    safe to call directly (acceptances + default picks are
    computed on the spot)."""
    rng = rng or random
    if career.get("wb_phase") != "picking" \
            or not (career.get("wb_acceptances") or {}):
        compute_wb_acceptances(career, rng=rng)
    signings = _wb_match_signings(career)
    order = {tid: i for i, tid in enumerate(wb_constructors_order(career))}
    signings.sort(key=lambda s: (order.get(s[0], 99),
                                 0 if s[1].get("target") == "seat" else 1))
    results = []
    signed = set()
    for team_id, off in signings:
        if off["driver_id"] in signed:
            continue
        team = get_team(career, team_id)
        if not team:
            continue
        if _wb_execute_signing(career, team, off):
            signed.add(off["driver_id"])
            d = get_driver(career, off["driver_id"])
            results.append({
                "driver": d["name"] if d else off["driver_id"],
                "driver_id": off["driver_id"],
                "team": team["name"], "team_id": team_id,
                "target": off.get("target"), "seat": off.get("seat"),
            })
    career["wb_last_results"] = results
    career["wb_offers"] = {}
    career["wb_acceptances"] = {}
    career["wb_picks"] = {}
    career["wb_approach_paid"] = {}
    career["wb_meeting_paid"] = {}
    career["wb_phase"] = "approaches"
    # v0.9.7 item 3c: driver meeting requests left unanswered
    # through this round expire (the driver cools down).
    _expire_driver_meeting_requests(career, force=True)


def _wb_release_from_source(career, team, d):
    """v0.9.5 item 6: a poached driver leaves their current team
    first (their points scored FOR that team stay there, banked —
    real F1), mirroring sign_driver's poach handling."""
    if d.get("status") not in ("f1", "tr") or not d.get("team_id"):
        return
    source = get_team(career, d["team_id"])
    if source is None or source["id"] == team["id"]:
        return
    if source["driver1_id"] == d["id"]:
        source["driver1_id"] = None
    if source["driver2_id"] == d["id"]:
        source["driver2_id"] = None
    _release_driver(career, d, source)
    _recompute_team_points(career, source)
    log_transfer(career,
                 f"{d['name']} left {source['name']} (poached by {team['name']})")


def sign_driver_wb(career, team, d, seat, contract_years):
    """Sign a driver into a main seat during the winter break — the
    same charges as sign_driver(), but allowed in winter break (the
    direct sign_driver() is blocked then so signings go through
    approaches). The break fee for the seat's current occupant is
    charged from the winter-break formula (contract x rounds).
    v0.9.5 item 6: a poached driver is released from their source
    team first; the poach fee + meeting bribe are charged by
    _wb_execute_signing before this is called."""
    slot = "driver1_id" if seat == 1 else "driver2_id"
    current = get_driver(career, team[slot]) if team[slot] else None
    fee = 0.0
    if current:
        fee = break_fee_for_driver(career, current)
    if fee > team["money"]:
        return False, f"Need ${fee:.2f}M to break {current['name']}'s contract."
    team["money"] -= fee
    if current:
        _release_driver(career, current, team)
        current["status"] = "free"
        log_transfer(career,
            f"{current['name']} left {team['name']} (contract broken)")
    _wb_release_from_source(career, team, d)
    _sign_driver_common(career, team, d, contract_years)
    d["status"] = "f1"
    d["team_id"] = team["id"]
    team[slot] = d["id"]
    _recompute_team_points(career, team)
    log_transfer(career, f"{d['name']} signed for {team['name']}")
    # v0.6: a WANTED signing pays the parent's reward to the junior team.
    _pay_wanted_reward(career, team, d)
    return True, "ok"


def sign_tr_driver_wb(career, team, d, contract_years):
    """Sign a driver as a T&R driver during the winter break — the
    same as sign_tr_driver(), but allowed in winter break.
    v0.9.5 item 6: a poached driver is released from their source
    team first (fees charged by _wb_execute_signing)."""
    _wb_release_from_source(career, team, d)
    _sign_driver_common(career, team, d, contract_years, as_tr=True)
    d["status"] = "tr"
    d["team_id"] = team["id"]
    log_transfer(career, 
        f"{d['name']} signed for {team['name']} as Test & Reserve")
    # v0.6: a WANTED signing pays the parent's reward to the junior team.
    _pay_wanted_reward(career, team, d)
    return True, "ok"


def autofill_winter_break(career, rng=None):
    """After the 3 winter-break rounds, any team still with an empty
    main seat gets the bot manager temporarily kicking in:
      - if the team has a T&R driver, PROMOTE the highest-reputation
        one to the main seat;
      - otherwise sign one of the five worst-reputation free agents
        (picked at random among the five lowest-reputation free
        agents), on a 1-year contract.
    This is the user-approved fallback (2026-11-11) — no team starts
    a season with an empty seat."""
    rng = rng or random
    for team in career["teams"]:
        for seat in empty_seats(career, team):
            # v0.7.1: only FIT T&R drivers — an ill driver recovering
            # in T&R is never promoted (the guard in
            # promote_tr_to_main would refuse them anyway, but that
            # would leave the seat empty here).
            trs = active_tr_drivers(career, team)
            if trs:
                trs.sort(key=lambda x: (-x["rep"], x["name"]))
                promote_tr_to_main(career, team["id"], trs[0]["id"], seat)
                continue
            # v1.0.2: even the auto-fill avoids rehire-blocked
            # drivers while anyone else is available.
            free = _filter_rehire_blocked(career, team, [
                d for d in career["drivers"] if d["status"] == "free"])
            if not free:
                continue
            free.sort(key=lambda d: (d["rep"], d["salary"], d["name"]))
            worst_five = free[:5]
            pick = rng.choice(worst_five)
            _sign_driver_common(career, team, pick, 1)
            pick["status"] = "f1"
            pick["team_id"] = team["id"]
            slot = "driver1_id" if seat == 1 else "driver2_id"
            team[slot] = pick["id"]
            _recompute_team_points(career, team)
            log_transfer(career, 
                f"{pick['name']} signed for {team['name']} (winter-break auto-fill)")
            # v0.6: even an auto-fill signing of a WANTED driver pays
            # the parent's reward to the junior team.
            _pay_wanted_reward(career, team, pick)


def winter_break_ready(career):
    """Every team has both main seats filled (used by the UI to show
    whether the season can start)."""
    for team in career["teams"]:
        if empty_seats(career, team):
            return False
    return True


def start_next_season(career, rng=None):
    """Leave winter break once the 3 rounds are done and every team
    has both main seats filled. Applies the pending regulation change
    (v0.4: adapted perf + research gains, from the state built up
    since round 7 and during the winter break). A migrated v5 save
    has no pending reg change — its change was already applied under
    v0.3 — so nothing is applied for it."""
    rng = rng or random
    if career.get("phase") != "winter_break":
        return False, "Not in winter break."
    if not career.get("wb_done"):
        return False, "Finish the winter break first (3 rounds of offers)."
    if not winter_break_ready(career):
        return False, "Fill every empty seat on your team first."
    # v0.6: relations left at 0 years after the winter break lapse —
    # they were due for renewal and nobody renewed them. Pending
    # relation proposals expire with the break. v0.6.6: a relation
    # with a pending break notice does NOT lapse here — the notice
    # is already counting the break down, and it keeps ticking into
    # the new season (the break takes effect when the counter hits
    # 0, in complete_race_weekend). The research cap is gone (v0.6.6)
    # so there is no per-season research-spend reset any more; the
    # junior share's season totals reset below.
    # v0.6.6: pending donation requests expire with the break too.
    for team in career["teams"]:
        if (team.get("sup_stage", 0) > 0
                and (team.get("relation_years") or 0) <= 0
                and not team.get("break_notice")):
            supplier = supplier_of(career, team)
            _end_relation(career, team)
            log_transfer(career, 
                f"{team['name']}'s deal with "
                f"{supplier['name'] if supplier else 'its supplier'} "
                f"lapsed (contract expired, not renewed)")
        team["junior_share_season"] = 0.0
        team["junior_share_received_season"] = 0.0
        team["junior_share_last_race"] = 0.0
        team["junior_share_received_last_race"] = 0.0
        # v0.8.3: the once-per-season activity uses reset with the
        # new season — every activity is available again.
        team["activities_used"] = []
    career["relation_proposals"] = []
    # v0.9.5 item 9: the calendar vote's winner becomes this
    # season's length (fixed until next season's vote).
    if career.get("next_season_length"):
        career["season_length"] = max(
            12, min(24, int(career["next_season_length"])))
    career["next_season_length"] = None
    career["calendar_vote"] = None
    # v0.9.7 item 4: cheats bot-vote edits clear with the new
    # season (editing unlocks again).
    career["cheat_bot_votes"] = {}
    # v0.4: apply the pending reg change now — the winter break's
    # last-minute R&D is included because it ran before this point.
    pending = any(t.get("reg_pending") for t in career["teams"])
    if pending:
        kind = career.get("pending_reg_kind") or career.get("next_reg_kind") or "Minor"
        target = REG_MAJOR_TARGET if kind == "Major" else REG_MINOR_TARGET
        changes = []
        for team in career["teams"]:
            old = team["perf"]
            rel_loss_pct = 0.0
            adapted_pct = 100.0
            if team.get("reg_pending"):
                team["perf"] = reg_change_v2(
                    team.get("reg_adapted", 0.0),
                    team.get("reg_research", 0.0), target, rng=rng)
                # v0.9.5 Addition A: unadapted parts hurt reliability
                # — the loss scales with the share left unadapted
                # (8 points minor / 16 major at 100% unadapted),
                # floored at 0. Fully adapted loses nothing.
                share = reg_unadapted_share(team)
                loss = reg_reliability_loss(share, kind == "Major")
                if loss > 0:
                    team["rel"] = max(0.0, float(team.get("rel") or 0.0) - loss)
                rel_loss_pct = round(100.0 * loss, 1)
                total = float(team.get("reg_total") or 0.0)
                adapted_pct = (round(100.0 * float(team.get("reg_adapted") or 0.0)
                                     / total, 1) if total > 0 else 100.0)
            team["reg_research"] = 0.0
            team["reg_total"] = 0.0
            team["reg_adapted"] = 0.0
            team["reg_unadapted"] = 0.0
            team["reg_unadapted_initial"] = 0.0
            team["reg_pending"] = False
            changes.append({"team": team["name"], "old": round(old, 2),
                            "new": team["perf"],
                            "adapted_pct": adapted_pct,
                            "rel_loss_pct": rel_loss_pct})
        career["last_reg_change"] = {
            "year": career.get("pending_reg_year") or career["year"],
            "kind": kind, "changes": changes}
    career["pending_reg_year"] = None
    career["pending_reg_kind"] = None
    career["round"] = 1
    career["phase"] = "round"
    career["advanced"] = []
    career["results_vote"] = []
    career["results_stage"] = None
    career["transfers"] = []
    career["retired_this_season"] = []
    career["wb_round"] = 0
    career["wb_offers"] = {}
    career["wb_ready"] = []
    career["wb_done"] = False
    career["wb_phase"] = "approaches"
    career["wb_acceptances"] = {}
    career["wb_picks"] = {}
    career["wb_approach_paid"] = {}
    career["wb_meeting_paid"] = {}
    career["wb_last_results"] = []
    set_circuit_for_round(career)
    # v1.0.3: the winter break is done — the Standings tab (greyed
    # out during the break) now shows the official new-season
    # lineups: every main-seat driver takes their new team's
    # colours from the Round 1 dashboard, before anyone has raced.
    # This is the one exception to the frozen frame; from here,
    # mid-season moves recolour only once the driver races for the
    # new team (race end, above).
    for _team in career["teams"]:
        for _slot in ("driver1_id", "driver2_id"):
            _drv = get_driver(career, _team.get(_slot)) \
                if _team.get(_slot) else None
            if _drv is not None:
                _drv["standings_team_id"] = _team["id"]
    # v0.7.1: the new season's round 1 opens — roll illness for it
    # (no driver carries an illness across the rollover: end_of_season
    # restored every ill driver first).
    open_new_round(career, rng=rng)
    return True, "ok"


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def retirement_rumours(career):
    """isRetiring(isRumour=True) for every driver who could retire,
    as in Main.py's rumours. v0.7.2: the same reworked formula as
    the rollover — chance from 30, gentler, and lower when the
    driver is performing well, in a good car, highly reputed, or on
    a team going up. Trajectory is last season's final order
    (prev_team_order) vs the current standings; there is no maximum
    age. v0.7.3: the list covers main drivers, T&R drivers, academy
    juniors and F2 drivers — grouped by category — and a driver at
    0% chance is HIDDEN (with the v0.7.2 formula, drivers under 30
    are 0%, so the list stays short). Each row carries its category
    and the driver's gender, so the UI can group and render it."""
    prev_order = career.get("prev_team_order") or [
        t["id"] for t in (career.get("last_season") or {}).get("teams") or []]
    old_pos = {tid: i + 1 for i, tid in enumerate(prev_order)}
    top_perf = max((t.get("perf", 0.0) or 0.0 for t in career["teams"]),
                   default=0.0)
    n_teams = len(career["teams"])

    def chance_for(d, team, points, wins):
        pos = constructor_pos(career, team["id"]) if team else n_teams
        traj = (old_pos.get(team["id"], pos) - pos) if team else 0
        return retirement_chance(
            d["age"], d["cha"], pos, points,
            team["points"] if team else 0,
            rep=d.get("rep", 2.5), wins=wins or 0, trajectory=traj,
            perf_gap=(top_perf - team["perf"]) if team else 0.0)

    def row(d, team, category, points, wins):
        chance = chance_for(d, team, points, wins)
        if chance <= 0:
            return None
        return {"driver": d["name"],
                "team": team["name"] if team else "",
                "age": d["age"], "chance": round(chance, 1),
                "category": category,
                "gender": d.get("gender", "M")}

    out = []
    # Main drivers — the full F1 standings, main seats only (as
    # before). A replaced driver who scored stays in the standings
    # but is not a main driver any more, so they are not rumoured
    # here — the free-agent roll at the rollover still covers them.
    for d in [x for x in race_mod.driver_standings(career)
              if x["status"] == "f1"]:
        team = get_team(career, d["team_id"]) if d.get("team_id") else None
        r = row(d, team, "Main", d["points"], d.get("season_wins", 0))
        if r:
            out.append(r)
    # Test & Reserve drivers — their F1 team's context; an f2_tr
    # driver reads their F1 tally, never their F2 points.
    for team in career["teams"]:
        for d in team_tr_drivers(career, team):
            tally = race_mod.f1_tally(d)
            r = row(d, team, "Test & Reserve", tally["points"], tally["wins"])
            if r:
                out.append(r)
    # Academy juniors — their academy team's context; they have no
    # F1 points unless they raced in F1 (f1_races > 0).
    for team in career["teams"]:
        for d in team_academy_drivers(career, team):
            tally = race_mod.f1_tally(d) if d.get("f1_races", 0) > 0 else None
            r = row(d, team, "Academy",
                    tally["points"] if tally else 0,
                    tally["wins"] if tally else 0)
            if r:
                out.append(r)
    # F2 drivers — no F1 team (their academy team, if any, is shown
    # for context); they have no F1 points unless they raced in F1.
    # A driver already listed above is skipped: an f2_tr driver is
    # under Test & Reserve, and an academy junior is under Academy.
    for d in f2_drivers(career):
        if d.get("f2_tr") or d.get("academy_team_id"):
            continue
        team = None
        tally = race_mod.f1_tally(d) if d.get("f1_races", 0) > 0 else None
        r = row(d, team, "F2",
                tally["points"] if tally else 0,
                tally["wins"] if tally else 0)
        if r:
            out.append(r)
    # Grouped by category (Main, Test & Reserve, Academy, F2), then
    # highest chance first within each group.
    order = {"Main": 0, "Test & Reserve": 1, "Academy": 2, "F2": 3}
    return sorted(out, key=lambda r: (order.get(r["category"], 9),
                                      -r["chance"]))


def finances_view(career, team):
    pos = constructor_pos(career, team["id"])
    est = finance_estimates(pos)
    drivers = team_drivers(career, team)
    # v0.4: T&R drivers are paid their full salary too — list them
    # separately so the manager can see the cost of the affiliation.
    tr = team_tr_drivers(career, team)
    # v0.4.2: the academy (1/3 salary each) and the exponential
    # fines, all per race — so the manager sees them before signing.
    academy = team_academy_drivers(career, team)
    charges = extra_charges_per_race(career, team)
    # v0.6.4: the per-race NET — what the team actually gains or
    # loses each race, as one signed number: the per-race gains
    # (EPRG, paid after each race) minus the per-race salary cost
    # minus the per-race extra charges (T&R fine, academy stipends,
    # academy fine). Positive = profit, negative = loss. This is the
    # figure Matthew asked for ("am I in the positives or negatives")
    # after signing too many T&R drivers and watching the fines eat
    # the prize money. It uses only figures this tab already
    # computes — no new accounting. It is computed from the same
    # values the tab displays (the rounded per-race salary and the
    # extra charges as shown), so the numbers the manager sees
    # always add up — a net computed from the unrounded salary
    # could differ by a cent from the displayed components. The
    # extra charges themselves stay unrounded in the payload, so
    # they still equal the sum of their components.
    # v0.9.0 (1/18): the net ALSO subtracts the manager assistant
    # cost ($0.2M/race while the toggle is on) and the debt interest
    # (5% of a negative balance per race) — both are per-race
    # charges, so they belong in the net, and the Finances tab shows
    # them as contributors in the gains/losses table below.
    salary = round(salary_per_round(career, team), 2)
    assistant = assistant_cost_per_race(career, team)
    interest = debt_interest_per_race(career, team)
    net_per_race = round(
        est["eprg"] - salary - charges["total"] - assistant - interest, 2)
    # v0.9.0 (3): the per-race gains / losses table — the components
    # of the net, so the numbers add up. Losses list only the charges
    # that actually apply this race (a $0 row is noise); the net is
    # built from the same values, so a missing row is always $0.
    losses = [{"label": "Salaries", "amount": salary}]
    if charges["tr_fine"]:
        losses.append({"label": "T&R fine", "amount": charges["tr_fine"]})
    if charges["academy_cost"]:
        losses.append({"label": "Academy stipends",
                       "amount": charges["academy_cost"]})
    if charges["academy_fine"]:
        losses.append({"label": "Academy fine",
                       "amount": charges["academy_fine"]})
    if assistant:
        losses.append({"label": "Manager assistant", "amount": assistant})
    if interest:
        losses.append({"label": "Debt interest", "amount": interest})
    # v0.6.6: the junior income share — a junior team pays 15% of
    # its race prize to its parent after each race; a parent receives
    # it from its junior. The last-race and season figures are the
    # share's record (the Finances tab shows them as their own
    # lines). The share is NOT part of net_per_race: the net is an
    # EPRG-based estimate and the race prize it is a share of is not
    # in the net either.
    junior = junior_team_of(career, team)
    return {
        "money": round(team["money"], 2),
        "constructor_pos": pos,
        # v1.0.2: projected end-of-season prize money at the
        # current position (the only post-season injection).
        "prize_projected": round(rules_mod.prize_money_for_pos(pos), 2),
        "eprg": est["eprg"],
        "net_per_race": net_per_race,
        # v0.9.0 (1/3/18): the per-race charges, itemised for the
        # Finances table — the assistant cost and the debt interest
        # are per-race charges alongside the T&R fine and the academy
        # costs (see losses, above). gains is the per-race income
        # (EPRG); the yearly prize money is its own line above the
        # table (prize_projected), not a per-race gain.
        "gains": [{"label": "Per-race gains (EPRG)", "amount": est["eprg"]}],
        "losses": losses,
        "assistant_cost_per_race": assistant,
        "debt_interest_per_race": interest,
        "debt_interest_last_race": round(
            float(team.get("debt_interest_last_race") or 0.0), 2),
        "junior_share_last_race": round(
            float(team.get("junior_share_last_race") or 0.0), 2),
        "junior_share_season": round(
            float(team.get("junior_share_season") or 0.0), 2),
        "junior_share_received_last_race": round(
            float(team.get("junior_share_received_last_race") or 0.0), 2),
        "junior_share_received_season": round(
            float(team.get("junior_share_received_season") or 0.0), 2),
        "junior_team_name": junior["name"] if junior else None,
        "salary_per_race": salary,
        "driver_costs": [{"driver": d["name"],
                          "per_race": round(d["salary"] / rounds_per_season(career), 2)}
                         for d in drivers],
        "tr_costs": [{"driver": d["name"],
                      "per_race": round(d["salary"] / rounds_per_season(career), 2)}
                     for d in tr],
        "tr_fine_per_race": charges["tr_fine"],
        "academy_costs": [{"driver": d["name"],
                           "per_race": round(d["salary"] / 3.0 / rounds_per_season(career), 2)}
                          for d in academy],
        "academy_cost_per_race": charges["academy_cost"],
        "academy_fine_per_race": charges["academy_fine"],
        "extra_charges_per_race": charges["total"],
    }


# ---------------------------------------------------------------------------
# v0.7.4: Notes — per-team post-it notes on the dashboard — and the
# cheats menu (car perf / money / driver rating), server-authoritative.
# ---------------------------------------------------------------------------

NOTE_MAX_COUNT = 15   # notes per team
NOTE_MAX_CHARS = 200  # characters per note (Matthew: "character limit
                      # per note", no number — 200 is Max's call)


def save_note(career, team_id, text, note_id=None):
    """Add a note (note_id None) or edit one (note_id set). Notes are
    per-team and private — the server only ever sends a team's notes
    to that team (public_state strips them; my_team_public carries
    them). Limits are enforced here as well as in the client."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    text = (text or "").strip()
    if not text:
        return False, "Write something first."
    if len(text) > NOTE_MAX_CHARS:
        return False, (f"Notes are at most {NOTE_MAX_CHARS} characters "
                       f"({len(text)} typed).")
    notes = team.setdefault("notes", [])
    if note_id is None:
        if len(notes) >= NOTE_MAX_COUNT:
            return False, (f"Only {NOTE_MAX_COUNT} notes per team — "
                           "delete one first.")
        nid = max((n.get("id", 0) for n in notes), default=0) + 1
        notes.append({"id": nid, "text": text})
        return True, "Note added ✓"
    for n in notes:
        if n.get("id") == note_id:
            n["text"] = text
            return True, "Note saved ✓"
    return False, "No such note."


def delete_note(career, team_id, note_id):
    """Delete one of the team's notes (immediately, no confirm)."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    notes = team.setdefault("notes", [])
    before = len(notes)
    notes[:] = [n for n in notes if n.get("id") != note_id]
    if len(notes) == before:
        return False, "No such note."
    return True, "Note deleted ✓"


def cheat_state(career):
    """The authoritative data for the cheats menu: every team's real
    perf and money, plus the mini drivers' and constructors'
    standings. Perf is NEVER in the broadcast state when the chart
    is off, so the menu reads it here instead of from the client.
    Driver rows also carry the rating (d["perf"]) and the min/max
    for the driver's current age, for the driver pop-up."""
    teams = sorted(career["teams"], key=lambda t: -t["perf"])
    drivers = race_mod.driver_standings(career)
    constructors = race_mod.constructor_standings(career)
    drv_rows = []
    for d in drivers:
        tm = get_team(career, d.get("team_id")) \
            or get_team(career, d.get("last_team_id"))
        lo, hi = rules_mod.rating_bounds(d.get("age") or 25)
        drv_rows.append({
            "id": d["id"], "name": d["name"],
            "team": tm["name"] if tm else "",
            "team_id": tm["id"] if tm else None,
            "colour": tm["colour"] if tm else None,
            "gender": d.get("gender", "M"),
            "points": race_mod.f1_tally(d)["points"],
            "age": d.get("age"),
            "rating": d.get("perf"),
            "rep": d.get("rep"),
            "min_rating": lo, "max_rating": hi,
            # v0.7.5: the retirement toggle for the driver pop-up.
            "retire_at_season_end": bool(d.get("retire_at_season_end", False)),
        })
    return {
        "custom_retirements": bool(career.get("custom_retirements", False)),
        # v0.9.1 (4): the NEW "Custom Team Retirements" toggle.
        "custom_team_retirements": bool(career.get("custom_team_retirements", False)),
        # v0.9.5 item 3: the "Team Traits" toggle (OFF = the game
        # auto-changes traits each rollover; traits stay editable).
        "team_traits_custom": bool(career.get("team_traits_custom", False)),
        # v1.0.0 item 4: voting off hides the bot-vote editors.
        "voting_on": career.get("voting_on", True) is not False,
        "teams": [{"id": t["id"], "name": t["name"], "colour": t["colour"],
                   "perf": t["perf"], "money": t["money"],
                   # v0.9.5 Addition B: reliability for the pop-up.
                   "rel": t.get("rel", 1.0),
                   # v0.9.5 item 3: traits + aggression, shown next
                   # to each team and editable in the team pop-up.
                   "bot_traits": valid_bot_traits(t.get("bot_traits")),
                   "is_ai": bool(t.get("is_ai"))} for t in teams],
        "drivers": drv_rows,
        "constructors": [{"id": t["id"], "name": t["name"],
                          "colour": t["colour"], "points": t["points"]}
                         for t in constructors],
        # v0.8.0: the extra driver classes — T&R, free agents,
        # academy juniors and F2 drivers — each tappable to open the
        # same driver pop-up (rating editing + retirement toggle).
        # Rows share the mini-standings shape. Drivers already in
        # the mini standings are not repeated here.
        "extra": _cheat_extra_rows(career, {d["id"] for d in drivers}),
        # v0.9.0 (14): the grid — the stored teams available to
        # force-join (as a bot team) and the grid teams available to
        # force-leave, plus the bounds (at least 8, at most 12).
        # A forced change applies at the earliest winter break (the
        # current one, or the next).
        "grid": {
            "min_teams": GRID_MIN_TEAMS,
            "max_teams": GRID_MAX_TEAMS,
            "team_count": len(career["teams"]),
            "stored": [{"id": t["id"], "name": t["name"],
                        "colour": t["colour"],
                        "c_wins": t.get("c_wins", 0)}
                       for t in (career.get("stored_teams") or [])],
            "queued": list(career.get("cheat_grid_queue") or []),
        },
        # v0.9.7 item 4: the calendar-vote bot-vote editors — the
        # five options for this season's length, each bot team's
        # current edit (None = votes by formula), and whether
        # editing is locked (this season's vote has resolved).
        "bot_votes": {
            "season_length": season_length(career),
            "options": [{"delta": d, "length": season_length(career) + d}
                        for d in calendar_vote_options(
                            season_length(career))],
            "locked": bot_vote_editing_locked(career),
            "teams": [{"id": t["id"], "name": t["name"],
                       "colour": t["colour"],
                       "delta": (career.get("cheat_bot_votes")
                                 or {}).get(t["id"])}
                      for t in career["teams"]
                      if t.get("is_ai") or not t.get("owner_player_id")],
        },
    }


def _cheat_extra_rows(career, standing_ids):
    """v0.8.0: the cheats-menu extra sections — T&R, free agents,
    academy juniors and F2 drivers, each as mini-standings-shaped
    rows (name, team/affiliation, age, rating, rating bounds,
    retirement toggle). Sorted by name within each section."""
    def _row(d, kind):
        tm = get_team(career, d.get("team_id")) \
            or get_team(career, d.get("academy_team_id")) \
            or get_team(career, d.get("last_team_id"))
        lo, hi = rules_mod.rating_bounds(d.get("age") or 25)
        return {
            "id": d["id"], "name": d["name"], "kind": kind,
            "team": tm["name"] if tm else "",
            "team_id": tm["id"] if tm else None,
            "colour": tm["colour"] if tm else None,
            "gender": d.get("gender", "M"),
            "points": race_mod.f1_tally(d)["points"],
            "age": d.get("age"),
            "rating": d.get("perf"),
            "rep": d.get("rep"),
            "min_rating": lo, "max_rating": hi,
            "retire_at_season_end": bool(d.get("retire_at_season_end", False)),
        }

    extra = {"tr": [], "free": [], "academy": [], "f2": []}
    for d in career["drivers"]:
        if d["id"] in standing_ids:
            continue
        if d.get("status") == "tr":
            extra["tr"].append(_row(d, "tr"))
        elif d.get("academy_team_id"):
            extra["academy"].append(_row(d, "academy"))
        elif d.get("status") == "free":
            extra["free"].append(_row(d, "free"))
        elif d.get("status") == "f2":
            extra["f2"].append(_row(d, "f2"))
        # Queued / pool / retired drivers are not in the game and
        # cannot be edited.
    for rows in extra.values():
        rows.sort(key=lambda r: r["name"])
    return extra


def _cheat_editable(career, driver_id):
    """v0.8.0: a driver is editable from the cheats menu when they
    are in the mini drivers' standings (the registered F1 drivers)
    OR in one of the extra classes — T&R, free agent, academy
    junior or F2 driver. Queued / pool / retired drivers are not in
    the game and cannot be edited."""
    d = get_driver(career, driver_id)
    if not d:
        return False
    if any(x["id"] == driver_id
           for x in race_mod.driver_standings(career)):
        return True
    return d.get("status") in ("tr", "free", "f2")


def cheat_adjust(career, team_id, perf_delta=None, money_delta=None,
                 reliability_delta=None):
    """Change one team's car perf, money and reliability. Perf is
    clamped to [0, PERF_MAX]; money is floored at $0 — if the team is
    already negative, a negative money change is refused outright
    (no change at all), a positive one is allowed (the result may
    still be negative). v0.9.5 Addition B: reliability_delta is in
    percentage points, clamped to [0%, 100%]. No log entry: the
    Transfers and History tabs stay clean."""
    import math
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    try:
        pd = float(perf_delta if perf_delta is not None else 0)
        md = float(money_delta if money_delta is not None else 0)
        rd = float(reliability_delta if reliability_delta is not None else 0)
    except (TypeError, ValueError):
        return False, "Perf, money and reliability changes must be numbers."
    if not (math.isfinite(pd) and math.isfinite(md) and math.isfinite(rd)):
        return False, "Perf, money and reliability changes must be numbers."
    if pd == 0 and md == 0 and rd == 0:
        return False, "Nothing to change."
    if md < 0 and team["money"] < 0:
        return False, (f"{team['name']} is already ${team['money']:.2f}M — "
                       "money cannot go further down, only up.")
    new_perf = min(PERF_MAX, max(0.0, team["perf"] + pd))
    new_money = team["money"] + md
    if team["money"] >= 0 and new_money < 0:
        new_money = 0.0
    new_rel = min(1.0, max(0.0, float(team.get("rel") or 0.0) + rd / 100.0))
    team["perf"] = new_perf
    team["money"] = new_money
    team["rel"] = new_rel
    return True, (f"{team['name']}: perf {new_perf:.1f}, "
                  f"money ${new_money:.2f}M, "
                  f"reliability {new_rel * 100:.1f}% ✓")


def cheat_set_rating(career, driver_id, rating):
    """Set a driver's skill rating (d["perf"]) — the cheats-menu
    driver pop-up. v0.8.0: drivers in the mini drivers' standings
    (the registered F1 drivers) AND the extra classes (T&R, free
    agents, academy juniors, F2 drivers) are editable. The new
    rating is clamped to [min(age), max(age)] for the driver's
    current age (rules.rating_bounds); no log entry."""
    d = get_driver(career, driver_id)
    if not d:
        return False, "No such driver."
    if not _cheat_editable(career, driver_id):
        return False, (f"{d['name']} cannot be edited from the cheats "
                       f"menu — only listed drivers can be edited.")
    try:
        val = int(float(rating))
    except (TypeError, ValueError):
        return False, "Rating must be a whole number."
    lo, hi = rules_mod.rating_bounds(d.get("age") or 25)
    new = max(lo, min(hi, val))
    d["perf"] = new
    note = ("" if new == val else
            f" (clamped to the age-{d.get('age')} range {lo}–{hi})")
    return True, f"{d['name']}'s rating is now {new}{note} ✓"


def cheat_set_rep(career, driver_id, rep):
    """v1.0.2: set a driver's reputation (d["rep"]) from the
    cheats-menu driver pop-up, clamped to [1.0, 5.0]. Same
    editable classes as cheat_set_rating; no log entry. Rep stays
    hidden from all normal UI — only the cheats menu sees it."""
    d = get_driver(career, driver_id)
    if not d:
        return False, "No such driver."
    if not _cheat_editable(career, driver_id):
        return False, (f"{d['name']} cannot be edited from the cheats "
                       f"menu — only listed drivers can be edited.")
    try:
        val = float(rep)
    except (TypeError, ValueError):
        return False, "Reputation must be a number."
    new = max(1.0, min(5.0, val))
    d["rep"] = round(new, 2)
    note = "" if new == val else " (clamped to 1.0–5.0)"
    return True, f"{d['name']}'s reputation is now {new:.2f}{note} ✓"


def _coerce_bool(value):
    """A checkbox value from the client: a real JSON bool, or a
    "true"/"false" string (defensive — bool("false") is True)."""
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes", "on")
    return bool(value)


def set_custom_retirements(career, on):
    """v0.7.5: the cheats-menu master toggle 'Custom Driver
    Retirements' (renamed v0.9.1 — the field is still
    custom_retirements). Turning it OFF clears every per-driver
    retirement toggle immediately. No log entry."""
    on = _coerce_bool(on)
    career["custom_retirements"] = on
    if not on:
        for d in career["drivers"]:
            d["retire_at_season_end"] = False
    return True, ("Custom Driver Retirements ON — only toggled drivers "
                  "will retire at season end ✓" if on else
                  "Custom Driver Retirements OFF — normal retirements "
                  "resume, all driver toggles cleared ✓")


def set_custom_team_retirements(career, on):
    """v0.9.1 (4): the cheats-menu "Custom Team Retirements" toggle.
    ON disables the automatic bot team-leaving roll entirely — only
    cheats force-leave can take a bot team off the grid. OFF resumes
    the automatic probability. Player-initiated leaving is NOT gated
    by this toggle: a player can always choose to leave in the winter
    break. No log entry."""
    on = _coerce_bool(on)
    career["custom_team_retirements"] = on
    return True, ("Custom team retirements ON — automatic team leaving "
                  "is off, only cheats force-leave applies ✓" if on else
                  "Custom team retirements OFF — automatic team leaving "
                  "resumes ✓")


def set_team_traits_custom(career, on):
    """v0.9.5 item 3: the cheats-menu "Team Traits" toggle. OFF
    (default): the game manages bot traits — 1-3 trait/aggression
    changes across the grid at each season rollover — and traits
    stay editable in cheats. ON: only the player changes traits
    (no auto-changes). No log entry."""
    on = _coerce_bool(on)
    career["team_traits_custom"] = on
    return True, ("Team Traits ON — only you change bot traits now ✓"
                  if on else
                  "Team Traits OFF — the game will reshuffle 1-3 bot "
                  "traits each season (still editable here) ✓")


def cheat_set_traits(career, team_id, bot_traits):
    """v1.0.0 item 12: set a team's bot traits from the cheats
    menu — exactly one Primary trait (invest / save / balanced)
    with its own level 1-5, plus Auxiliary traits (supply /
    full_house) each level 0-5 (0 = off). Server-authoritative;
    no log entry."""
    team = get_team(career, team_id)
    if not team:
        return False, "No such team."
    clean = valid_bot_traits(bot_traits)
    if clean is None:
        return False, ("Traits need exactly one primary trait "
                       "(invest, save or balanced).")
    team["bot_traits"] = clean
    labels = {"invest": "Aggressive investments",
              "save": "Saves for the future",
              "balanced": "Balanced",
              "supply": "Loves supplying",
              "full_house": "Full house"}
    parts = [f"{labels[clean['primary']]} "
             f"(level {clean['primary_level']})"]
    for name in AUX_TRAITS:
        if clean["aux"][name]:
            parts.append(f"{labels[name]} (level {clean['aux'][name]})")
    return True, f"{team['name']}: " + ", ".join(parts) + " ✓"


def auto_change_traits(career, rng=None):
    """v1.0.0 item 12: the game's seasonal trait drift (Team
    Traits toggle OFF) — 1-3 changes in total across the grid's
    bot teams. Each change is one of: a trait level step (primary
    or an active auxiliary, bouncing off the bounds), a primary
    trait switch, or an auxiliary trait toggling on/off. Returns
    the list of (team_id, what) changes (for tests; nothing is
    logged to Media — traits are cheats-menu information)."""
    rng = rng or random
    bots = [t for t in career["teams"]
            if t.get("is_ai") or not t.get("owner_player_id")]
    if not bots:
        return []
    changes = []
    for _ in range(rng.randint(1, 3)):
        team = rng.choice(bots)
        traits = valid_bot_traits(team.get("bot_traits"))
        if traits is None:
            team["bot_traits"] = random_bot_traits(rng)
            changes.append((team["id"], "assigned"))
            continue
        roll = rng.random()
        if roll < 0.45:
            # Level step on the primary or an active auxiliary.
            slots = ["primary"] + [n for n in AUX_TRAITS
                                   if traits["aux"][n] > 0]
            slot = rng.choice(slots)
            if slot == "primary":
                old = traits["primary_level"]
                step = rng.choice([-1, 1])
                new = old + step
                if new < 1 or new > 5:
                    new = old - step
                traits["primary_level"] = new
                what = f"primary level {old}->{new}"
            else:
                old = traits["aux"][slot]
                step = rng.choice([-1, 1])
                new = old + step
                if new < 1 or new > 5:
                    new = old - step
                traits["aux"][slot] = new
                what = f"{slot} level {old}->{new}"
        elif roll < 0.75:
            old = traits["primary"]
            traits["primary"] = rng.choice(
                [t for t in PRIMARY_TRAITS if t != old])
            what = f"primary {old}->{traits['primary']}"
        else:
            name = rng.choice(AUX_TRAITS)
            if traits["aux"][name]:
                traits["aux"][name] = 0
                what = f"{name} off"
            else:
                traits["aux"][name] = _random_trait_level(rng)
                what = f"{name} on"
        team["bot_traits"] = traits
        changes.append((team["id"], what))
    return changes


def set_retire_toggle(career, driver_id, on):
    """v0.7.5: the per-driver 'Retire at season end' toggle in the
    driver pop-up. Only settable while the master is ON, and v0.8.0:
    drivers in the mini drivers' standings AND the extra classes
    (T&R, free agents, academy juniors, F2 drivers) have the toggle.
    No log entry."""
    d = get_driver(career, driver_id)
    if not d:
        return False, "No such driver."
    if not career.get("custom_retirements"):
        return False, ("Custom Driver Retirements are OFF — turn the "
                       "master toggle on at the top of the cheats menu first.")
    if not _cheat_editable(career, driver_id):
        return False, (f"{d['name']} cannot be toggled from the cheats "
                       f"menu — only listed drivers can be toggled.")
    on = _coerce_bool(on)
    d["retire_at_season_end"] = on
    return True, (f"{d['name']} will retire at season end ✓" if on else
                  f"{d['name']} will not retire at season end ✓")


def _calendar_vote_view(career, viewer_team_id=None):
    """v0.9.5 item 9: the calendar vote as clients may see it — the
    options (as resulting season lengths), whether the poll is
    open, the viewer's own vote, and (once resolved) the result +
    counts. Individual ballots never leave the server."""
    vote = career.get("calendar_vote")
    n = season_length(career)
    if not vote or vote.get("year") != career.get("year"):
        return None
    view = {
        "open": not vote.get("resolved"),
        "options": [{"delta": d, "length": n + d}
                    for d in vote.get("options", [])],
        "my_vote": (vote.get("votes") or {}).get(viewer_team_id),
        "resolve_round": reg_open_round(career),
        "result": None,
    }
    if vote.get("resolved"):
        view["result"] = {
            "delta": vote.get("result_delta"),
            "length": n + int(vote.get("result_delta") or 0),
            "counts": {str(n + int(d)): c
                       for d, c in (vote.get("counts") or {}).items()},
        }
    return view


def public_state(career, chart_on, viewer_team_id=None):
    """The state sent to a client. When the perf chart is OFF, perf
    numbers are hidden from humans — team perf and driver perf — and
    other teams' reliability and research pools are hidden too. Your
    own team's reliability STAYS visible (v0.6.3: it drives your DNF
    chance, and the dashboard shows it), and your own research pools
    stay visible (you need them to play), but never your perf.
    When the chart is ON, everything is shown."""
    state = copy.deepcopy(career)
    # v0.1: absolute lap/race times NEVER leave the server — results carry
    # gaps only, even when the chart is on. Strip them from every driver.
    for d in state["drivers"]:
        d.pop("qual_time", None)
        d.pop("race_time", None)
    # v0.3: reputation NEVER leaves the server either. Rep is only for
    # the bot teams to judge who's good — players must not see it, in
    # any payload, chart on or off. The live career keeps it (the AI
    # reads it from there); only this broadcast copy is stripped.
    for d in state["drivers"]:
        d.pop("rep", None)
        # v0.8.0: happiness and loyalty NEVER leave the server in the
        # broadcast either — a driver's own team sees their current
        # values in the private my_team message only (server.py);
        # other teams see nothing, and the Driver Market never shows
        # them (the bribe want below is computed server-side).
        d.pop("happiness", None)
        d.pop("loyalty", None)
        d.pop("happiness_by_team", None)
        d.pop("loyalty_by_team", None)
        d.pop("tuning_against_streak", None)
        d.pop("tr_bench_races", None)
        d.pop("activity_round", None)
        # v0.9.7 item 3d: the anti-rust counter is a bot market
        # signal — server-only like rep.
        d.pop("seatless_seasons", None)
    # v0.4: winter-break offers NEVER leave the server in full — they
    # would reveal what the bot teams (and other humans) are bidding
    # on. Each client only gets its own team's offers, attached as
    # wb_my_offers below. The wb_offers map is stripped here.
    state.pop("wb_offers", None)
    # v0.9.5: the raw WB approach state (acceptances, picks, costs
    # paid), the calendar vote's ballots, the relation cooldowns and
    # the Team Traits toggle are server-only; each client gets its
    # own scoped views below.
    state.pop("wb_acceptances", None)
    state.pop("wb_picks", None)
    state.pop("wb_approach_paid", None)
    state.pop("wb_meeting_paid", None)
    state.pop("relation_cooldowns", None)
    state.pop("team_traits_custom", None)
    # v0.9.7: driver meeting requests/cooldowns and the cheats
    # bot-vote edits are server-only (a request addressed to one
    # team is that team's secret; each client gets its own
    # my_meeting_requests view below).
    state.pop("driver_meeting_requests", None)
    state.pop("driver_meeting_cooldowns", None)
    state.pop("cheat_bot_votes", None)
    state["calendar_vote"] = _calendar_vote_view(career, viewer_team_id)
    # v0.9.5 item 8: the real 2000-2025 race podiums for Race
    # History (static baked data, same for every viewer).
    state["real_race_history"] = {
        str(year): rounds for year, rounds in REAL_RACE_PODIUMS.items()}
    # v0.9.6 item 3: each real season's final constructors' gap, so
    # real-season Race History rows get the constructors'-gap row
    # gradient game years already have (static baked data).
    state["real_con_gaps"] = REAL_CON_GAPS
    # v0.9.0: queued pop-ups and the cheats grid queue are server-only
    # (the pop-ups are delivered to the owning player directly; the
    # queue is the cheats menu's business). The stored teams reach
    # clients only as a PUBLIC view — name, colour, titles and
    # whether the team is custom — never perf, money or team_rep.
    state.pop("pending_popups", None)
    state.pop("cheat_grid_queue", None)
    state.pop("leave_roll_done", None)
    state["stored_teams"] = [{
        "id": t["id"], "name": t["name"], "colour": t["colour"],
        "c_wins": t.get("c_wins", 0), "is_custom": bool(t.get("is_custom")),
    } for t in (career.get("stored_teams") or [])]
    # v1.0.1: the Custom builder's real-team presets (colour +
    # current-year stats) — only while a Custom grid is being built
    # pre-career, so preset perf never leaks into a running career.
    if (career.get("career_type") == "custom"
            and not career.get("season_index")
            and not career.get("race_history")):
        state["custom_presets"] = custom_team_presets()
    # v0.9.3 (2): the end-of-season prize money by constructors'
    # position (index 0 = P1), computed server-side from the same
    # formula end_of_season pays — the Standings tab's Projected
    # Prize column renders the row's position against this table,
    # so the projection can never drift from the payout. Public
    # standings information (position -> prize), no hidden data.
    state["prize_by_pos"] = [
        round(rules_mod.prize_money_for_pos(pos), 2)
        for pos in range(1, GRID_MAX_TEAMS + 1)]
    # v0.4: regulation raw numbers NEVER leave the server — a player
    # sees only the percentages and the money cost (reg_view), never
    # the true car performance value. Strip the raw fields from every
    # team; the client rebuilds the progress bar from reg_view.
    for team in state["teams"]:
        team.pop("reg_total", None)
        team.pop("reg_adapted", None)
        team.pop("reg_unadapted", None)
        team.pop("reg_unadapted_initial", None)
        # v0.9.5 item 3: traits + aggression are cheats-menu
        # information — never in the broadcast. Item 4: relation
        # quality tracking is internal too.
        team.pop("bot_traits", None)
        team.pop("traits", None)
        team.pop("aggression", None)
        team.pop("relation_donations_count", None)
        team.pop("relation_donations_total", None)
        team.pop("relation_since_year", None)
        # v0.7.0: hidden team reputation NEVER leaves the server —
        # no number, no hint. Players only ever see the outcomes
        # (donations, offers, proposals), never the value.
        team.pop("team_rep", None)
        # v0.7.4: per-team Notes are private — they never leave the
        # server in the broadcast. Each client only gets its OWN
        # team's notes, attached in my_team_public (server.py).
        team.pop("notes", None)
        # v0.8.3: the once-per-season activity uses are private to
        # the team too (each client gets its own in my_team_public).
        team.pop("activities_used", None)
        # v0.9.0: the assistant's paid-round key and the last-race
        # debt interest are private bookkeeping (the Finances tab
        # shows the interest via finances_view, in my_team_public).
        # v1.0.2: bot drop memory is bot bookkeeping — never shown.
        team.pop("bot_dropped", None)
        team.pop("assistant_paid_key", None)
        team.pop("debt_interest_last_race", None)
    # v0.4: replacement / signing costs for the viewer's team,
    # computed server-side from the exact formula the signing
    # functions charge, so the Driver Market always shows the number
    # that will be charged. {driver_id: {"1": {...}, "2": {...},
    # "tr": {...}}} — attached to the broadcast copy only, never
    # saved. The cost is the contract-break fee for the driver in the
    # seat (0 / Free for an empty seat, and for a T&R slot) PLUS the
    # poaching break fee when the driver is under contract with
    # another team (main driver or T&R driver). Signing itself is free.
    if viewer_team_id:
        viewer = get_team(career, viewer_team_id)
        if viewer is not None:
            # v0.4.2: the T&R entry also carries the fine that would
            # apply per race AFTER signing this driver (0 while the
            # team has fewer than 2 T&R drivers) — shown in the
            # market before signing, so the fine is never a surprise.
            def _costs_for(d):
                out = {str(seat): sign_cost(career, viewer["id"], d["id"], ("seat", seat))
                       for seat in (1, 2)}
                tr_quote = sign_cost(career, viewer["id"], d["id"], ("tr", None))
                if tr_quote is not None:
                    # v0.7.1: the fine counts FIT T&R drivers — an
                    # ill driver sitting in T&R while they recover
                    # does not count toward it.
                    tr_quote["fine_after"] = extra_driver_fine(
                        len(active_tr_drivers(career, viewer)) + 1, TR_FINE_FREE_COUNT)
                out["tr"] = tr_quote
                # v0.8.0: the bribe this driver wants from the viewer
                # (computed server-side from their hidden happiness /
                # loyalty — the market shows the want, never the
                # happiness behind it).
                out["bribe_want"] = bribe_want_for(career, viewer["id"], d)
                return out
            state["market_costs"] = {
                d["id"]: _costs_for(d)
                for d in career["drivers"]
                if d["status"] in ("free", "f2", "f1", "tr")
                and not (d.get("team_id") == viewer["id"])}
            # v0.8.0: the viewer's own secret meetings (agreed) and
            # cooldowns, keyed by driver id — other teams' meetings
            # are secret and never leave the server.
            state["my_meetings"] = {
                m["driver_id"]: {"target": m.get("target"),
                                "seat": m.get("seat"),
                                "bribe": m.get("bribe", 0.0)}
                for m in career.get("meetings") or []
                if m.get("requester_team_id") == viewer["id"]}
            state["my_cooldowns"] = {
                key.split(":", 1)[1]: rounds
                for key, rounds in (career.get("meeting_cooldowns") or {}).items()
                if key.split(":", 1)[0] == viewer["id"]}
            # v0.4: the viewer's own reg progress (percentages + cost
            # only) and their own winter-break offers for this round.
            state["reg_view"] = reg_view(career, viewer)
            state["wb_my_offers"] = list(
                (career.get("wb_offers") or {}).get(viewer["id"]) or [])
            # v0.9.5 item 6: the viewer's acceptances + picks (the
            # picking phase), their approach-cost position, and the
            # last resolved round's signings.
            acc_slots = {"seat1": [], "seat2": [], "tr": []}
            for off in (career.get("wb_acceptances") or {}).get(
                    viewer["id"]) or []:
                slot = "tr" if off.get("target") == "tr" \
                    else f"seat{off.get('seat')}"
                if slot in acc_slots:
                    acc_slots[slot].append(off["driver_id"])
            state["wb_my_acceptances"] = acc_slots
            state["wb_my_picks"] = (
                (career.get("wb_picks") or {}).get(viewer["id"])
                or {"seat1": [], "seat2": [], "tr": []})
            paid = float((career.get("wb_approach_paid") or {})
                         .get(viewer["id"], 0.0))
            countable = _wb_countable(state["wb_my_offers"], career,
                                      viewer["id"])
            state["wb_approach_info"] = {
                "count": len(state["wb_my_offers"]),
                "countable": countable,
                "paid": round(paid, 2),
                "next_cost": round(approach_marginal_cost(countable + 1), 2),
            }
            state["wb_last_results"] = list(career.get("wb_last_results") or [])
            # v0.9.5 item 4: the viewer's supply-offer rejection
            # cooldowns, keyed by target team id.
            state["my_relation_cooldowns"] = {
                key.split(":", 1)[1]: rounds
                for key, rounds in (career.get("relation_cooldowns") or {}).items()
                if key.split(":", 1)[0] == viewer["id"]}
            state["wb_status"] = {
                "round": career.get("wb_round", 0),
                "total_rounds": WINTER_BREAK_ROUNDS,
                "ready": list(career.get("wb_ready") or []),
                "done": bool(career.get("wb_done")),
                "phase": career.get("wb_phase") or "approaches",
            }
    # v0.4.1: the winter-break review — last season's final driver
    # standings (top 5), constructors, and the head-to-head of the
    # viewer's team's two main drivers last season. Built from the
    # last_season snapshot, so it is there for a migrated save too.
    if career.get("phase") == "winter_break":
        state["wb_review"] = winter_break_review(career, viewer_team_id)
        # v0.7.0: the season recap panel at the top of the winter
        # break — top 8 drivers, top 5 constructors, 12 round
        # winners of the season just finished.
        state["wb_recap"] = winter_break_recap(career)
    # v0.9.7 item 3c: driver-initiated meeting requests addressed
    # to the viewer's team (private — only the addressed team
    # sees them; names only, no hidden data).
    if viewer_team_id:
        state["my_meeting_requests"] = [
            {"id": r["id"], "driver_id": r["driver_id"],
             "driver": (get_driver(career, r["driver_id"]) or {}).get("name"),
             "seat": r.get("seat", 1)}
            for r in (career.get("driver_meeting_requests") or [])
            if r.get("team_id") == viewer_team_id]
    else:
        state["my_meeting_requests"] = []
    # v1.0.0 item 11: the winter-break status is public to every
    # viewer (the permanent WB pop-up shows round / phase / who we
    # are waiting on, team or no team).
    if career.get("phase") == "winter_break":
        ready_ids = set(career.get("wb_ready") or [])
        state["wb_status"] = {
            "round": career.get("wb_round", 0),
            "total_rounds": WINTER_BREAK_ROUNDS,
            "ready": list(career.get("wb_ready") or []),
            "done": bool(career.get("wb_done")),
            "phase": career.get("wb_phase") or "approaches",
            "waiting": [t["name"] for t in career["teams"]
                        if t.get("owner_player_id")
                        and t["id"] not in ready_ids
                        and not career.get("wb_done")],
        }
    if chart_on:
        return state
    for team in state["teams"]:
        team.pop("perf", None)
        # v0.6.3: your own car's reliability IS visible (it drives your
        # DNF chance, and the dashboard shows it) — other teams'
        # reliability stays hidden, and perf stays hidden for everyone.
        if team["id"] != viewer_team_id:
            team.pop("rel", None)
            team.pop("perf_res", None)
            team.pop("reli_res", None)
            team.pop("perf_res_gross", None)
            team.pop("reli_res_gross", None)
            team.pop("reg_research", None)
    for d in state["drivers"]:
        d.pop("perf", None)
    if state.get("last_reg_change"):
        viewer_name = None
        if viewer_team_id:
            vt = get_team(career, viewer_team_id)
            viewer_name = vt["name"] if vt else None
        for ch in state["last_reg_change"].get("changes", []):
            ch.pop("old", None)
            ch.pop("new", None)
            # v0.9.5: another team's adaptation % / reliability hit
            # is their private reg outcome when the chart is off.
            if ch.get("team") != viewer_name:
                ch.pop("adapted_pct", None)
                ch.pop("rel_loss_pct", None)
    return state
