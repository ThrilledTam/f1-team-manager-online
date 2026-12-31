"""v1.0.1 deterministic tests (Matthew's v1.0.0 playtest fix batch)."""
import copy
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from f1 import game
from f1.data import GRID_2026, STORED_TEAMS_2026
from f1.models import CUSTOM_COLOURS
from f1.saves import SAVE_VERSION, migrate_save

HTML = (Path(__file__).parent.parent / "static" / "index.html").read_text()


def career(**kw):
    kw.setdefault("season_length", 16)
    return game.build_new_career("T", "Matthew", chart_on=True, **kw)


def team(c, name):
    return next(t for t in c["teams"] + (c.get("stored_teams") or [])
                if t["name"] == name)


def driver(c, name):
    return next(d for d in c["drivers"] if d["name"] == name)


def full_grid_edits(c):
    edits = []
    for t in c["teams"]:
        tr = [d["id"] for d in game.team_tr_drivers(c, t)]
        academy = [d["id"] for d in game.team_academy_drivers(c, t)]
        contracts = {}
        for did in [t["driver1_id"], t["driver2_id"]] + tr:
            d = game.get_driver(c, did)
            contracts[did] = {"salary": d["salary"],
                              "contract_left": d["contract_left"] or 2}
        edits.append({"team_id": t["id"], "seat1": t["driver1_id"],
                      "seat2": t["driver2_id"], "tr": tr,
                      "academy": academy, "contracts": contracts})
    return edits


# --- 1: main menu has no Continue section ---------------------------------
def test_main_menu_no_continue_section():
    assert 'id="home-continue"' not in HTML
    assert "Continue a saved career" not in HTML.replace(
        'no "Continue a saved career"', "")
    assert "home-saves-list" not in HTML
    assert "import-file-home" not in HTML
    assert "refreshHomeSaves" not in HTML
    # the 3 large buttons + lobby import remain
    assert "Create Room" in HTML and "Join Room" in HTML
    assert "Settings" in HTML
    assert 'id="btn-import"' in HTML


# --- 7: colour revert table ------------------------------------------------
def test_colour_revert_table():
    grid = {t["name"]: t["colour"] for t in GRID_2026["teams"]}
    assert grid["Red Bull"] == "#145984"          # reverted
    stored = {t["name"]: t["colour"] for t in STORED_TEAMS_2026}
    assert stored["Alfa Romeo"] == "#9B0000"      # reverted
    assert stored["Jaguar"] == "#00503F"          # reverted
    assert stored["Peugeot"] == "#7A1FA2"         # reverted
    assert stored["Rolls-Royce"] == "#4A235A"     # reverted
    assert stored["Ford"] == "#0057FF"            # kept v1.0.0
    assert stored["Hispano-Suiza"] == "#C9184A"   # kept v1.0.0
    assert stored["Bugatti"] == "#00B4D8"         # kept v1.0.0
    for preset in ("#8B4513", "#2D3436", "#AD1457"):
        assert preset in CUSTOM_COLOURS
    for gone in ("#B5651D", "#636E72", "#E84393"):
        assert gone not in CUSTOM_COLOURS
    # historic map reverted, Honda (pre-existing) untouched
    for frag in ('"Red Bull": "#145984"', '"Alfa Romeo": "#9B0000"',
                 '"AlphaTauri": "#8B949E"', '"Toro Rosso": "#1B2A6B"',
                 '"Caterham": "#006B3F"', '"Virgin": "#D00000"',
                 '"BAR": "#A6192E"', '"Jaguar": "#00503F"',
                 '"MF1": "#7B1E3B"', '"Honda": "#D6336C"'):
        assert frag in HTML, frag


