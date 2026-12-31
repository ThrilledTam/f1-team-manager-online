"""Clean data models for the F1 manager — plain dicts, fully JSON-serializable.

The save document is exactly the output of Career.to_dict(): the same shape
could later be stored in Firebase Firestore or Supabase without changing it.
No matplotlib, no ANSI colours, no input() anywhere.
"""
import copy
import uuid

CUSTOM_COLOURS = [
    "#e67e22", "#f39c12", "#9b59b6", "#fd79a8", "#8B4513",
    "#2D3436", "#7CB342", "#C3B091", "#AD1457", "#827717",
    # v0.9.0 (9): 5 more, unique RGBs vs the 10 above, vs every grid
    # team colour and every stored-team colour (builder's picks,
    # correctable — Matthew asked for 5 more, no names given):
    # teal, lavender, peach, pale yellow, violet.
    "#00B8A9", "#A29BFE", "#FAB1A0", "#FFEAA7", "#6C5CE7",
]
# v0.7.3: the real female drivers (verified 2026-11-15 — Westcott
# via F1 Academy, the others from the 2026 grid data). Mari Boya
# is MALE (verified via Wikipedia / FIA F2) — do NOT mark him F.
# Everyone else, including all fictional/generated drivers, is "M".
FEMALE_DRIVERS = frozenset({
    "Mathilda Paatz", "Marta García", "Abbi Pulling", "Doriane Pin",
    "Payton Westcott",
})


def new_driver_id():
    return "d-" + uuid.uuid4().hex[:10]


