"""v1.0.2 deterministic tests (Matthew's 2026-12-30 batch)."""
import copy
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from f1 import game
from f1 import rules as rules_mod
from f1.data import GRID_2026, STORED_TEAMS_2026
from f1.saves import SAVE_VERSION, migrate_save

HTML = (Path(__file__).parent.parent / "static" / "index.html").read_text()
SERVER = (Path(__file__).parent.parent / "server.py").read_text()


def career(**kw):
    return game.build_new_career("T", "Matthew", chart_on=True, **kw)


def team(c, name):
    return next(t for t in c["teams"] + (c.get("stored_teams") or [])
                if t["name"] == name)


def driver(c, name):
    return next(d for d in c["drivers"] if d["name"] == name)


# 0. EPSCI removed -----------------------------------------------------------

def test_v102_epsci_gone():
    assert "epsci" not in rules_mod.finance_estimates(1)
    c = career()
    fin = game.finances_view(c, c["teams"][0])
    assert "epsci" not in fin
    assert fin["prize_projected"] == rules_mod.prize_money_for_pos(
        fin["constructor_pos"])
    assert "EPSCI, yearly" not in HTML
    assert "f.epsci" not in HTML


# 1. Back button / leave_room ------------------------------------------------

def test_v102_leave_room_dispatch_and_client():
    assert 'mtype == "leave_room"' in SERVER
    assert '"type": "left_room"' in SERVER
    assert 'id="btn-leave-room"' in HTML
    assert 'send({type:"leave_room"})' in HTML
    assert 'm.type === "left_room"' in HTML


def test_v102_leave_room_websocket():
    """Real dispatch: host backs out of the lobby; team freed, host
    passes to the next player in line."""
    from fastapi.testclient import TestClient
    from server import app

    client = TestClient(app)

    def recv_until(ws, want, limit=40, check=None):
        for _ in range(limit):
            m = ws.receive_json()
            if m.get("type") == want and (check is None or check(m)):
                return m
        raise AssertionError(f"never got {want}")

    with client.websocket_connect("/ws") as host_ws:
        host_ws.send_json({"type": "create_room", "nickname": "Host"})
        joined = recv_until(host_ws, "joined")
        code = joined["code"]
        team_id = joined["room"]["career"]["teams"][0]["id"]
        host_ws.send_json({"type": "choose_team", "team_id": team_id})
        recv_until(host_ws, "room_state", check=lambda m: any(
            t["id"] == team_id and t.get("owner_player_id")
            for t in m["room"]["career"]["teams"]))
        with client.websocket_connect("/ws") as guest_ws:
            guest_ws.send_json({"type": "join_room", "code": code,
                                "nickname": "Guest"})
            g_joined = recv_until(guest_ws, "joined")
            guest_id = g_joined["player_id"]
            host_ws.send_json({"type": "leave_room"})
            recv_until(host_ws, "left_room")
            state = recv_until(
                guest_ws, "room_state",
                check=lambda m: m["room"]["host_id"] == guest_id)
            assert [p["nickname"] for p in state["room"]["players"]] == ["Guest"]
            assert all(not t.get("owner_player_id")
                       for t in state["room"]["career"]["teams"])


# 2. Default 18 + bot vote ---------------------------------------------------

def test_v102_default_season_18_and_bot_vote():
    c = career()
    assert c["season_length"] == 18
    assert 'value="18"' in HTML
    # Bots vote toward 18: from 12 rounds the modal vote is +2.
    c12 = career(season_length=12)
    rng = random.Random(7)
    votes = [game.bot_calendar_vote(c12, c12["teams"][0], rng)
             for _ in range(400)]
    assert votes.count(2) > votes.count(-2)
    assert sum(votes) / len(votes) > 0.5


# 3. Swap fee ----------------------------------------------------------------

