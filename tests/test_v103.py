"""v1.0.3 deterministic tests (Matthew's 2026-12-31 batch)."""
import copy
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from f1 import game
from f1 import rules as rules_mod
from f1.data import GRID_2026
from f1.saves import SAVE_VERSION, migrate_save

HTML = (Path(__file__).parent.parent / "static" / "index.html").read_text()
SERVER = (Path(__file__).parent.parent / "server.py").read_text()


def career(**kw):
    return game.build_new_career("T", "Matthew", chart_on=True, **kw)


def team(c, name):
    return next(t for t in c["teams"] if t["name"] == name)


def driver(c, name):
    return next(d for d in c["drivers"] if d["name"] == name)


# 1. T&R boost reverted to +25%; Develop contribution keeps +20% -------------

def test_v103_tr_boost_back_to_25():
    assert rules_mod.TR_RESEARCH_BONUS == 0.25
    c = career()
    t = team(c, "Ferrari")
    # Ferrari starts with two T&R drivers: 1 + 0.25 x 2 = 1.50.
    assert len(game.team_tr_drivers(c, t)) == 2
    assert game.research_multiplier(c, t) == 1.5
    assert "+30% research" not in HTML
    assert "+25% research each" in HTML
    assert "(1 + 0.25 * trs" in HTML


def test_v103_develop_contrib_keeps_20pct():
    d = {"gp_starts": 0, "gp_wins": 0, "perf": 70}
    # Base 0.02 with no starts/wins/perf term, x1.2 = 0.024.
    assert abs(game.driver_dev_contrib(d) - 0.024) < 1e-9


# 2. Custom names: 242 total, exact order ends, 20 female --------------------

def test_v103_custom_names():
    queued, pool = GRID_2026["queued"], GRID_2026["pool"]
    assert len(queued) == 5 and len(pool) == 237
    assert [d["name"] for d in queued] == [
        "Matthew Taylor", "Nicholas Buccella", "Aiden Foster",
        "Liam Harris", "Max Turner"]
    assert pool[0]["name"] == "Diego Martinez"
    assert pool[-1]["name"] == "Kellan Viremont"
    assert sum(1 for d in queued + pool
               if d.get("gender") == "F") == 20
    names = [d["name"] for d in queued + pool]
    assert len(names) == len(set(names)) == 242
    c = career()
    waiting = [d for d in c["drivers"]
               if d["status"] in ("queued", "pool")]
    assert len(waiting) == 242
    assert sum(1 for d in waiting if d["gender"] == "F") == 20


# 3. Season cap 80 + old-save name-append migration --------------------------

def test_v103_season_cap_80():
    assert rules_mod.MAX_SEASONS == 80
    assert "of 80" in HTML
    assert "80 seasons" in SERVER
    assert SAVE_VERSION == 28


def test_v103_migration_appends_missing_names_idempotent():
    c = career()
    # Simulate a pre-v1.0.3 career: drop the newest pool names and
    # mark one appended-name driver as already retired/entered.
    drop = {d["name"] for d in GRID_2026["pool"][-40:]}
    c["drivers"] = [d for d in c["drivers"] if d["name"] not in drop]
    c["version"] = 27
    m = migrate_save(copy.deepcopy(c))
    names = [d["name"] for d in m["drivers"]]
    assert len(names) == len(set(names))          # no duplicates
    for name in drop:
        assert names.count(name) == 1              # appended once
    appended = [d for d in m["drivers"] if d["name"] in drop]
    assert all(d["status"] == "pool" for d in appended)
    # List order preserved among the appended names.
    order = [d["name"] for d in GRID_2026["pool"][-40:]]
    assert [d["name"] for d in appended] == order
    # Idempotent: migrating again appends nothing.
    m2 = migrate_save(copy.deepcopy(m))
    assert len(m2["drivers"]) == len(m["drivers"])
    assert m["version"] == 28


def test_v103_s4_save_migrates_cleanly():
    path = (Path(__file__).parent.parent / "saves"
            / "matthew-max-wugynr-s4-round2.json")
    raw = path.read_bytes()
    assert hashlib.md5(raw).hexdigest() == \
        "16ff4b9a266ea49f9d5fb7e7cafa600d"
    doc = json.loads(raw)
    m = migrate_save(copy.deepcopy(doc))
    names = [d["name"] for d in m["drivers"]]
    assert len(names) == len(set(names))
    for entry in GRID_2026["queued"] + GRID_2026["pool"]:
        assert entry["name"] in names
    assert m["version"] == 28
    assert hashlib.md5(path.read_bytes()).hexdigest() == \
        "16ff4b9a266ea49f9d5fb7e7cafa600d"      # file untouched


# 4. Supplier gradients 70/50 -> 95 -------------------------------------------

def test_v103_supplier_gradients():
    assert "const start = t.sup_stage === 2 ? 50 : 70;" in HTML
    assert "${sc} 95%" in HTML
    assert "${sc} 90%" not in HTML


# 5. Race History row gradient: plateau + stronger alpha ---------------------

def test_v103_race_history_gradient():
    assert 'RACE_HISTORY_MAX_ALPHA = "8b"' in HTML
    assert "${tint} 15%, ${tint} 85%" in HTML
    # Podium covers keep their own v1.0.2 gradient.
    assert 'PODIUM_MAX_ALPHA = "35"' in HTML
    assert "${tint} 35%" in HTML


# 6. Standings greyed in WB; R1 lineups update --------------------------------

def test_v103_standings_tab_greyed_in_winter_break():
    assert "function syncStandingsTab()" in HTML
    assert 'room.career.phase === "winter_break"' in HTML
    assert "btn.disabled = inBreak;" in HTML
    assert ".tab-group button:disabled" in HTML


def test_v103_r1_lineup_colours_after_winter_break():
    c = career()
    ferrari, haas = team(c, "Ferrari"), team(c, "Haas")
    ham = driver(c, "Lewis Hamilton")
    assert ham["standings_team_id"] == ferrari["id"]
    # Hamilton moves Ferrari -> Haas during the break (swap seats
    # with a Haas driver so every seat stays filled).
    haas_d1 = game.get_driver(c, haas["driver1_id"])
    ferrari["driver1_id"], haas["driver1_id"] = \
        haas["driver1_id"], ferrari["driver1_id"]
    ham["team_id"], haas_d1["team_id"] = haas["id"], ferrari["id"]
    # Frozen frame: still Ferrari colours until the break ends.
    assert ham["standings_team_id"] == ferrari["id"]
    c["phase"] = "winter_break"
    c["wb_done"] = True
    ok, why = game.start_next_season(c, rng=random.Random(7))
    assert ok, why
    assert c["phase"] == "round" and c["round"] == 1
    # Round 1 dashboard: official new-season lineups.
    assert ham["standings_team_id"] == haas["id"]
    assert haas_d1["standings_team_id"] == ferrari["id"]
    # Every main-seat driver carries their own team's colours.
    for t in c["teams"]:
        for slot in ("driver1_id", "driver2_id"):
            d = game.get_driver(c, t[slot])
            assert d["standings_team_id"] == t["id"]


def test_v103_version_strings():
    assert '"version": "v1.0.3"' in SERVER
    assert "v1.0.3</title>" in HTML
