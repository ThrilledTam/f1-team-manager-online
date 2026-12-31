"""v1.0.0 deterministic tests (Matthew's 12 items + sparkles +
2026-12-21 junior-cost and junior-lock clarifications)."""
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from f1 import game
from f1.data import GRID_2026, STORED_TEAMS_2026
from f1.models import CUSTOM_COLOURS
from f1.rules import PERF_MAX, REG_ADAPT_COST_PER_POINT, add_perf_gain
from f1.saves import SAVE_VERSION, migrate_save

HTML = (Path(__file__).parent.parent / "static" / "index.html").read_text()


def career(**kw):
    kw.setdefault("season_length", 16)
    return game.build_new_career("T", "Matthew", chart_on=True, **kw)


def team(c, name):
    return next(t for t in c["teams"] if t["name"] == name)


def driver(c, name):
    return next(d for d in c["drivers"] if d["name"] == name)


def parent_junior(c):
    rb = team(c, "Red Bull")
    return rb, game.junior_team_of(c, rb)


# --- item 10: perf 500 + adaptation 0.5 -----------------------------------
def test_perf_max_500_and_adapt_cost():
    assert PERF_MAX == 500.0
    assert REG_ADAPT_COST_PER_POINT == 0.5
    # headroom (500-perf)/500: at perf 400 there is still headroom
    assert add_perf_gain(400.0, 10.0) > 0  # headroom remains at 400
    assert add_perf_gain(500.0, 10.0) == 0


# --- item 9: colour luminance floor ----------------------------------------
def _lum(hexcol):
    h = hexcol.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    rgb = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
           for v in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def test_preset_colours_above_luminance_floor():
    # v1.0.1: Matthew reverted the brightened colours to
    # pre-v1.0.0 (too far from the true colours), keeping only
    # Ford / Hispano-Suiza / Bugatti. The luminance floor no
    # longer applies; the exact table is asserted in
    # tests/test_v101.py. Ford stays vivid blue.
    ford = next(t for t in STORED_TEAMS_2026 if t["name"] == "Ford")
    assert ford["colour"] == "#0057FF"  # vivid blue


# --- item 6: research gross/net --------------------------------------------
def test_research_gross_and_net():
    c = career()
    rb, _ = parent_junior(c)
    rb["money"] = 50.0
    # 2 fit T&R at Red Bull -> x1.50 multiplier (v1.0.3)
    ok, _ = game.do_research(c, rb["id"], "perf", 4.0)
    assert ok
    assert rb["perf_res_gross"] == 4.0
    assert rb["perf_res"] == 6.0  # net includes T&R multiplier
    ok, _ = game.do_research(c, rb["id"], "reliability", 1.5)
    assert ok
    assert rb["reli_res_gross"] == 1.5
    # cross-subtraction moved the net pools, gross untouched
    assert rb["perf_res"] < 6.0
    assert rb["perf_res_gross"] == 4.0


# --- item 1 + cost clarification --------------------------------------------
def test_junior_swap_costs_fee_only_and_locks():
    c = career()
    rb, jr = parent_junior(c)
    lindblad = driver(c, "Arvid Lindblad")  # junior seat 2
    lawson = driver(c, "Liam Lawson")       # junior seat 1
    rb_money, jr_money = rb["money"], jr["money"]
    ok, msg = game.junior_lineup_action(
        c, rb["id"], lindblad["id"], "junior", "seat", 1, "swap")
    assert ok, msg
    assert rb["money"] == rb_money - 0.5
    assert jr["money"] == jr_money + 0.5
    assert jr["driver1_id"] == lindblad["id"]
    assert jr["driver2_id"] == lawson["id"]
    # lock: both drivers locked for the season
    assert game.junior_lock_active(c, lindblad)
    assert game.junior_lock_active(c, lawson)
    # junior cannot drop them
    ok, why = game.release_driver(c, jr["id"], lindblad["id"])
    assert not ok and "locked" in why
    # parent can still move them
    ok, msg = game.junior_lineup_action(
        c, rb["id"], lawson["id"], "junior", "seat", 1, "swap")
    assert ok, msg
    assert jr["driver1_id"] == lawson["id"]


