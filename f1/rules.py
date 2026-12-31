"""Clean rules module — formulas taken from the original Rules.py / Team.py.

No globals, no input(). Pure functions so tests can call them directly.
"""
import math
import random

SEASON_LENGTH = 12
# v0.9.5: season length is variable (12-24 rounds). SEASON_LENGTH
# stays as the legacy default for careers built without an explicit
# length; each career carries its own season_length.
SEASON_LENGTH_MIN = 12
SEASON_LENGTH_MAX = 24
SEASON_LENGTH_DEFAULT = 18   # v1.0.2: career-setup default (was 16)
REG_CHANGE_YEAR = 2026
REG_INTERVALS = 4
MAX_SEASONS = 80   # v1.0.3: was 30 — 242 custom names sustain 80 seasons
POINTS_DIST = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]

# v0 decision: reg-change targets. The original Main.py had the reg-change call
# commented out with a TODO and a target formula (50 + perf - last perf) that
# would have wiped the grid; the task spec says minor every year, major every
# 4 years. Minor 12 / major 35 keeps research (capped at 70% of target) able
# to soften but never cancel a change, per regChange() itself.
REG_MINOR_TARGET = 12.0
REG_MAJOR_TARGET = 35.0


def update_points_dist(grid_size):
    """From Rules.py: top 10 for a 22-driver grid (our grid)."""
    if grid_size <= 22:
        return [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
    if grid_size <= 26:
        return [25, 18, 15, 12, 10, 8, 6, 5, 4, 3, 2, 1]
    return [25, 18, 15, 12, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1]


def reg_change(grid_avg, target, perf, research, rng=None):
    """From Rules.py regChange(), verbatim logic.

    base_loss = -target; research_gain = 12*log1p(research), capped at 70% of
    target; catch-up bonus max(0, (grid_avg - perf) * 0.35); chaos
    uniform(-4, 4); floor new_perf >= grid_avg * 0.72.
    """
    rng = rng or random
    base_loss = -target
    research_gain = 12 * math.log1p(research)
    research_gain = min(research_gain, target * 0.70)
    perf_gap = grid_avg - perf
    catchup_bonus = max(0, perf_gap * 0.35)
    chaos = rng.uniform(-4, 4)
    final_change = base_loss + research_gain + catchup_bonus + chaos
    new_perf = perf + final_change
    new_perf = max(new_perf, grid_avg * 0.72)
    return round(new_perf, 2)


# ---------------------------------------------------------------------------
# v0.4 — regulation research revamp (feature 7). The old reg_change()
# above is kept for the v0.1–v0.3 tests and as the formula family this
# is adapted from. The new model works on ADAPTED car perf, not on the
# current car perf:
#
#   new_perf = adapted + research_gain + chaos
#   research_gain = 12 * log1p(research), capped at 70% of target
#   chaos = uniform(-4, 4)
#
# with one hard rule: if a team adapted nothing and researched
# nothing, the new car is 0 perf — exactly (no chaos, no catch-up,
# no floor). The catch-up bonus and the 72%-of-average floor from
# the old formula are deliberately NOT applied here: both would
# resurrect a car that adapted nothing, contradicting the "0 perf"
# rule, and the unadapted formula itself already compresses the
# field (a top team must adapt far more than a backmarker, and a
# backmarker starts fully adapted). The research gain keeps the
# 12*log1p shape and the 70%-of-target cap from regChange().
# ---------------------------------------------------------------------------
REG_ADAPT_COST_PER_POINT = 0.5   # $M per point of car perf adapted
REG_OPENS_ROUND = 7               # reg research opens at round 7
WINTER_BREAK_ROUNDS = 3           # v0.4: winter break is 3 offer rounds
TR_RESEARCH_BONUS = 0.25          # v1.0.3: +25% research per T&R driver (reverted from v1.0.2 +30%; Develop driver contribution keeps +20%)
SWAP_FEE = 0.25                  # v1.0.2: $M fee for a main<->T&R swap

# v0.4.2: no hard cap on T&R or academy size — an exponential fine
# instead, charged per race. The first TR_FINE_FREE_COUNT T&R
# drivers (2) and the first ACADEMY_FINE_FREE_COUNT academy drivers
# (3) are free; the j-th extra driver beyond that costs
# $0.5M x 2^(j-1) per race: 1 extra = $0.5M, 2 extra = $1.5M,
# 3 extra = $3.5M. (Matthew's decision, 2026-11-11.)
TR_FINE_FREE_COUNT = 2
ACADEMY_FINE_FREE_COUNT = 3
EXTRA_DRIVER_FINE_BASE = 0.5     # $M per race for the first extra driver

# v0.4.2: academy loyalty — in winter-break offer resolution, an
# academy driver's own academy team's offer counts as if that team
# finished ACADEMY_LOYALTY_BOOST places higher in the constructors'
# championship (so a 5th-place academy team beats a 2nd-place rival
# for its own junior, and a 1st-place academy team always wins).
ACADEMY_LOYALTY_BOOST = 3
# v0.4.2: only unsigned drivers aged 25 or under may JOIN an academy
# (F2 or free agent). There is no age-out: members already in an
# academy stay until they sign a main/T&R contract or are released
# (e.g. the CSV's 26-year-old academy drivers Miyata and Herta are
# grandfathered in at the 2026 start).
ACADEMY_MAX_JOIN_AGE = 25


def extra_driver_fine(count, free_count):
    """v0.4.2 exponential fine, per race, for roster extras beyond
    the free allowance. count = how many T&R (or academy) drivers
    the team has; free_count = how many are free (2 for T&R, 3 for
    the academy). The j-th extra costs $0.5M x 2^(j-1) per race, so
    1 extra = $0.5M, 2 extra = $1.5M, 3 extra = $3.5M."""
    extras = max(0, int(count) - int(free_count))
    if extras <= 0:
        return 0.0
    return round(EXTRA_DRIVER_FINE_BASE * (2 ** extras - 1), 2)


# ---------------------------------------------------------------------------
# v0.4.2 — table-driven driver rating development (replaces DSUS()).
# The table is Attachment #2 ("Driver Rating Per Age"): age -> (Min,
# Average, Max skill), ages 12-49. The RATINGS in the attachments are
# NOT changed — this only changes how ratings DEVELOP at season end.
#
# At season end every driver ages +1 and their rating changes by a
# random integer drawn from the range implied by the table's
# year-over-year deltas for that age step:
#   low  = min(age+1) - min(age)
#   high = max(age+1) - max(age)
# (swapped when low > high). v0.4.3: the low end is the MIN-column
# delta (Matthew's choice — 2026-11-11); 20->21 still gives [2,3],
# but 26->27 is [0,1] (it was [0,0] under the v0.4.2 average delta).
# Examples from the spec: age 20->21 gives [2,3] (min 63->65, max
# 88->91) — Matthew's Câmara example; 25->26 gives [0,1]; 26->27
# gives [0,1]; 30->31 gives [-2,-1] (older drivers decline, never
# stay flat). The result is clamped to [min(age+1), max(age+1)] — so
# a driver who starts above the curve (Kimi Antonelli: 87 at 19,
# where the max is 85) is NEVER nerfed down, but can only grow up
# to the next age's max (88 at 20). Academy drivers get a 70%
# chance of the high end of the range (the smaller decline in
# decline years); everyone else draws uniformly.
# ---------------------------------------------------------------------------
RATING_TABLE = {
    12: (47, 51, 55), 13: (49, 54, 59), 14: (51, 57, 63),
    15: (53, 60, 67), 16: (55, 63, 71), 17: (57, 66, 75),
    18: (59, 70, 80), 19: (61, 73, 85), 20: (63, 76, 88),
    21: (65, 78, 91), 22: (67, 81, 94), 23: (68, 82, 96),
    24: (69, 84, 98), 25: (70, 85, 100), 26: (71, 86, 100),
    27: (72, 86, 100), 28: (72, 86, 99), 29: (72, 85, 98),
    30: (72, 84, 96), 31: (71, 83, 94), 32: (71, 82, 93),
    33: (71, 82, 92), 34: (70, 81, 91), 35: (70, 80, 90),
    36: (70, 80, 89), 37: (69, 79, 88), 38: (69, 79, 88),
    39: (68, 78, 88), 40: (67, 77, 87), 41: (66, 77, 87),
    42: (65, 76, 87), 43: (64, 75, 86), 44: (63, 75, 86),
    45: (62, 74, 86), 46: (61, 74, 86), 47: (60, 73, 86),
    48: (59, 73, 86), 49: (58, 72, 86),
}


def rating_bounds(age):
    """v0.7.4: (min, max) skill rating for a driver of this age, from
    the rating table. Ages outside the table use the nearest row —
    below 12 the age-12 row, 50+ the age-49 row."""
    row = RATING_TABLE.get(age)
    if row is None:
        row = RATING_TABLE[12] if age < 12 else RATING_TABLE[49]
    return (row[0], row[2])


def rating_growth_range(age):
    """(low, high) integer rating change for the age step age -> age+1,
    from the rating table's min- and max-skill deltas (v0.4.3: the
    low end is the MIN-column delta, Matthew's choice)."""
    cur = RATING_TABLE.get(age)
    nxt = RATING_TABLE.get(age + 1)
    if cur is None or nxt is None:
        return (0, 0)
    low = nxt[0] - cur[0]    # min-skill delta
    high = nxt[2] - cur[2]   # max-skill delta
    if low > high:
        low, high = high, low
    return (low, high)


def grow_rating(age, perf, is_academy=False, rng=None):
    """v0.4.2 rating development: the driver's NEW rating after the
    season-end step from age to age+1. age is the age BEFORE the
    birthday. Returns an int, clamped to [min(age+1), max(age+1)]."""
    rng = rng or random
    low, high = rating_growth_range(age)
    if is_academy and rng.random() < 0.70:
        change = high
    else:
        change = rng.randint(low, high)
    row = RATING_TABLE.get(age + 1)
    if row is None:
        return int(perf)
    return int(max(row[0], min(row[2], perf + change)))


def reg_change_v2(adapted, research, target, rng=None):
    """v0.4 reg change: next season's starting car perf from the
    adapted part of the car plus research gains.

    adapted: perf points already fitted to the new regulations.
    research: $M invested in regulation research after full adaptation.
    target: 12 (minor year) or 35 (major year).
    v0.7.5: the gain curve is scaled so the optimum (cap reached) is
    $10M in a minor year and $20M in a major year, and the minor cap
    rises 8.4 -> 15 so $10M buys more than $1M buys today (reg
    research should beat normal R&D): gain = cap * ln(1+R) / ln(1+R*)
    capped at cap, with cap 15 / R* 10 (minor) and cap 24.5 / R* 20
    (major). Minor: $1M -> ~+4.3, $5M -> ~+11.2, $10M -> +15. Major:
    $1M -> ~+5.6, $10M -> ~+19.3, $20M -> +24.5. (In a major year
    $10M now buys ~19.3, less than the 24.5 it bought before — the
    max is unchanged, you just need $20M to reach it.)
    Returns 0.0 exactly when nothing was adapted or researched."""
    rng = rng or random
    adapted = float(adapted or 0.0)
    research = float(research or 0.0)
    if adapted <= 0 and research <= 0:
        return 0.0
    if target <= 12:
        cap, r_star = 15.0, 10.0
    else:
        cap, r_star = 24.5, 20.0
    research_gain = min(cap * math.log1p(research) / math.log1p(r_star),
                        cap)
    chaos = rng.uniform(-4, 4)
    return round(max(0.0, adapted + research_gain + chaos), 2)


def reg_squeeze(perfs):
    """From Rules.py regSqueeze(): compresses a too-spread field toward the top.

    Returns a dict {index: new_perf}. Only applied when spread > 150.
    """
    ordered = sorted(perfs, reverse=True)
    max_perf, min_perf = ordered[0], ordered[-1]
    perf_diff = max_perf - min_perf
    a_temp = (max_perf - 150) - min_perf
    out = {}
    for i, p in enumerate(perfs):
        if perf_diff > 150:
            out[i] = p + (a_temp * ((max_perf - p) / perf_diff)) if perf_diff else p
        else:
            out[i] = p
    return out


# v0.5.2: Develop gain — no hard cap (Matthew never likes hard caps).
# Two diminishing returns instead:
#   (1) headroom: gain scales with (PERF_MAX - perf)/PERF_MAX, so
#       research gets less effective the closer a car is to the perf
#       ceiling and fades to zero there (v1.0.0: ceiling 400 -> 500);
#   (2) sqrt(pool): doubling the banked research only multiplies the
#       gain by ~1.41x, so saving up money at a low perf and dumping
#       it all at once is inefficient — developing regularly wins.
# The old formula ((400/perf)**2.5 * pool/3) exploded at low perf
# with a big pool (verified live: $7M at perf 125 gave +88.7,
# Aston 125 -> 213.7, top of the chart). The driver development
# factor is applied by the caller (do_develop), not here.
DEV_GAIN_K = 12.0
PERF_MAX = 500.0  # v1.0.0: car perf ceiling (was 400)


def add_perf_gain(perf, investment):
    """v0.5.2: performance += DEV_GAIN_K * ((PERF_MAX - perf)/PERF_MAX) * sqrt(pool).

    Calibrated so the normal round is unchanged: $3M at perf 165
    (pool 6.0) gains ~20.9 before the driver factor (old: 22.1),
    while the $7M dump at perf 125 gains ~34.2 (old: 88.7).
    """
    if perf >= PERF_MAX:
        return 0.0
    headroom = min(1.0, max(0.0, (PERF_MAX - perf) / PERF_MAX))
    pool = max(0.0, investment)
    return DEV_GAIN_K * headroom * math.sqrt(pool)


def add_rel_gain(investment):
    """From Team.py addRel(): reliability += investment / 100."""
    return investment / 100.0


# v0.4.2: DSUS() (the old age-banded skill updater from Rules.py)
# is GONE, replaced by grow_rating() above — the table-driven
# development from Attachment #2. The old bands disagreed with the
# table (e.g. they capped a 19-year-old at 85 while Antonelli sits
# at 87); the new function clamps to the table instead, so no
# rating in the attachments ever changes, and growth follows the
# table's year-over-year deltas. Retirement logic below is unchanged.


def retirement_chance(age, championships=0, team_pos=6, driver_points=0,
                      team_points=0, ret_min_age=30, rep=2.5, wins=0,
                      trajectory=0, perf_gap=0.0):
    """v0.7.2 rework (Matthew): a driver starts having a retirement
    chance at 30, not the original code's 42 — and the ramp above
    the minimum is GENTLE, so drivers are not very likely to retire
    within the first few years after it. Every factor that means
    "in a better position" lowers the chance: performing well
    (share of the team's points, plus wins), a good / frontrunner
    car (constructors' position and how close its perf is to the
    fastest car), a higher reputation, and a team whose trajectory
    is going up (constructors' places gained vs last season).
    Titles delay the start a little (a champion keeps going), as in
    the original. There is NO maximum age any more — a driver who
    is still performing at 50+ stays (Matthew: real drivers like
    Lewis Hamilton say they are not ready to give up). Returns the
    retirement chance in percent, clamped to [0, 95] — never certain.
    """
    threshold = ret_min_age + championships / 1.5
    if age < threshold:
        return 0.0
    base = (age - ret_min_age) * 1.5
    if team_points and team_points > 0:
        share = driver_points / team_points
    else:
        share = 0.5  # no team points to share (a pointless team, or a
        # free agent): neutral — the team's position already says
        # how bad the situation is.
    perf_term = (0.5 - share) * 25.0 - min(wins, 5) * 1.0
    team_term = (team_pos - 1) * 2.0
    rep_term = (2.5 - rep) * 6.0
    traj = max(-3, min(3, trajectory))
    traj_term = -4.0 * traj
    gap_term = min(max(perf_gap, 0.0), 60.0) / 10.0
    chance = base + perf_term + team_term + rep_term + traj_term + gap_term
    return max(0.0, min(95.0, chance))


def is_retiring(age, championships=0, team_pos=6, driver_points=0,
                team_points=0, ret_min_age=30, rng=None, rep=2.5, wins=0,
                trajectory=0, perf_gap=0.0):
    """v0.7.2: one roll against retirement_chance — no forced
    retirement at any age. A strong 50+ performer can keep racing."""
    rng = rng or random
    chance = retirement_chance(age, championships, team_pos, driver_points,
                               team_points, ret_min_age, rep=rep, wins=wins,
                               trajectory=trajectory, perf_gap=perf_gap)
    if chance <= 0:
        return False
    return rng.random() * 100 <= chance


# ---------------------------------------------------------------------------
# v0.7.1: driver reputation redesign (hidden from all player UI; bot
# judgements only). Rep lives on the same scale (~1.0-4.4+, Verstappen
# 4.4) and is clamped to [1.0, 5.0] after every change. Three
# components:
#   (a) teammate comparison, Elo-style, after each race weekend —
#       race head-to-head (K 0.08) and qualifying head-to-head
#       (K 0.04, half the race weight), zero-sum, only when both
#       teammates actually raced / qualified that round;
#   (b) finish vs team context, race only — the base gain by finish
#       is multiplied by a team factor (winning from a backmarker
#       team is worth up to 2.5x a win from the constructors'
#       leaders);
#   (c) season end at the rollover — standings vs team position,
#       plus the championship bonus.
# The F2 rep formula (a slow moving average in
# run_race_weekend's F2 loop) is untouched; the F2 champion gets a
# separate +0.5 boost at the rollover.
# ---------------------------------------------------------------------------
DRIVER_REP_MIN = 1.0
DRIVER_REP_MAX = 5.0
DRIVER_REP_K_RACE = 0.08
DRIVER_REP_K_QUALI = 0.04
DRIVER_REP_ELO_DIVISOR = 1.0
DRIVER_REP_CHAMPION_BONUS = 0.5
DRIVER_REP_CHAMPION_BONUS_NON_TOP = 0.75  # ...from a team that did not win the constructors'
DRIVER_REP_SEASON_RATE = 0.02  # per place above/below the team, season end
DRIVER_REP_SEASON_CAP = 0.15
DRIVER_REP_F2_CHAMPION_BONUS = 0.5

# v0.7.1: random driver illness / injury — 0.5% per F1 main driver
# per race round, so about one incident a season across the whole
# 22-driver grid.
ILLNESS_CHANCE = 0.005
ILLNESS_MIN_ROUNDS = 1
ILLNESS_MAX_ROUNDS = 2


def clamp_driver_rep(rep):
    """Keep driver reputation on [1.0, 5.0]."""
    return max(DRIVER_REP_MIN, min(DRIVER_REP_MAX, float(rep)))


def elo_expected(rep_a, rep_b):
    """Expected score for driver A against teammate B:
    E = 1 / (1 + 10^(-(rep_a - rep_b) / 1.0)). A 2.12 driver against
    a 4.41 teammate expects ~0.005 — losing costs them almost
    nothing, beating the 4.41 gains almost the full K."""
    return 1.0 / (1.0 + 10.0 ** (-(rep_a - rep_b) / DRIVER_REP_ELO_DIVISOR))


def teammate_elo_delta(rep_a, rep_b, actual_a, k):
    """Zero-sum Elo change for driver A: K * (actual - expected).
    actual_a is 1 if A finished ahead, 0 if behind, 0.5 if tied.
    Returns the delta for A; B loses exactly this much."""
    return k * (actual_a - elo_expected(rep_a, rep_b))


def finish_rep_base(pos):
    """v0.7.1 (b): base rep change by race finish — P1 +0.10, P2
    +0.06, P3 +0.04, P4-5 +0.02, P6-10 +0.01, P11+ 0. A mechanical
    DNF (pos None) is not the driver's fault: 0."""
    if pos is None:
        return 0.0
    if pos == 1:
        return 0.10
    if pos == 2:
        return 0.06
    if pos == 3:
        return 0.04
    if pos <= 5:
        return 0.02
    if pos <= 10:
        return 0.01
    return 0.0


def team_rep_factor(team_pos):
    """v0.7.1 (b): 1 + (team_constructors_pos - 1) * 0.15, capped at
    2.5. Winning from the 1st-place team is worth the base; from a
    5th-place team 1.6x; from an 11th-place team 2.5x."""
    return min(2.5, 1.0 + (team_pos - 1) * 0.15)


def prize_money_for_pos(constructor_pos):
    """End-of-season prize money for a constructors' finishing
    position (Main.py): 1st $12M, others 11 - 0.65 x pos. Paid in
    end_of_season — v1.0.2: this is the ONLY post-season cash
    injection (EPSCI, the old local-version system it replaced,
    is removed). v0.9.3 (2): the single
    source for the formula — the Standings tab's Projected Prize
    column reads the same numbers (public_state's prize_by_pos),
    so the projection can never drift from what is paid."""
    return 12.0 if constructor_pos == 1 else (11.0 - (0.65 * constructor_pos))


def finance_estimates(constructor_pos):
    """From Main.py Finances screen (displayed as estimates there).

    EPRG: estimated per-race gains, paid after each race.
    v1.0.2: EPSCI (the old local-version post-season injection)
    is REMOVED — prize money (prize_money_for_pos) replaced it
    and is the only post-season payment.
    """
    eprg = (1.75 - (0.025 * (constructor_pos * 2))) + \
        (1.75 - (0.025 * ((constructor_pos * 2) - 1)))
    return {"eprg": round(eprg, 2)}


# ---------------------------------------------------------------------------
# v0.8.0: driver happiness + loyalty (Matthew's locked answers, 2026-11-25).
# Happiness and loyalty are floats 1.0-5.0 per (driver, team) relation.
# Level = the value rounded to the nearest integer (halves up):
#   1 Very unhappy, 2 Unhappy, 3 Neutral, 4 Happy, 5 Very happy.
# ---------------------------------------------------------------------------

HAPPINESS_WORDS = {
    1: "Very unhappy",
    2: "Unhappy",
    3: "Neutral",
    4: "Happy",
    5: "Very happy",
}

# v0.8.0: the per-race rating effect of happiness (applied per race
# only, never accumulated): very unhappy -2, unhappy -1, neutral 0,
# happy +1, very happy +2.
HAPPINESS_RATING_ADJ = {1: -2, 2: -1, 3: 0, 4: 1, 5: 2}


def happiness_level(value):
    """v0.8.0: the happiness level (1-5) of a stored float value —
    round to nearest, halves up, clamped to [1, 5]."""
    v = float(value or 3.0)
    lvl = int(v + 0.5)
    return max(1, min(5, lvl))


def happiness_word(value):
    """v0.8.0: the level word for a stored happiness float."""
    return HAPPINESS_WORDS[happiness_level(value)]


def happiness_rating_adj(value):
    """v0.8.0: the per-race rating adjustment for a stored happiness
    float (see HAPPINESS_RATING_ADJ)."""
    return HAPPINESS_RATING_ADJ[happiness_level(value)]


def bribe_want(happiness_value, loyalty_value):
    """v0.8.0: the bribe ($M) a driver wants before they will sign
    happily. Base by happiness level with the team in question:
    very happy $2M, happy $1M, neutral/unhappy $0 — multiplied by
    loyalty: high (4-5) x2, medium (3) x1, low (1-2) x0.5. So a
    very happy + high-loyalty driver wants ~$4M, a very happy +
    low-loyalty driver ~$1M, and an unhappy driver wants $0 (do not
    bribe an unhappy driver — it is wasted)."""
    base = {5: 2.0, 4: 1.0}.get(happiness_level(happiness_value), 0.0)
    if base <= 0.0:
        return 0.0
    lvl = happiness_level(loyalty_value)
    mult = 2.0 if lvl >= 4 else (1.0 if lvl == 3 else 0.5)
    return base * mult


# ---------------------------------------------------------------------------
# v0.9.5 helpers
# ---------------------------------------------------------------------------

def reg_opens_round_for(season_length):
    """Round at which the reg state freezes and adaptation / reg
    research open: the first round of the second half of the season
    (12 -> 7, 14 -> 8, 24 -> 13)."""
    return int(season_length) // 2 + 1


def calendar_vote_options(season_length):
    """The calendar-length vote options as deltas from the current
    length (v0.9.7 item 4: FIVE options). Normally {-2, -1, keep,
    +1, +2}; near the bounds the whole block shifts instead of
    clamping (Matthew's rule): at 12 rounds {0,+1,+2,+3,+4}, at 13
    {-1,0,+1,+2,+3}, at 23 {-3,-2,-1,0,+1}, at 24 {-4,-3,-2,-1,0}
    — always five consecutive deltas inside [12, 24]."""
    n = int(season_length)
    shift = 0
    if n - 2 < SEASON_LENGTH_MIN:
        shift = SEASON_LENGTH_MIN - (n - 2)
    elif n + 2 > SEASON_LENGTH_MAX:
        shift = SEASON_LENGTH_MAX - (n + 2)
    return [d + shift for d in (-2, -1, 0, 1, 2)]


# v0.9.5 Addition A: a reg change hurts reliability in proportion to
# the share of reg-affected parts left unadapted. 100% unadapted
# costs 8 percentage points (minor) or 16 (major); fully adapted
# costs nothing. Reliability is stored 0..1, so the loss is a
# fraction (8 points = 0.08).
REG_REL_LOSS_MINOR = 0.08
REG_REL_LOSS_MAJOR = 0.16


def reg_reliability_loss(unadapted_share, major):
    """Reliability loss (0..1 fraction) for leaving unadapted_share
    (0..1) of the reg-affected parts unadapted."""
    share = max(0.0, min(1.0, float(unadapted_share or 0.0)))
    return share * (REG_REL_LOSS_MAJOR if major else REG_REL_LOSS_MINOR)


# v0.9.5 item 6: winter-break approach cost. The total cost of n
# offerings in one WB round is $0.5M x 2^(n-1): 1 = $0.5M, 2 =
# $1.0M, 3 = $2.0M, 4 = $4.0M. Approaches are charged
# incrementally: the n-th approach costs total(n) - total(n-1).
APPROACH_BASE_COST = 0.5


def approach_total_cost(n):
    """Total $M cost of n countable approaches in one WB round."""
    n = int(n)
    if n <= 0:
        return 0.0
    return APPROACH_BASE_COST * (2 ** (n - 1))


def approach_marginal_cost(n):
    """$M cost of the n-th approach (n >= 1)."""
    n = int(n)
    if n <= 0:
        return 0.0
    return approach_total_cost(n) - approach_total_cost(n - 1)