def test_colour_migration_revert_rules():
    c = career()
    doc = copy.deepcopy(c)
    doc["version"] = 25
    # v1.0.0-brightened identities revert
    team(doc, "Red Bull")["colour"] = "#4361EE"
    team(doc, "Jaguar")["colour"] = "#00A878"
    # kept three stay
    assert team(doc, "Ford")["colour"] == "#0057FF"
    # a customised colour is NOT overwritten
    team(doc, "Ferrari")["colour"] = "#123456"
    team(doc, "Peugeot")["colour"] = "#654321"
    # brightened preset hex on a custom team reverts
    custom = copy.deepcopy(team(doc, "Ford"))
    custom["name"] = "My Team"
    custom["colour"] = "#B5651D"
    doc["stored_teams"].append(custom)
    migrated = migrate_save(doc)
    assert migrated["version"] == 27
    assert team(migrated, "Red Bull")["colour"] == "#145984"
    assert team(migrated, "Jaguar")["colour"] == "#00503F"
    assert team(migrated, "Ford")["colour"] == "#0057FF"
    assert team(migrated, "Hispano-Suiza")["colour"] == "#C9184A"
    assert team(migrated, "Bugatti")["colour"] == "#00B4D8"
    assert team(migrated, "Ferrari")["colour"] == "#123456"
    assert team(migrated, "Peugeot")["colour"] == "#654321"
    assert team(migrated, "My Team")["colour"] == "#8B4513"
    # idempotent: a v26 save is not recoloured again
    team(migrated, "Red Bull")["colour"] = "#4361EE"
    again = migrate_save(copy.deepcopy(migrated))
    assert team(again, "Red Bull")["colour"] == "#4361EE"


# --- 2: career type persistence + old-save detection ------------------------
def test_old_save_career_type_detection():
    # untouched first-season stock grid -> Stock
    doc = copy.deepcopy(career())
    doc.pop("career_type")
    doc["version"] = 24
    assert migrate_save(doc)["career_type"] == "stock"
    # later season -> cannot prove -> Modified
    doc = copy.deepcopy(career())
    doc.pop("career_type")
    doc["version"] = 24
    doc["year"] = 2029
    doc["season_index"] = 3
    assert migrate_save(doc)["career_type"] == "modified"
    # edited lineup in season 1 -> Modified
    doc = copy.deepcopy(career())
    doc.pop("career_type")
    doc["version"] = 24
    rb = team(doc, "Red Bull")
    rb["driver1_id"], rb["driver2_id"] = rb["driver2_id"], rb["driver1_id"]
    # (seat swap alone keeps the signature; use a real change)
    ham = driver(doc, "Lewis Hamilton")
    rb["driver1_id"] = ham["id"]
    assert migrate_save(doc)["career_type"] == "modified"
    # a save carrying career_type keeps it (Stock stays Stock)
    doc = copy.deepcopy(career())
    doc["year"] = 2029
    doc["season_index"] = 3
    assert doc["career_type"] == "stock"
    assert migrate_save(doc)["career_type"] == "stock"


def test_s4_migration_v26():
    assert SAVE_VERSION == 27
    path = (Path(__file__).parent.parent / "saves"
            / "matthew-max-wugynr-s4-round2.json")
    before = hashlib.md5(path.read_bytes()).hexdigest()
    assert before == "16ff4b9a266ea49f9d5fb7e7cafa600d"
    migrated = migrate_save(json.loads(path.read_bytes()))
    assert migrated["version"] == 27
    assert migrated["year"] == 2029 and migrated["round"] == 2
    assert migrated["career_type"] == "modified"
    assert team(migrated, "Ford")["colour"] == "#0057FF"
    assert team(migrated, "Red Bull")["colour"] == "#145984"
    assert hashlib.md5(path.read_bytes()).hexdigest() == before


# --- 5: grid edit vacancy / swap / draft ------------------------------------
def test_grid_edit_vacancy_message_and_no_duplication():
    c = career()
    edits = full_grid_edits(c)
    merc = team(c, "Mercedes")
    ferr = team(c, "Ferrari")
    ham = driver(c, "Lewis Hamilton")
    # Hamilton transferred to Mercedes seat 1, Ferrari seat 1 vacant
    # (what the client draft now produces — no duplication).
    for e in edits:
        if e["team_id"] == merc["id"]:
            e["seat1"] = ham["id"]
            e["contracts"][ham["id"]] = {"salary": ham["salary"],
                                          "contract_left": 2}
        if e["team_id"] == ferr["id"]:
            e["seat1"] = None
    ok, why = game.apply_grid_edit(c, edits)
    assert not ok
    assert "vacant" in why and "Ferrari Seat 1" in why
    # rejected edit changed nothing
    assert team(c, "Ferrari")["driver1_id"] == ham["id"]
    # fill the vacancy (Antonelli the other way) -> saves, no dupes
    ant = driver(c, "Kimi Antonelli")
    for e in edits:
        if e["team_id"] == ferr["id"]:
            e["seat1"] = ant["id"]
            e["contracts"][ant["id"]] = {"salary": ant["salary"],
                                          "contract_left": 2}
    ok, why = game.apply_grid_edit(c, edits)
    assert ok, why
    assert team(c, "Mercedes")["driver1_id"] == ham["id"]
    assert team(c, "Ferrari")["driver1_id"] == ant["id"]
    assert c["career_type"] == "modified"