def test_v102_swap_fee_main_tr():
    c = career()
    t = team(c, "McLaren")
    tr = game.team_tr_drivers(c, t)[0]
    money = t["money"]
    ok, why = game.swap_main_tr(c, t["id"], 1, tr["id"])
    assert ok, why
    assert abs(t["money"] - (money - 0.25)) < 1e-9
    assert "swap fee" in why


def test_v102_swap_fee_junior_forced():
    c = career()
    parent = team(c, "Red Bull")
    junior = game.junior_team_of(c, parent)
    assert junior is not None
    jtr = game.team_tr_drivers(c, junior)
    if not jtr:
        # give the junior a T&R driver from free agency
        fa = next(d for d in c["drivers"] if d["status"] == "free")
        fa["status"] = "tr"
        fa["team_id"] = junior["id"]
        fa["contract_left"] = 2
        jtr = [fa]
    parent["money"] = 50.0
    junior_money = junior["money"]
    ok, why = game.junior_lineup_action(
        c, parent["id"], jtr[0]["id"], "junior", "seat", 1, mode="swap")
    assert ok, why
    # $0.5M force fee to junior + $0.25M swap fee paid by parent.
    assert abs(parent["money"] - (50.0 - 0.75)) < 1e-9
    assert abs(junior["money"] - (junior_money + 0.5)) < 1e-9
    assert "swap fee" in why


# 4. Bot drop/rehire memory --------------------------------------------------

def test_v102_bot_rehire_memory():
    c = career()
    t = team(c, "Cadillac")
    d = driver(c, "Logan Sargeant")
    game.record_bot_drop(c, t, d)
    assert game.bot_rehire_blocked(c, t, d)
    # Rep higher than at drop -> eligible again.
    d2 = dict(d, rep=d["rep"] + 0.5)
    assert not game.bot_rehire_blocked(c, t, d2)
    # Two seasons later -> eligible.
    c["year"] += 2
    assert not game.bot_rehire_blocked(c, t, d)
    c["year"] -= 2
    # Filter keeps others, falls back when nobody else.
    other = driver(c, "Jack Doohan")
    assert game._filter_rehire_blocked(c, t, [d, other]) == [other]
    assert game._filter_rehire_blocked(c, t, [d]) == [d]
    # Memory never reaches clients.
    state = game.public_state(c, True)
    assert all("bot_dropped" not in x for x in state["teams"])


# 5. Cheats rep --------------------------------------------------------------

def test_v102_cheat_rep():
    c = career()
    d = driver(c, "Lando Norris")
    ok, why = game.cheat_set_rep(c, d["id"], 4.9)
    assert ok and d["rep"] == 4.9
    ok, why = game.cheat_set_rep(c, d["id"], 99)
    assert ok and d["rep"] == 5.0
    rows = game.cheat_state(c)["drivers"]
    assert any(r["id"] == d["id"] and r["rep"] == 5.0 for r in rows)
    assert "cheat-rep" in HTML and "data-cheat-rep-apply" in HTML
    assert 'game.cheat_set_rep(' in SERVER


# 6/8/9/10. Client items ------------------------------------------------------

def test_v102_client_items():
    assert "data-media-expand" in HTML
    assert "mediaExpanded" in HTML
    assert "teamCardBackground" in HTML
    assert "start = t.sup_stage === 2 ? 50 : 70" in HTML  # v1.0.3
    assert '${sc} 95%' in HTML  # v1.0.3
    assert 'PODIUM_MAX_ALPHA = "35"' in HTML
    assert "${tint} 35%" in HTML
    # Market fluff trimmed.
    assert "no upfront cost. If a seat is occupied" not in HTML
    assert "Signing is free." in HTML


# 7. Development boost -------------------------------------------------------

def test_v102_dev_boost():
    c = career()
    ham = driver(c, "Lewis Hamilton")
    # x1.2 of the old formula.
    starts, wins = ham["gp_starts"], ham["gp_wins"]
    old = (0.02 + 0.02 * (starts / (starts + 100.0))
           + 0.02 * (wins / (wins + 10.0))
           + 0.02 * max(0.0, min(1.0, (ham["perf"] - 70.0) / 30.0)))
    assert abs(game.driver_dev_contrib(ham) - 1.2 * old) < 1e-12
    assert rules_mod.TR_RESEARCH_BONUS == 0.25  # v1.0.3 revert
    t = team(c, "Racing Bulls")  # no T&R at start
    assert game.research_multiplier(c, t) == 1.0