def make_driver(data, status="free", team_id=None):
    """data: one entry from GRID_2026 (name, age, perf, rep, cha, contract,
    mv, salary). contract 'DNA' in the original means no contract — stored 0.
    """
    return {
        "id": new_driver_id(),
        "name": data["name"],
        "age": int(data["age"]),
        "perf": float(data["perf"]),
        "rep": float(data["rep"]),
        "cha": int(data["cha"]),
        "contract_left": int(data["contract"]) if isinstance(data["contract"], int) else 0,
        "mv": float(data["mv"]),
        "salary": float(data["salary"]),
        "points": 0,           # championship points this season (follow
                               # the driver across teams, like real F1)
        "team_points": 0,      # v0.2.1: points scored for the CURRENT team
                               # this season — reset whenever the driver
                               # joins a new team; this is what counts
                               # toward a constructor total, never the
                               # driver's championship total
        "last_team_id": None,  # v0.2.1: team the driver last raced for
                               # (shown in the standings once they are a
                               # free agent, like real F1)
        "season_wins": 0,
        "best_pos": None,
        # v0.4: standings tie-breaks (points -> wins -> best finish ->
        # whoever got there first). best_finish_round is the round in
        # which best_pos was achieved (earliest wins a tie).
        "best_finish_round": None,
        "season_podiums": 0,   # v0.4: P1-P3 finishes this season
        "season_qual_h2h": 0,  # v0.4: times they out-qualified their
                               # teammate this season (head-to-head)
        "finish_sum": 0,       # v0.4: sum of race finishing positions
                               # this season (bot drop rule uses the
                               # average: finish_sum / finish_count)
        "finish_count": 0,
        # v0.4.4: F1 Grands Prix started this season (the F1 race loop
        # only — F2 races do not count). A driver who raced in F1
        # stays registered in the Drivers' Championship even with 0
        # points, even if they are no longer a main driver (swapped to
        # T&R, dropped to free agency) — like real F1, where a replaced
        # driver stays in the table. Reset with the season; an F2
        # driver signed into F1 starts at 0 (their F2 starts do not
        # carry over).
        "f1_races": 0,
        # v0.5: CAREER F1 totals — Grand Prix starts and wins over the
        # driver's whole career. These NEVER reset: not at season end,
        # not on signing, not on a team change. They drive the
        # development contribution (game.driver_dev_contrib): the more
        # a driver has raced and won, the more they help develop the
        # car. Start-of-2026 values come from data.CAREER_STATS (real
        # totals at the end of 2025); juniors default to (0, 0). Only
        # the F1 race loop increments them.
        "gp_starts": 0,
        "gp_wins": 0,
        "qual_time": None,
        "qual_pos": None,
        "race_time": None,
        "race_pos": None,
        # v0.4: status gains "tr" (Test & Reserve). A T&R driver is
        # affiliated with a team (team_id set, contract_left 1-4,
        # full salary paid) but does not race. v0.4.4: a T&R driver
        # who raced earlier this season DOES appear in the F1
        # standings (their f1_races keep them registered, like real
        # F1) — only a T&R driver who has never raced in F1 is absent.
        # See game.py team_tr_drivers().
        "status": status,          # "f1" | "free" | "f2" | "queued" | "pool" | "retired" | "tr"
        "team_id": team_id,
        # v0.7.1: illness / injury. A driver out of their race seat
        # carries ill_until_round (the last round they miss this
        # season) + ill_label ("ill" / "injured") + ill_seat (the
        # seat they own). The substitute standing in carries
        # ill_sub_for (the ill driver's id) and ill_sub_from
        # ("tr" = the team's Test & Reserve, "free" = a free-agent
        # fill). A driver standing in for someone else has
        # ill_until_round None while their ill_sub_* fields point
        # at the driver they cover.
        "ill_until_round": None,
        "ill_label": None,
        "ill_seat": None,
        "ill_sub_id": None,
        "ill_sub_for": None,
        "ill_sub_from": None,
        # v0.7.3: an F2 driver holding an F1 T&R contract (f2_tr)
        # KEEPS racing in F2 — their F2 tally stays in the plain
        # fields (points / season_wins / season_podiums / best_pos)
        # and their F1 results (illness-substitute races only) go
        # in the f1_* fields. Replaces the v0.7.1 freeze (f2_left /
        # f2_points): a promoted driver no longer has their F2
        # points frozen, and they stay eligible for the F2 title.
        "f2_tr": False,
        "f1_points": 0,
        "f1_wins": 0,
        "f1_podiums": 0,
        "f1_best_pos": None,
        "f1_best_finish_round": None,
        # v0.7.3: gender ("M" / "F") — a small indicator next to the
        # driver's name everywhere in the UI. The five real female
        # drivers are in FEMALE_DRIVERS above; everyone else is "M".
        # v1.0.2: Matthew's custom-names list marks some generated
        # drivers female in the data itself ("gender": "F").
        "gender": data.get("gender")
                  or ("F" if data["name"] in FEMALE_DRIVERS else "M"),
        # v1.0.2: the team whose colours the driver carries in the
        # standings — a frozen frame as of the end of the last race
        # they actually raced in. Signing elsewhere (even as T&R)
        # does not recolour them until they race for the new team;
        # a teamless driver keeps their last racing team's colours.
        "standings_team_id": team_id if status == "f1" else None,
        # v0.7.5: the cheats-menu 'Retire at season end' toggle
        # (only settable while the master is on).
        "retire_at_season_end": False,
        # v0.9.7 item 3d: anti-rust tracking — consecutive seasons
        # ended without a main seat. Reset to 0 by a season ended
        # in a main seat; the longer an elite driver sits out, the
        # harder the market works to place them (see game.py
        # market-awareness helpers).
        "seatless_seasons": 0,
        # v0.8.0: driver happiness + loyalty, per (driver, team)
        # relation — floats 1.0-5.0 (level = rounded value: 1 very
        # unhappy, 2 unhappy, 3 neutral, 4 happy, 5 very happy).
        # "happiness" / "loyalty" are the CURRENT values (with the
        # driver's current or last team); the *_by_team dicts keep
        # the value for every team the driver has been at, so a
        # re-signing can average the current value with the value
        # from the last stint there. A free agent or unaffiliated F2
        # driver sits at neutral (3.0) until newly signed. Loyalty
        # starts low (1.0) on a brand-new relation and grows with
        # tenure, faster when happy. tuning_against_streak counts
        # consecutive races the driver has been disadvantaged by
        # tuning; tr_bench_races counts consecutive races benched
        # as T&R; activity_round is the round key of the last
        # activity done with the driver (one per driver per round).
        "happiness": 3.0,
        "loyalty": 3.0,
        "happiness_by_team": {},
        "loyalty_by_team": {},
        "tuning_against_streak": 0,
        "tr_bench_races": 0,
        "activity_round": None,
        # v0.7.1: the slot the driver last held on a team ("seat1" /
        # "seat2" / "tr") — set when they leave a team slot so the
        # winter-break Drivers tab can offer expired drivers for
        # re-signing into the slot they held.
        "last_slot": None,
        # v0.4.2: Driver Academy affiliation — the team whose junior
        # programme the driver belongs to (None = no academy). The
        # driver keeps their status ("f2" or "free") and still races
        # in F2 / sits in the free-agent pool; the academy is an
        # affiliation on top: the team pays 1/3 of the salary, the
        # driver weighs that team's offers more heavily, and their
        # rating growth is weighted toward the top of the range.
        # Cleared the moment they sign a main or T&R contract.
        "academy_team_id": None,
    }