def test_junior_lock_clears_at_rollover():
    c = career()
    rb, jr = parent_junior(c)
    lindblad = driver(c, "Arvid Lindblad")
    ok, _ = game.junior_lineup_action(
        c, rb["id"], lindblad["id"], "junior", "seat", 1, "swap")
    assert ok and game.junior_lock_active(c, lindblad)
    game.end_of_season(c, rng=random.Random(3))
    assert not game.junior_lock_active(c, lindblad)
    assert lindblad.get("junior_lock_year") is None


def test_junior_replace_pays_break_cost_plus_fee():
    c = career()
    rb, jr = parent_junior(c)
    rb["money"] = 50.0
    mag = driver(c, "Kevin Magnussen")    # free agent
    lawson = driver(c, "Liam Lawson")     # junior seat 1 occupant
    fee = game.break_fee_for_driver(c, lawson)
    rb_money, jr_money = rb["money"], jr["money"]
    ok, msg = game.junior_lineup_action(
        c, rb["id"], mag["id"], "junior", "seat", 1, "replace")
    assert ok, msg
    assert rb["money"] == round(rb_money - 0.5 - fee, 2)
    assert jr["money"] == jr_money + 0.5  # junior does NOT pay break cost
    assert lawson["status"] == "free"
    assert jr["driver1_id"] == mag["id"]


def test_junior_release_pays_break_cost_plus_fee():
    c = career()
    rb, jr = parent_junior(c)
    rb["money"] = 50.0
    lindblad = driver(c, "Arvid Lindblad")
    fee = game.break_fee_for_driver(c, lindblad)
    rb_money, jr_money = rb["money"], jr["money"]
    ok, msg = game.junior_lineup_action(
        c, rb["id"], lindblad["id"], "junior", "release")
    assert ok, msg
    assert rb["money"] == round(rb_money - 0.5 - fee, 2)
    assert jr["money"] == jr_money + 0.5
    assert lindblad["status"] == "free"


def test_junior_cross_team_swap_and_demote_fee_only():
    c = career()
    rb, jr = parent_junior(c)
    rb["money"] = 50.0
    hadjar = driver(c, "Isack Hadjar")    # parent seat 2
    lawson = driver(c, "Liam Lawson")     # junior seat 1
    rb_money = rb["money"]
    # demote parent -> junior by swap (cross-team)
    ok, msg = game.junior_lineup_action(
        c, rb["id"], hadjar["id"], "junior", "seat", 1, "swap")
    assert ok, msg
    assert rb["money"] == rb_money - 0.5
    assert jr["driver1_id"] == hadjar["id"]
    assert rb["driver2_id"] == lawson["id"]
    # demoted into the junior team: locked (Matthew 2026-12-21);
    # the driver swapped up to the parent is not locked.
    assert game.junior_lock_active(c, hadjar)
    assert not game.junior_lock_active(c, lawson)


def test_human_junior_cannot_refuse():
    c = career()
    rb, jr = parent_junior(c)
    rb["money"] = 50.0
    game.choose_team(c, jr["id"], "p-human-junior")
    mag = driver(c, "Kevin Magnussen")
    ok, msg = game.junior_lineup_action(
        c, rb["id"], mag["id"], "junior", "tr", None, "add")
    assert ok, msg  # no consent asked


# --- item 4: grid edit Stock->Modified --------------------------------------
def _full_edit(c):
    edits = []
    for t in c["teams"]:
        edits.append({
            "team_id": t["id"],
            "seat1": t["driver1_id"], "seat2": t["driver2_id"],
            "tr": [d["id"] for d in game.team_tr_drivers(c, t)],
            "academy": [d["id"] for d in game.team_academy_drivers(c, t)],
            "contracts": {},
        })
    return edits