def test_grid_edit_tr_main_swap():
    c = career()
    edits = full_grid_edits(c)
    rb = team(c, "Red Bull")
    tsunoda = driver(c, "Yuki Tsunoda")     # Red Bull T&R
    hadjar = driver(c, "Isack Hadjar")      # Red Bull seat 2
    for e in edits:
        if e["team_id"] == rb["id"]:
            e["seat2"] = tsunoda["id"]
            e["tr"] = [x for x in e["tr"] if x != tsunoda["id"]]
            e["tr"].append(hadjar["id"])
    ok, why = game.apply_grid_edit(c, edits)
    assert ok, why
    assert team(c, "Red Bull")["driver2_id"] == tsunoda["id"]
    assert hadjar["id"] in [d["id"] for d in
                            game.team_tr_drivers(c, team(c, "Red Bull"))]


def test_grid_edit_markup_claim_swap_draft():
    assert "claimDriverInDraft" in HTML
    assert "data-lineup-swap-tr" in HTML
    assert "Swap with Seat 1" in HTML
    assert "vacant — pick a driver" in HTML
    # draft preserved: cleared only on server-confirmed save
    assert "pendingGridSave" in HTML
    assert 'm.action === "grid_edit" && m.ok && pendingGridSave' in HTML


# --- 6: Custom real-team colour + stats --------------------------------------
def test_custom_presets_carry_colour_and_stats():
    presets = {p["name"]: p for p in game.custom_team_presets()}
    merc = presets["Mercedes"]
    assert merc == {"name": "Mercedes", "colour": "#75F1D3",
                    "perf": 210.0, "rel": 0.95, "money": 7.0}
    assert presets["Red Bull"]["colour"] == "#145984"
    assert presets["Ford"]["colour"] == "#0057FF"
    assert presets["Ford"]["money"] == 6.0
    # exposed to the client only while building a Custom grid
    cc = game.build_custom_career("T", "M")
    state = game.public_state(cc, True)
    assert len(state["custom_presets"]) == 31  # v1.0.2: + Racing Point
    stock_state = game.public_state(career(), True)
    assert "custom_presets" not in stock_state
    assert "customPresetFor" in HTML
    assert "custom_presets" in HTML


def test_custom_grid_defaults_from_preset_and_reject_keeps_career():
    cc = game.build_custom_career("T", "M")
    names = ["Mercedes", "Ferrari", "McLaren", "Red Bull", "Williams",
             "Haas", "Alpine", "Audi"]
    pool = [d for d in cc["drivers"] if d["status"] in ("free", "f2")]
    payload = []
    for i, name in enumerate(names):
        d1, d2 = pool[2 * i], pool[2 * i + 1]
        # no colour/perf/rel/money: preset must supply them
        payload.append({
            "name": name, "seat1": d1["id"], "seat2": d2["id"],
            "tr": [], "academy": [],
            "contracts": {d1["id"]: {"contract_left": 2},
                          d2["id"]: {"contract_left": 2}},
            "supplier_name": None, "sup_stage": 0})
    ok, why = game.apply_custom_grid(cc, payload)
    assert ok, why
    merc = team(cc, "Mercedes")
    assert merc["colour"] == "#75F1D3"
    assert merc["perf"] == 210.0 and merc["rel"] == 0.95
    assert merc["money"] == 7.0
    # a rejected grid mutates nothing (draft/career preserved)
    cc2 = game.build_custom_career("T", "M")
    bad = copy.deepcopy(payload)
    bad[0]["seat2"] = None          # vacancy
    bad[0]["colour"] = "#010203"    # would-be overwrite
    ok, why = game.apply_custom_grid(cc2, bad)
    assert not ok and "vacant" in why
    assert cc2["teams"] == []
    stored_merc = team(cc2, "Mercedes")
    assert stored_merc["colour"] == "#75F1D3"