# 11. Standings frozen frame -------------------------------------------------

def test_v102_standings_frozen_frame():
    c = career()
    d = driver(c, "Fernando Alonso")
    aston = team(c, "Aston Martin")
    assert d["standings_team_id"] == aston["id"]
    # Dropped, signed as T&R elsewhere: colours stay Aston's.
    d["status"] = "tr"
    d["team_id"] = team(c, "Ferrari")["id"]
    d["last_team_id"] = aston["id"]
    assert d["standings_team_id"] == aston["id"]
    assert "d.standings_team_id" in HTML
    assert "const nameColour = tm ? tm.colour : null" in HTML


# 12. FIA Announcements ------------------------------------------------------

def test_v102_fia_announcements():
    c = career()
    game.add_announcement(c, "Test announcement.", kind="news")
    ann = c["fia_announcements"][-1]
    assert ann["round"] == c["round"] and ann["label"] == "Round 1"
    assert 'id="fia-card"' in HTML
    assert "Calendar vote</h2>" not in HTML  # old section gone
    assert "data-fia-view-all" in HTML
    assert "View All" in HTML
    # Vote result announces.
    c["round"] = game.vote_open_round(c)
    game.open_calendar_vote(c, rng=random.Random(1))
    c["round"] = game.reg_open_round(c)
    game.resolve_calendar_vote(c)
    assert any(a["kind"] == "calendar_vote"
               for a in c["fia_announcements"])


# 13/14. Racing Point + custom names -----------------------------------------

def test_v102_racing_point_and_names():
    rp = [t for t in STORED_TEAMS_2026 if t["name"] == "Racing Point"]
    assert rp and rp[0]["colour"] == "#F596C8" and rp[0]["c_wins"] == 0
    c = career()
    assert team(c, "Racing Point")["colour"] == "#F596C8"
    assert [d["name"] for d in GRID_2026["queued"]] == [
        "Matthew Taylor", "Nicholas Buccella", "Aiden Foster",
        "Liam Harris", "Max Turner"]
    pool = GRID_2026["pool"]
    assert len(pool) == 237  # v1.0.3 list
    assert pool[0]["name"] == "Diego Martinez"
    assert pool[-1]["name"] == "Kellan Viremont"  # v1.0.3
    assert sum(1 for d in pool if d.get("gender") == "F") == 20  # v1.0.3
    female = [d for d in c["drivers"]
              if d["status"] == "pool" and d["gender"] == "F"]
    assert len(female) == 20  # v1.0.3


# 15. Grid-edit contract row nit ---------------------------------------------

def test_v102_grid_seat_change_refresh():
    assert '"lineup-seat1"' in HTML and '"lineup-seat2"' in HTML


# Save v27 + S4 migration ----------------------------------------------------

def test_v102_save_v27_and_s4():
    assert SAVE_VERSION == 28  # v1.0.3
    path = (Path(__file__).parent.parent / "saves"
            / "matthew-max-wugynr-s4-round2.json")
    raw = path.read_bytes()
    doc = migrate_save(json.loads(raw))
    assert doc["version"] == 28  # v1.0.3
    assert doc["fia_announcements"] == []
    assert all("bot_dropped" in t for t in doc["teams"])
    assert all("standings_team_id" in d for d in doc["drivers"])
    assert any(t["name"] == "Racing Point"
               for t in doc["stored_teams"])
    # Idempotent + file untouched.
    doc2 = migrate_save(copy.deepcopy(doc))
    assert doc2["version"] == 28  # v1.0.3
    assert hashlib.md5(path.read_bytes()).hexdigest() == \
        hashlib.md5(raw).hexdigest()