def test_grid_edit_no_change_stays_stock():
    c = career()
    ok, msg = game.apply_grid_edit(c, _full_edit(c))
    assert ok, msg
    assert c["career_type"] == "stock"


def test_grid_edit_change_flips_modified_and_back():
    c = career()
    edits = _full_edit(c)
    rb_edit = next(e for e in edits
                   if e["team_id"] == team(c, "Red Bull")["id"])
    mag = driver(c, "Kevin Magnussen")
    rb_edit["seat2"] = mag["id"]
    # added driver needs contract length
    ok, why = game.apply_grid_edit(c, edits)
    assert not ok and "contract" in why.lower()
    rb_edit["contracts"] = {mag["id"]: {"contract_left": 2}}
    ok, msg = game.apply_grid_edit(c, edits)
    assert ok, msg
    assert c["career_type"] == "modified"
    # revert exactly -> Stock again
    c2 = career()
    ok, _ = game.apply_grid_edit(c, _full_edit(c2)
                                if False else _stock_edit_for(c))
    assert ok
    assert c["career_type"] == "stock"


def _stock_edit_for(c):
    stock = career()
    by_name = {t["name"]: t for t in stock["teams"]}
    edits = []
    for t in c["teams"]:
        st = by_name[t["name"]]
        def did(name):
            return driver(c, name)["id"]
        edits.append({
            "team_id": t["id"],
            "seat1": did(driver(stock, _name_of(stock, st["driver1_id"]))["name"]),
            "seat2": did(driver(stock, _name_of(stock, st["driver2_id"]))["name"]),
            "tr": [did(d["name"]) for d in game.team_tr_drivers(stock, st)],
            "academy": [did(d["name"])
                        for d in game.team_academy_drivers(stock, st)],
            "contracts": {
                did(d["name"]): {"contract_left": d["contract_left"]}
                for d in game.team_drivers(stock, st)
                + game.team_tr_drivers(stock, st)},
        })
    return edits


def _name_of(c, did):
    return game.get_driver(c, did)["name"]


# --- item 4: Custom grid -----------------------------------------------------
def _custom_payload(c, n=8):
    pool = [d for d in c["drivers"] if d["status"] in ("free", "f2")]
    teams = []
    names = ["McLaren", "Mercedes", "Red Bull", "Ferrari", "Williams",
             "Racing Bulls", "Aston Martin", "Haas", "Audi", "Alpine",
             "Cadillac", "Ford"]
    for i in range(n):
        d1, d2 = pool[2 * i], pool[2 * i + 1]
        teams.append({
            "name": names[i], "colour": "#4361EE", "perf": 150,
            "rel": 0.9, "money": 6.0,
            "seat1": d1["id"], "seat2": d2["id"], "tr": [], "academy": [],
            "contracts": {d1["id"]: {"contract_left": 2},
                          d2["id"]: {"contract_left": 2}},
            "supplier_name": None, "sup_stage": 0,
        })
    return teams


def test_custom_grid_validation_and_build():
    c = game.build_custom_career("C", "Matthew", season_length=16)
    assert c["teams"] == []
    # too few teams
    ok, why = game.apply_custom_grid(c, _custom_payload(c, 7))
    assert not ok
    # duplicate driver
    payload = _custom_payload(c, 8)
    payload[1]["seat1"] = payload[0]["seat1"]
    ok, why = game.apply_custom_grid(c, payload)
    assert not ok
    # supply chain: A supplies B, B supplies C
    payload = _custom_payload(c, 8)
    payload[1]["supplier_name"] = payload[0]["name"]
    payload[1]["sup_stage"] = 1
    payload[2]["supplier_name"] = payload[1]["name"]
    payload[2]["sup_stage"] = 1
    ok, why = game.apply_custom_grid(c, payload)
    assert not ok
    # valid grid with one junior relation
    payload = _custom_payload(c, 8)
    payload[5]["supplier_name"] = payload[2]["name"]  # RB -> Racing Bulls
    payload[5]["sup_stage"] = 2
    ok, msg = game.apply_custom_grid(c, payload)
    assert ok, msg
    assert len(c["teams"]) == 8
    assert c["career_type"] == "custom"
    for t in c["teams"]:
        assert t["driver1_id"] and t["driver2_id"]