def make_team(data, team_id=None):
    return {
        "id": team_id or ("t-" + uuid.uuid4().hex[:10]),
        "name": data["name"],
        "colour": data["colour"],
        "money": float(data["money"]),
        "c_wins": int(data["c_wins"]),
        "perf": float(data["perf"]),
        "rel": float(data["rel"]),
        "supplier_id": None,       # filled in after all teams exist
        "supplier_name": data.get("supplier"),
        "sup_stage": int(data.get("sup_stage") or 0),
        # v0.6: team relationships — the supplier link above is now
        # dynamic and mechanical (donations, contracts, WANTED
        # drivers). relation_years is the contract years left
        # (starting relations get 2). wanted lives on a supplied
        # team's dict (customer or junior, v0.6.6) and is set by its
        # parent (supplier).
        # v0.6.6: break_notice is a pending unilateral break —
        # {rounds_left, breaker_id} — the deal ends when the counter
        # hits 0 (see game.break_relation). junior_share_* are the
        # 15% race-prize share: a junior team pays 15% of its race
        # prize to its parent after each race (junior_share_last_race
        # / _season), and a parent receives it from its junior
        # (junior_share_received_last_race / _season).
        "relation_years": 2 if int(data.get("sup_stage") or 0) > 0 else 0,
        # v0.7.0: hidden team reputation (0-100, starts at 50) — the
        # team's standing with the paddock. It moves with results,
        # wins, driver quality and donations, and quietly bends how
        # bots treat the team (donations, offers, proposals). It is
        # NEVER sent to a client (see game.public_state) — players
        # only ever see the outcomes.
        "team_rep": 50.0,
        "wanted": [],               # [{driver_id, reward}] — max 3,
                                    # set by the parent of a supplied team
        "break_notice": None,
        "junior_share_last_race": 0.0,
        "junior_share_season": 0.0,
        "junior_share_received_last_race": 0.0,
        "junior_share_received_season": 0.0,
        "tuning": 0,
        "perf_res": 0.0,           # $M of performance research banked (net)
        "reli_res": 0.0,           # $M of reliability research banked (net)
        # v1.0.0: gross $M invested since the last Develop, before
        # cross-subtraction / T&R multiplication — display only.
        "perf_res_gross": 0.0,
        "reli_res_gross": 0.0,
        "reg_research": 0.0,       # $M invested toward the NEXT reg change
        # v0.4: regulation adaptation state (feature 7). Initialised
        # at the start of round 7 for next season's regulations:
        # reg_total is the car perf at round 7, reg_unadapted is the
        # part still to adapt (own perf - bottom team's perf in a
        # minor year, the full perf in a major year), reg_adapted is
        # the part already fitted. Next season's car perf is
        # reg_adapted + research gains, applied when the season
        # starts. reg_pending marks a change waiting to be applied.
        "reg_total": 0.0,
        "reg_adapted": 0.0,
        "reg_unadapted": 0.0,
        # v0.9.5 Addition A: the unadapted amount at the freeze —
        # the denominator for the unadapted share that scales the
        # reliability hit at the rollover.
        "reg_unadapted_initial": 0.0,
        "reg_pending": False,
        # v1.0.0: bot team traits — one Primary trait ("invest" /
        # "save" / "balanced") with its own aggression level 1-5,
        # plus Auxiliary traits ("supply", "full_house") each with
        # a level 1-5 or 0 = off. None means "not assigned yet" (a
        # stored team randomises on first joining; a returning team
        # keeps its traits). Shown and edited only in the cheats
        # menu; they steer bot decisions only (inert while human-run).
        "bot_traits": None,
        # v0.9.5 item 4: relation-quality tracking (customer side)
        # — donations received from the current supplier during
        # this tie, and the year the tie started. Reset whenever
        # the relation forms or ends.
        "relation_donations_count": 0,
        "relation_donations_total": 0.0,
        "relation_since_year": None,
        "driver1_id": None,
        "driver2_id": None,
        "is_ai": True,
        "owner_player_id": None,
        "points": 0,
        "points_kept": 0,  # v0.2: points scored for this team by drivers
                           # who have since left (stay with the team)
        "best_pos": None,
        # v0.4: constructors' wins this season (race wins by either
        # driver) and the round the team's best finish was achieved
        # — both feed the new standings sort (feature 1).
        "season_wins": 0,
        "best_finish_round": None,
        # v0.4.2: bot academy bookkeeping — an AI team adds at most
        # one academy driver per season (see game.py ai_act); reset
        # at season end.
        "ai_academy_signed": False,
        # v0.8.5: the manager assistant — when ON for a human-owned
        # team, part of the team's bot auto-manages the driver
        # academy (hiring/firing) and suggests its three best next
        # moves each round (see game.py assistant_suggestions).
        # Costs $0.2M per race. Default OFF.
        "manager_assistant": False,
        # v0.9.0 (1): the round key ("2029R3" / "2029WB2") of the last
        # round the assistant was PAID for — so a mid-round toggle-on
        # charges once for that round, and the start-of-round charge
        # never double-charges. Private: stripped from the broadcast.
        "assistant_paid_key": None,
        # v0.9.0 (18): whether the team is currently in debt (money
        # below $0) — the warning pop-up fires only when this flips
        # from False to True (first going negative in a stretch).
        # debt_interest_last_race is the interest actually charged
        # after the last race (0 when the team was not in debt).
        "in_debt": False,
        "debt_interest_last_race": 0.0,
        # v0.9.0 (4/11): a fully custom team (player-chosen name +
        # colour) — only a custom team can leave the sport WITH its
        # manager (item 4); a stored-team pick (a real team) leaves
        # as principal only, like any grid team. Set at creation.
        "is_custom": False,
        # v0.7.4: per-team Notes (post-it notes on the dashboard) —
        # [{id, text}]. Private: stripped from public_state, only
        # ever sent to the owning team via my_team_public.
        "notes": [],
    }