# --- 3/4/8: tuning + media order + confirm markup -----------------------------
def test_tuning_favours_hinders_and_first_name():
    assert "favours ${favoured" in HTML
    assert "hinders ${hindered" in HTML
    assert "balanced: neither driver favoured or hindered" in HTML
    assert "tuning-first" in HTML
    assert "parts.first" in HTML


def test_media_tab_order_and_retirement_no_button():
    media_start = HTML.index('$("media-box").innerHTML')
    media_block = HTML[media_start:media_start + 1200]
    assert media_block.index("Driver Transfers") \
        < media_block.index("Media Rumours") \
        < media_block.index("Retirement Rumours")
    assert "<details open><summary>Driver Transfers</summary>" in media_block
    assert 'id="retirement-rumours"' in media_block
    assert "btn-rumours" not in HTML
    assert "Check retirement rumours" not in HTML
    assert "history-transfers" not in HTML
    # opening the collapsible requests the list
    assert "retireDetails.ontoggle" in HTML
    assert 'send({type:"rumours"})' in HTML


def test_career_type_switch_confirm_and_unload_markup():
    assert "Switch career type?" in HTML
    assert "rebuilds the grid and clears everyone's team picks" in HTML
    assert '$("setup-type").value = current' in HTML  # cancel restores
    assert 'id="btn-unload-career"' in HTML
    assert "Back to a fresh Stock grid" in HTML
    assert '"new_career"' in HTML or 'type: "new_career"' in HTML


# --- 2/8: ws dispatch — unload to Stock, type switch --------------------------
def _recv_until(ws, want, limit=80, check=None):
    for _ in range(limit):
        m = ws.receive_json()
        if m.get("type") == want and (check is None or check(m)):
            return m
    raise AssertionError(f"never got {want}")


def test_ws_unload_loaded_career_back_to_stock(tmp_path, monkeypatch):
    import server
    from fastapi.testclient import TestClient
    monkeypatch.setattr(server, "SAVES_DIR", str(tmp_path))
    from f1.saves import save_career
    loaded_career = career()
    loaded_career["year"] = 2028
    meta = save_career(loaded_career, "Loaded", str(tmp_path))
    client = TestClient(server.app)
    with client.websocket_connect("/ws") as host:
        host.send_json({"type": "create_room", "nickname": "Matthew"})
        joined = _recv_until(host, "joined")
        host.send_json({"type": "load_save", "save_id": meta["save_id"]})
        state = _recv_until(
            host, "room_state",
            check=lambda m: m["room"]["career_mode"] == "loaded")
        assert state["room"]["career"]["year"] == 2028
        # setup changes are locked while loaded
        host.send_json({"type": "setup_career", "career_type": "stock",
                        "season_length": 12, "voting_on": True})
        err = _recv_until(host, "error")
        assert "locked" in err["message"]
        # unload: fresh Stock preset, picks/ready cleared
        host.send_json({"type": "new_career", "name": "My F1 Career",
                        "career_type": "stock", "season_length": 16,
                        "voting_on": True})
        state = _recv_until(
            host, "room_state",
            check=lambda m: m["room"]["career_mode"] == "new")
        c = state["room"]["career"]
        assert c["career_type"] == "stock"
        assert c["year"] == 2026
        assert len(c["teams"]) == 11
        assert all(not t["owner_player_id"] for t in c["teams"])
        assert not any(p["ready"] for p in state["room"]["players"])


def test_ws_grid_edit_rejection_keeps_career():
    from fastapi.testclient import TestClient
    from server import app
    client = TestClient(app)
    with client.websocket_connect("/ws") as host:
        host.send_json({"type": "create_room", "nickname": "Matthew"})
        joined = _recv_until(host, "joined")
        c = joined["room"]["career"]
        # build a full-grid edit with one vacant seat from state ids
        edits = []
        for t in c["teams"]:
            edits.append({"team_id": t["id"], "seat1": t["driver1_id"],
                          "seat2": t["driver2_id"], "tr": [],
                          "academy": [], "contracts": {}})
        edits[0]["seat2"] = None
        host.send_json({"type": "grid_edit", "edits": edits})
        err = _recv_until(host, "error")
        assert "vacant" in err["message"]