# --- item 12: traits ----------------------------------------------------------
def test_traits_primary_exactly_one_and_cheats_edit():
    c = career()
    for t in c["teams"]:
        bt = game.valid_bot_traits(t.get("bot_traits"))
        assert bt is not None
        assert bt["primary"] in ("invest", "save", "balanced")
        assert 1 <= bt["primary_level"] <= 5
    rb = team(c, "Red Bull")
    ok, _ = game.cheat_set_traits(c, rb["id"], {
        "primary": "save", "primary_level": 5,
        "aux": {"supply": 3, "full_house": 4}})
    assert ok
    assert rb["bot_traits"]["primary"] == "save"
    ok, _ = game.cheat_set_traits(c, rb["id"], {
        "primary": "nonsense", "primary_level": 5, "aux": {}})
    assert not ok


def test_trait_distribution_shape():
    rng = random.Random(42)
    levels = [game.random_bot_traits(rng)["primary_level"]
              for _ in range(2000)]
    from collections import Counter
    counts = Counter(levels)
    assert counts[2] + counts[3] > counts[4] + counts[5]
    assert counts[5] < counts[4] < counts[3]


def _sim(primary, level, seasons):
    c = career()
    t = team(c, "Red Bull")
    t["money"] = 30.0
    t["perf"] = 200.0
    t["bot_traits"] = {"primary": primary, "primary_level": level,
                       "aux": {"supply": 0, "full_house": 0}}
    rng = random.Random(7)
    for yr in range(2026, 2026 + seasons):
        c["year"] = yr
        c["next_reg_year"] = yr + 1
        c["next_reg_kind"] = "Major" if (yr + 1) % 4 == 2 else "Minor"
        for r in range(1, 17):
            c["round"] = r
            c["phase"] = "round"
            t["money"] = round(t["money"] + 2.0, 2)
            game.ai_act(c, t, rng=rng)
    return t


def test_saving_bot_banks_for_major_reg():
    saver = _sim("save", 5, seasons=4)      # arrives at 2030 Major
    balanced = _sim("balanced", 3, seasons=4)
    major_bill = saver["perf"] * REG_ADAPT_COST_PER_POINT
    # saver can adapt a substantial share of the whole car outright
    assert saver["money"] >= 0.6 * major_bill
    assert saver["money"] > 2 * balanced["money"]


def test_aggressive_bot_out_develops_balanced():
    agg = _sim("invest", 5, seasons=1)
    bal = _sim("balanced", 3, seasons=1)
    assert agg["perf"] > bal["perf"] + 15


# --- voting off ----------------------------------------------------------------
def test_voting_off_locks_calendar():
    c = career(voting_on=False)
    assert game.open_calendar_vote(c, rng=random.Random(1)) is None
    ok, _ = game.cast_calendar_vote(c, team(c, "Red Bull")["id"], 0)
    assert not ok
    ok, _ = game.cheat_set_bot_vote(c, team(c, "Red Bull")["id"], 0)
    assert not ok
    assert game.season_length(c) == 16


# --- notices latest 5 ------------------------------------------------------------
def test_notices_latest_five():
    c = career()
    rb = team(c, "Red Bull")
    for i in range(9):
        game.add_team_notice(c, rb["id"], f"notice {i}")
    mine = [n for n in c["team_notices"] if n["team_id"] == rb["id"]]
    assert len(mine) == 5
    assert mine[-1]["text"] == "notice 8"