def new_career_dict(name, host_nickname, chart_on=True):
    return {
        "version": 1,
        "save_id": None,
        "name": name,
        "host": host_nickname,
        "year": 2026,
        "season_index": 0,         # 0-based; 2026 is season 0, max 80 seasons
        "round": 1,                # 1..12 within the season
        "phase": "round",          # round | qual_results | race_results |
                                   # winter_break | finished
        "settings": {"chart_on": bool(chart_on)},
        "teams": [],
        "drivers": [],
        "advanced": [],            # team ids that hit Advance this round
        "results_vote": [],        # v0.1: player ids that voted NEXT at the
                                   # current results stage (qual/race)
        "results_stage": None,     # v0.1: None | "qual" | "race" while the
                                   # room is looking at results pages
        "circuit": None,           # v0.1: current round's Grand Prix name
        "circuit_laps": None,      # v0.1: laps for the current circuit
        "race_history": [],        # v0.1: [{year, round, circuit, laps,
                                   #   qual: [full rows], race: [full rows],
                                   #   top3: [{driver, team}]}]
        "champion_history": [],    # [{year, driver, team, points}]
        "prev_driver_order": [],   # v0.2: driver ids in last season's
                                   # finishing order, best first — the
                                   # tie-breaker for driver_standings(),
                                   # so the new season opens in last
                                   # season's order (all on 0 points)
        "prev_team_order": [],     # v0.4: same for constructors — team
                                   # ids in last season's finishing
                                   # order, so the constructors' table
                                   # opens in last season's order too
        # v0.4: winter break (feature 6). After a season ends the
        # winter break runs 3 rounds of simultaneous driver offers:
        # wb_round is the current offer round (1-3), wb_offers maps
        # team id -> [{driver_id, target, contract_years}], wb_ready
        # is the team ids that have submitted offers / hit NEXT this
        # round, wb_done is True once all 3 rounds + auto-fill are
        # complete and the next season can start. last_season is a
        # snapshot of the season just finished (final standings +
        # per-driver stats) for the winter-break review.
        "wb_round": 0,
        "wb_offers": {},
        "wb_ready": [],
        "wb_done": False,
        # v0.6: pending relation proposals — {id, proposer_team_id,
        # target_team_id, kind, supplier_team_id, customer_team_id,
        # years}. Proposals are winter-break only and expire when the
        # next season starts (see start_next_season).
        "relation_proposals": [],
        # v0.8.0: secret meetings before poaching — meetings is the
        # list of AGREED meetings [{requester_team_id, driver_id,
        # target, seat, bribe, year, round}] (consumed on signing,
        # cleared at season end); meeting_cooldowns maps
        # "team_id:driver_id" -> rounds left before that team may
        # try that driver again after a declined meeting.
        # media_rumours is the PlanetF1-style rumour feed
        # [{text, kind, year, round}] for the Media & Rumours tab;
        # driver_messages is the happy-driver messages to their own
        # manager [{driver, team_id, text, year, round}]; team_notices
        # is the per-team notices shown in the losing team's Drivers
        # tab after a poach [{team_id, text, year, round}].
        "meetings": [],
        "meeting_cooldowns": {},
        # v0.9.7 item 3c: driver-initiated secret-meeting requests —
        # [{id, driver_id, team_id, seat, year, round,
        # expires_round}]. A driver asks a team for a main seat; bot
        # teams answer at once, human teams answer in the Driver
        # Market (unanswered requests expire). driver_meeting_
        # cooldowns maps driver_id -> rounds left before that driver
        # may ask again after a refusal/expiry.
        "driver_meeting_requests": [],
        "driver_meeting_cooldowns": {},
        "media_rumours": [],
        # v1.0.2: FIA Announcements — [{round, label, text, kind}]
        # for the current season (calendar vote result, sickness /
        # injury, reg adaptation opening, championship clinched,
        # team joining/leaving). Cleared at the season rollover;
        # winter-break announcements carry label "Winter break".
        "fia_announcements": [],
        "driver_messages": [],
        "team_notices": [],
        "last_season": None,
        # v0.7.0: one snapshot per completed season, for the clickable
        # champion years (see game.get_season_detail) — {year,
        # drivers: [{name, team, team_id, points, wins, podiums,
        # best_pos}], teams: [{id, name, points, wins, best_pos}]},
        # in the same shape as last_season (which stays as-is).
        "season_snapshots": [],
        "transfers": [],           # ["Driver from X to Y"] this season
        "retired_this_season": [],
        # v0.7.5: the cheats-menu master toggle 'Custom Driver
        # Retirements' (renamed v0.9.1; field still custom_retirements)
        # (default OFF — only toggled drivers retire at season end
        # while it is on).
        "custom_retirements": False,
        # v0.9.1 (4): the cheats-menu "Custom Team Retirements"
        # toggle (default OFF — the automatic bot team-leaving roll
        # runs; ON disables it, only cheats force-leave applies).
        "custom_team_retirements": False,
        # v0.9.0 (4/5/11/14): teams OUTSIDE the grid — the stored
        # pool (Renault, Sauber, Lotus, Alfa Romeo + 10 car
        # companies, seeded in build_new_career) plus any grid team
        # that leaves the sport (its full record is kept, so a
        # returning team keeps its stats). A stored team is a full
        # team dict; joining resets its perf/money to the standard
        # setup (see team_joins_grid). Public view only (name /
        # colour / titles) reaches clients — see public_state.
        "stored_teams": [],
        # v0.9.0 (14): cheats-forced grid changes queued for the
        # next winter break — [{kind: "join"/"leave", ref: name/id}].
        # Processed at the winter-break open (wb_round 1); applied
        # immediately if set during a winter break.
        "cheat_grid_queue": [],
        # v0.9.0 (4/13): the winter-break round the bot leaving roll
        # already ran for ("2029WB1") — so a re-opened round never
        # rolls twice.
        "leave_roll_done": None,
        # v0.9.0 (1/18): queued pop-ups for the server to deliver to
        # the owning player — [{team_id, title, message}]. Transient:
        # never saved (see save_career) and never broadcast (see
        # public_state). Assistant payment pop-ups and debt warnings.
        "pending_popups": [],
        "last_qual": None,         # v0.1: [{pos, driver, driver_id, team,
                                   #   team_id, cha, gap}] — gaps only, no times
        "last_race": None,         # v0.1: [{pos, driver, driver_id, team,
                                   #   team_id, cha, gap, gl, points}]
        "last_reg_change": None,   # {year, kind, changes: [{team, old, new}]}
        "next_reg_year": 2027,
        "next_reg_kind": "Minor",
        # v0.9.5 item 9: variable season length. season_length is
        # the current season's round count (fixed at season start);
        # next_season_length is the calendar vote's winner for next
        # season (None until the vote resolves). calendar_vote is
        # the live poll {year, options, votes, resolved,
        # result_delta, counts} — raw votes never reach clients
        # (see public_state's calendar_vote view).
        "season_length": 12,
        "next_season_length": None,
        "calendar_vote": None,
        # v1.0.0: lobby career setup — career type ("stock" /
        # "modified" / "custom"), career year (2026 preset; the
        # 2027 preset arrives in a later update), and whether the
        # calendar-length vote runs at all (Off = length locked
        # for the whole career, vote UI hidden entirely).
        "career_type": "stock",
        "career_year": 2026,
        "voting_on": True,
        # v0.9.7 item 4: cheats-menu bot-vote edits for the calendar
        # vote — team_id -> delta. An edited bot votes exactly that
        # delta when the vote opens; editing locks once the vote has
        # resolved and the edits clear at the season rollover.
        "cheat_bot_votes": {},
        # v0.9.5 item 3: the cheats-menu "Team Traits" toggle.
        # OFF (default): the game auto-changes 1-3 traits/aggression
        # levels per season rollover (traits stay editable in
        # cheats). ON: only the player changes traits.
        "team_traits_custom": False,
        # v0.9.5 item 4: supply-offer rejection cooldowns —
        # "offerer_id:target_id" -> rounds left before the offerer
        # may propose to that team again.
        "relation_cooldowns": {},
        # v0.9.5 item 6: winter-break approach state. wb_phase is
        # "approaches" (teams approach drivers) or "picking"
        # (drivers have accepted; teams rank their acceptances).
        # wb_acceptances maps team id -> accepted approach entries;
        # wb_picks maps team id -> {seat1: [driver ids ranked],
        # seat2: [...], tr: [...]}; wb_approach_paid maps team id
        # -> $M of approach cost already charged this round;
        # wb_meeting_paid (v0.9.6) maps team id -> $M of secret-
        # meeting setup costs charged this round (the bot-poach
        # ledger, mirroring wb_approach_paid);
        # wb_last_results is the just-resolved round's signings
        # for the winter card.
        "wb_phase": "approaches",
        "wb_acceptances": {},
        "wb_picks": {},
        "wb_approach_paid": {},
        "wb_meeting_paid": {},
        "wb_last_results": [],
        "created_at": None,
        "saved_at": None,
    }


def career_copy(career):
    return copy.deepcopy(career)