# --- migration + S4 ---------------------------------------------------------------
def test_save_version_and_s4_migration():
    assert SAVE_VERSION == 28
    path = (Path(__file__).parent.parent / "saves"
            / "matthew-max-wugynr-s4-round2.json")
    raw = path.read_bytes()
    before = hashlib.md5(raw).hexdigest()
    doc = json.loads(raw)
    migrated = migrate_save(doc)
    assert migrated["version"] == 28
    assert migrated["year"] == 2029 and migrated["round"] == 2
    assert migrated["career_type"] == "modified"
    assert migrated["voting_on"] is True
    ford = next(t for t in migrated["stored_teams"]
                if t["name"] == "Ford")
    assert ford["colour"] == "#0057FF"
    for t in migrated["teams"]:
        assert game.valid_bot_traits(t.get("bot_traits")) is not None
        assert t["perf"] <= 500
    # idempotent traits on re-migration
    again = migrate_save(json.loads(json.dumps(migrated)))
    assert ([t["bot_traits"] for t in again["teams"]]
            == [t["bot_traits"] for t in migrated["teams"]])
    assert hashlib.md5(path.read_bytes()).hexdigest() == before


# --- markup: tuning line, WB popup/page, history, cheats folders, menu ----------
def test_markup_v100():
    assert "Create Room" in HTML and "Join Room" in HTML
    assert "2027 (coming later)" in HTML
    assert 'id="wb-popup"' in HTML
    assert 'id="wb-ordering-page"' in HTML
    assert "Phase 2 — ordering" in HTML
    assert "Driver Transfers" in HTML
    assert "cheat-folder" in HTML
    assert "tuning-btn" in HTML
    assert "Gross" in HTML
    assert "prefers-reduced-motion" in HTML
    assert "sparkle" in HTML.lower()
    # no player colour picker
    assert "home-colours" not in HTML


def test_tuning_mapping_markup():
    # leftmost = max favour standings Driver 1; internal sign maps
    # by which seat the left driver holds.
    assert "leftIsSeat1" in HTML
    assert "const value = leftIsSeat1 ? favourLeft : -favourLeft" in HTML


# --- ws dispatch through real websocket ---------------------------------------
def _recv_until(ws, want, limit=60, check=None):
    for _ in range(limit):
        m = ws.receive_json()
        if m.get("type") == want and (check is None or check(m)):
            return m
    raise AssertionError(f"never got {want}")


def test_ws_ready_gating_and_reset():
    from fastapi.testclient import TestClient
    from server import app
    client = TestClient(app)
    with client.websocket_connect("/ws") as host:
        host.send_json({"type": "create_room", "nickname": "Matthew"})
        joined = _recv_until(host, "joined")
        code = joined["code"]
        career_state = joined["room"]["career"]
        assert career_state["career_type"] == "stock"
        assert career_state["voting_on"] is True
        team_id = career_state["teams"][2]["id"]  # Red Bull
        # cannot ready without a team
        host.send_json({"type": "set_ready", "ready": True})
        err = _recv_until(host, "error")
        assert "team" in err["message"].lower()
        host.send_json({"type": "choose_team", "team_id": team_id})
        _recv_until(host, "room_state",
                    check=lambda m: any(
                        t["id"] == team_id and t.get("owner_player_id")
                        for t in m["room"]["career"]["teams"]))
        # host cannot start until ready (no override)
        host.send_json({"type": "start_career"})
        err = _recv_until(host, "error")
        assert "ready" in err["message"].lower()
        host.send_json({"type": "set_ready", "ready": True})
        state = _recv_until(host, "room_state", check=lambda m: any(
            p.get("ready") for p in m["room"]["players"]))
        # setup change resets ready
        host.send_json({"type": "setup_career", "season_length": 12,
                        "voting_on": False, "career_type": "stock"})
        state = _recv_until(host, "room_state", check=lambda m:
                            m["room"]["career"]["voting_on"] is False)
        assert not any(p.get("ready") for p in state["room"]["players"])
        host.send_json({"type": "set_ready", "ready": True})
        _recv_until(host, "room_state", check=lambda m: any(
            p.get("ready") for p in m["room"]["players"]))
        host.send_json({"type": "start_career"})
        state = _recv_until(host, "room_state",
                            check=lambda m: m["room"]["started"] is True)
        assert state["room"]["started"] is True
        # research split + tuning through dispatch
        host.send_json({"type": "research", "priority": "perf",
                        "amount": 1.0})
        host.send_json({"type": "research", "priority": "reliability",
                        "amount": 0.5})
        host.send_json({"type": "tuning", "value": 2})
        state = _recv_until(host, "room_state", check=lambda m: any(
            t["id"] == team_id and t.get("tuning") == 2
            for t in m["room"]["career"]["teams"]))
        # junior forced move through dispatch (Red Bull -> Racing Bulls)
        drivers = state["room"]["career"]["drivers"]
        lindblad = next(d for d in drivers
                        if d["name"] == "Arvid Lindblad")
        host.send_json({"type": "junior_lineup",
                        "driver_id": lindblad["id"],
                        "target_team": "junior", "target_kind": "seat",
                        "target_seat": 1, "mode": "swap"})
        state = _recv_until(host, "room_state", check=lambda m: any(
            t["name"] == "Racing Bulls"
            and t["driver1_id"] == lindblad["id"]
            for t in m["room"]["career"]["teams"]))


def test_ws_custom_grid_build_and_start():
    from fastapi.testclient import TestClient
    from server import app
    client = TestClient(app)
    with client.websocket_connect("/ws") as host:
        host.send_json({"type": "create_room", "nickname": "Matthew"})
        _recv_until(host, "joined")
        host.send_json({"type": "setup_career", "career_type": "custom",
                        "season_length": 16, "voting_on": True})
        state = _recv_until(host, "room_state", check=lambda m:
                            m["room"]["career"]["career_type"] == "custom")
        c = state["room"]["career"]
        assert c["teams"] == []
        # build payload from the public driver pool
        fake = {"drivers": c["drivers"]}
        payload = _custom_payload(fake, 8)
        host.send_json({"type": "custom_grid", "teams": payload})
        state = _recv_until(host, "room_state", check=lambda m:
                            len(m["room"]["career"]["teams"]) == 8)
        team_id = state["room"]["career"]["teams"][0]["id"]
        host.send_json({"type": "choose_team", "team_id": team_id})
        host.send_json({"type": "set_ready", "ready": True})
        _recv_until(host, "room_state", check=lambda m: any(
            p.get("ready") for p in m["room"]["players"]))
        host.send_json({"type": "start_career"})
        state = _recv_until(host, "room_state",
                            check=lambda m: m["room"]["started"] is True)
        assert len(state["room"]["career"]["teams"]) == 8


def test_demoted_driver_locked_in_junior():
    c = career()
    rb, jr = parent_junior(c)
    rb["money"] = 50.0
    hadjar = driver(c, "Isack Hadjar")  # parent seat 2
    ok, msg = game.junior_lineup_action(
        c, rb["id"], hadjar["id"], "junior", "seat", 1, "swap")
    assert ok, msg
    assert jr["driver1_id"] == hadjar["id"]
    assert game.junior_lock_active(c, hadjar)
    # junior cannot drop the demoted driver
    ok, why = game.release_driver(c, jr["id"], hadjar["id"])
    assert not ok and "locked" in why
    # parent can still move them back up
    ok, msg = game.junior_lineup_action(
        c, rb["id"], hadjar["id"], "parent", "seat", 2, "swap")
    assert ok, msg
    assert rb["driver2_id"] == hadjar["id"]
