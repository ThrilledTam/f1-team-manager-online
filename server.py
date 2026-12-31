"""
F1 Team Manager Online — v1.0.2
===================================
A clean online rebuild of Matthew's PyCharm F1 team-manager simulator
(Main.py is the source of truth; MainMod.py is ignored).

Stack: Python 3.12, FastAPI + WebSockets, single-page frontend in static/.
No accounts, no sign-in. All game logic lives server-side in f1/ so every
player in a room sees the same state at the same time.

v0 scope:
- Home: Create Room / Join Room (6-letter code) / Settings / Exit (returns
  to home; a browser tab cannot be force-closed).
- Lobby: player list, host crown, room code + join link, host kick (lobby),
  host promotion, reconnect with the same player_id, room held 120s empty,
  5s heartbeat.
- Career setup (host): Start New Career (2026 only) or Continue a Saved
  Career from saves/. Each human picks an existing team or creates a custom
  team (new careers only); joining a mid-career room means taking over an
  AI team. 1-10 humans, 11-team base grid.
- Simultaneous turns: all humans act at once on their own dashboard. When
  every connected human has hit Advance, AI teams act and the server runs
  qualifying then the race.
- Season: 12 rounds, then rollover (ageing, retirements, transfers, prize
  money) and a winter break to refill empty seats. Up to 30 seasons.
- Regulation research every year: Minor every year, Major every 4 years
  (2030, 2034, ...). Reg Research is a separate pool, spent at rollover.
- Perf chart toggle: when OFF, no perf numbers reach any human client, and
  AI decisions are results-based only.
- Saves: JSON in saves/, plus Export (download) / Import (upload). Render
  free wipes the filesystem on restart, so Export/Import is the durable
  backup. No Firebase / Supabase in v0.

Run locally:
    python -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/uvicorn server:app --host 0.0.0.0 --port 8000
Then open http://localhost:8000

Protocol (JSON over one WebSocket per player, endpoint /ws):
  Client -> server:
    create_room  {nickname}               # v1.0.0: no player colours;
                                          # a default Stock career is
                                          # set up in the lobby at once
    join_room    {code, nickname}
    rejoin       {code, player_id}
    update_settings {chart_on}            # host, lobby only
    kick_player  {player_id}              # host, lobby only
    leave_room   {}                       # v1.0.2: lobby only — back
                                          # out of the room (team pick
                                          # freed; host passes to the
                                          # next player in line)
    list_saves   {}
    save_career  {name}                   # host, career must exist
    load_save    {save_id}                # host, lobby only
    delete_save  {save_id}                # host
    new_career   {name?, season_length?, career_type?, voting_on?}
                                          # host, lobby only; season_length
                                          # 12-24 (default 18); career_type
                                          # stock|modified|custom
    setup_career {career_type?, season_length?, voting_on?, name?}
                                          # v1.0.0: host lobby career setup
                                          # (loaded careers: locked)
    grid_edit    {edits}                  # v1.0.0: host saves a full-grid
                                          # lineup edit (pre-career)
    custom_grid  {teams}                  # v1.0.0: host saves the built
                                          # Custom grid (pre-career)
    set_ready    {ready}                  # v1.0.0: Ready Up (lobby; needs
                                          # a team; host needs everyone)
    choose_team  {team_id}                # lobby / takeover
    leave_team   {}                       # v0.6.6: lobby only — leave the
                                          # team you picked before the
                                          # career starts, so you can
                                          # pick a different one
    create_custom_team {name, colour, driver1_id, driver2_id}
                                          # v0.9.0 (5): a fully custom team
                                          # (player-chosen name + colour) —
                                          # career start, OR joining the
                                          # grid in a winter break (a
                                          # teamless player)
    create_stored_team {stored_name, driver1_id, driver2_id}
                                          # v0.9.0 (5): pick an existing
                                          # stored team not already in the
                                          # sport — career start, OR
                                          # joining the grid in a winter
                                          # break (a teamless player)
    leave_principal {leave_team_too?}     # v0.9.0 (4): leave as team
                                          # principal only (the team stays,
                                          # AI-run) — winter break only;
                                          # a custom team's manager can
                                          # also take the team with them
    start_career {}                       # host, lobby only
    research     {priority, amount}       # "perf" | "reliability"
    develop      {}
    tuning       {value}                  # -3..3
    reg_research {amount}
    reg_adapt    {points?}             # adapt unadapted parts, $0.50M/pt;
                                       # no points = adapt all
    sign_driver  {driver_id, seat, contract_years}  # round only (winter
                                                     # break uses offers);
                                                     # contract_years 1-4,
                                                     # picked by the signer;
                                                     # may poach another
                                                     # team's driver — a
                                                     # poach needs an agreed
                                                     # secret meeting first
                                                     # (see request_meeting)
    sign_tr      {driver_id, contract_years}  # sign a T&R driver (1-4 yrs);
                                              # a poach needs an agreed
                                              # secret meeting first
    request_meeting {driver_id, target, bribe?}  # v0.8.0: a secret meeting
    respond_driver_meeting {request_id, accept}  # v0.9.7 item 3c: answer a
                                              # driver's own meeting request
                                              # with a driver under contract
                                              # (or in an academy) with
                                              # another team, before poaching
                                              # them — $0.5M to set up;
                                              # target {kind: "seat"|"tr",
                                              # seat?}; bribe is the upfront
                                              # signing cost offered, paid
                                              # on signing if they agree
    activity     {driver_id, activity_id}    # v0.8.0: do an activity with
                                              # one of your at-least-happy
                                              # drivers (one per driver per
                                              # round, costs money)
    release_driver {driver_id}            # v0.4.3: release a main or T&R
                                          # driver — break fee = main-driver
                                          # formula, shown upfront, round only
    add_academy  {driver_id}                  # add a free/F2 driver (25 or
                                              # under) to your Driver Academy
                                              # (1/3 salary, round + winter)
    release_academy {driver_id}               # release an academy driver (free)
    swap_driver  {seat, tr_driver_id}  # swap a main driver with a T&R driver
    promote_tr   {tr_driver_id, seat}  # promote a T&R driver to an empty seat
    donate       {recipient_team_id, amount}  # any time, to a team you supply
                                              # (v0.6.5: either way along a tie)
                                              # v0.8.0: donation requests are
                                              # gone — a gift is the only way
                                              # money moves between teams
    propose_relation {target_team_id, kind, supplier_team_id, years}
                                          # winter break: customer / junior /
                                          # upgrade / downgrade / end / renew
    respond_relation {proposal_id, accept}     # winter break: answer a proposal
    edit_relation {proposal_id, kind, years}  # v0.9.7 item 2: counter-edit
                                          # a proposal's terms; the answer
                                          # comes next round
    break_relation {other_team_id}            # v0.6.6: unilateral break, any
                                          # time — $2.0M/yr, 3-round notice
    set_wanted   {driver_id, reward, target_team_id?}  # mark a market driver
                                          # WANTED for a team you supply
                                          # (v0.6.6: customer or junior)
    remove_wanted {driver_id, target_team_id?}  # remove a WANTED mark
    promote_junior_driver {junior_driver_id, target, swap_driver_id?}
                                          # v0.6.6: parent takes a junior
                                          # driver (main / T&R / academy)
                                          # into a main seat or T&R, any time;
                                          # target {kind: "seat"|"tr", seat?}
    force_junior_lineup {driver_id, target}  # v0.9.0 (8): a parent FORCES
                                          # a driver into / out of the
                                          # junior team — $0.5M bribe paid
                                          # TO the junior team, which still
                                          # pays the salary; target
                                          # {kind: "seat"|"tr"|"release",
                                          # seat?}
    winter_offers {offers}             # winter break approaches:
                                       # [{driver_id, target, seat, years,
                                       # bribe?}] — unlimited, exponential
                                       # cost (v0.9.5 item 6); empty seats
                                       # only; re-signs free
    wb_pick      {picks}               # v0.9.5: rank acceptances per slot
                                       # {seat1: [ids], seat2: [ids],
                                       # tr: [ids]} (picking phase)
    winter_next  {}                    # winter break: ready — advances
                                       # approaches -> picking -> resolve
    calendar_vote {delta}              # v0.9.5 item 9: vote on next
                                       # season's length (mid-season)
    advance      {}
    start_next_season {}                  # winter break, when the 3 rounds
                                          # are done and seats are filled
    rumours      {}                       # retirement rumours for your drivers
    season_detail {year}                  # v0.7.0: full standings for one
                                          # season (clickable champion year)
    save_note    {text, note_id?}          # v0.7.4: add a note (no note_id)
                                          # or edit one (note_id set) —
                                          # Notes tab, round + winter break
    delete_note  {note_id}                # v0.7.4: delete one of your notes
    cheat_state  {}                        # v0.7.4: the menu data (perf /
                                          # money / standings), on request
    cheat_adjust {team_id, perf_delta?, money_delta?, reliability_delta?}
                                          # v0.7.4: change a team's perf /
                                          # money; v0.9.5: reliability too
    cheat_traits {team_id, traits, aggression}  # v0.9.5 item 3: set a
                                          # team's bot traits (1-2) +
                                          # aggression (1-5)
    cheat_team_traits_toggle {on}      # v0.9.5 item 3: Team Traits toggle
    cheat_bot_vote {team_id, delta}    # v0.9.7 item 4: set a bot team's
                                          # calendar vote (delta null =
                                          # formula); locks after the vote
    cheat_driver {driver_id, rating}      # v0.7.4: set a driver's rating
    cheat_retirements {on}             # v0.7.5: master 'Custom Driver Retirements'
                                          # toggle (top of the cheats menu)
    cheat_retire_toggle {driver_id, on}   # v0.7.5: per-driver 'Retire at
                                          # season end' toggle (driver pop-up)
    cheat_force_join {team_name}          # v0.9.0 (14): force a stored
                                          # team to JOIN the grid (a bot
                                          # team) at the next winter break
                                          # — or now, if in one
    cheat_force_leave {team_name}         # v0.9.0 (14): force a grid team
                                          # to LEAVE the sport at the next
                                          # winter break — or now, if in one
    cheat_swap_team {grid_team,          # v0.9.3 (1): a stored identity
      stored_team, keep_relations}       # BUYS a grid team (rebrand)
                                          # at the next winter break —
                                          # or now, if in one
    ping         {}
  Server -> client:
    joined       {code, player_id, room}  # this player only
    room_state   {room}                   # broadcast; career is the public
                                          # state (perf stripped when chart off)
    my_team      {team}                   # this player only: own team incl.
                                          # research pools, never perf
    saves_list   {saves}
    error        {message}
    kicked       {message}                # to the kicked player only
    rumours      {rumours}                # retirement rumours (on request)
    season_detail {detail}                # v0.7.0: full standings for one
                                          # season, on request
    cheat_state  {cheat}                  # v0.7.4: the menu data, on request
                                          # or after a change
    gate         {message}                # v0.8.0: the advance gate refused
                                          # (an empty main seat) — the client
                                          # shows it as a pop-up, not a toast
    popup        {title, message}         # v0.9.0 (1/18): a private pop-up
                                          # for one player only (manager-
                                          # assistant payment, debt warning)
                                          # — drained from the career's
                                          # pending pop-ups after each
                                          # broadcast
    pong         {}
"""
import asyncio
import json
import os
import random
import secrets
import string
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse

from f1 import game
from f1.models import CUSTOM_COLOURS
from f1.rules import happiness_word
from f1.saves import (
    delete_save, import_save, list_saves, load_save, save_career, save_meta,
)

BASE_DIR = Path(__file__).parent
SAVES_DIR = BASE_DIR / "saves"
STATIC_DIR = BASE_DIR / "static"

from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(_app):
    task = asyncio.create_task(cleanup_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="F1 Team Manager Online v1.0.2", lifespan=lifespan)

ROOMS = {}          # code -> room dict
MAX_PLAYERS = 10
EMPTY_HOLD_SECONDS = 120
# v0.6.2: a disconnected human's team becomes takeable by another
# player once they have been away this long. A quick reload (same
# player_id auto-rejoin) is well inside the grace period, so a
# reconnecting player is never beaten to their own team.
TAKEOVER_GRACE_SECONDS = 60
HEARTBEAT_TIMEOUT = 60

PALETTE = [
    "#e74c3c", "#e67e22", "#f1c40f", "#2ecc71", "#1abc9c",
    "#3498db", "#9b59b6", "#fd79a8", "#00cec9", "#6c5ce7",
]

_NOTE_TRIGGER = "chmenU"

# v0.9.2 (3): the playlist is Matthew's own 8 songs (his "F1 TMO
# Playlist") — the old 30-song list is removed entirely. The F1
# grid theme still plays on the qualifying/race screens
# (client-side). The SAME list the client plays (ids/titles/
# artists/gains must match static/index.html; tests/test_f1.py
# checks they agree). Every video verified embeddable via oEmbed
# (HTTP 200). Gains: a flat 0.9 for all 8 (builder's call — the
# old per-song offsets went away with the old playlist). The first
# six are Matthew's own uploads (thrilledtammini), labelled
# "ThrilledTam" for the song pop-up (builder's call).
MUSIC_PLAYLIST = [
    {"title": "Behind My Loud Sound", "artist": "ThrilledTam", "id": "b5CVdgyPzUI", "gain": 0.9},
    {"title": "Hit Hard Hit Harder", "artist": "ThrilledTam", "id": "HM0Lcs4mOxs", "gain": 0.9},
    {"title": "Run It Up", "artist": "ThrilledTam", "id": "3F0nbTIs9Qc", "gain": 0.9},
    {"title": "Channel Me Towards Greatness", "artist": "ThrilledTam", "id": "qq5Su-UnhQw", "gain": 0.9},
    {"title": "I Rise", "artist": "ThrilledTam", "id": "qdsCxHW6BVc", "gain": 0.9},
    {"title": "Chasing Daylight", "artist": "ThrilledTam", "id": "XkkO7e12xJA", "gain": 0.9},
    {"title": "Satisfaction", "artist": "David Guetta vs Benny Benassi", "id": "xBnvLdqUwcg", "gain": 0.9},
    {"title": "Move Your Body", "artist": "Öwnboss & Sevek", "id": "UfiYPq7-M3E", "gain": 0.9},
]
# v0.8.5: a skip vote stays open this long (seconds) — if not every
# connected human has voted by then, the vote ends with no skip.
MUSIC_SKIP_VOTE_SECONDS = 30


def new_code():
    while True:
        code = "".join(secrets.choice(string.ascii_uppercase) for _ in range(6))
        if code not in ROOMS:
            return code


def new_room(host_nickname, host_colour=None):
    code = new_code()
    room = {
        "code": code,
        "host_id": None,
        # v0.6.4: the room creator. The host crown belongs to the
        # creator and returns to them on rejoin — a transient
        # disconnect must not lose it (see promote_host_if_needed).
        "creator_id": None,
        "players": [],          # {player_id, nickname, ready, connected, joined_at}
        "career": None,        # career dict or None
        "career_mode": None,   # None | "new" | "loaded"
        "started": False,
        "chart_on": True,
        "created_at": time.time(),
        "empty_since": None,
    }
    ROOMS[code] = room
    return room


def add_player(room, nickname, colour=None, player_id=None):
    # v1.0.0 item 4: no player colours any more — the colour
    # argument is accepted and ignored (old clients / tests).
    pid = player_id or uuid.uuid4().hex[:12]
    player = {
        "player_id": pid,
        "nickname": (nickname or "Player").strip()[:20] or "Player",
        "ready": False,
        "connected": True,
        "joined_at": time.time(),
        "last_seen": time.time(),
        # v0.6.2: when the player last disconnected (None while
        # connected). Drives the takeover grace period for their team.
        "disconnected_at": None,
    }
    room["players"].append(player)
    if room["host_id"] is None:
        room["host_id"] = pid
        room["creator_id"] = pid
    room["empty_since"] = None
    return player


def reset_ready(room, player_id=None):
    """v1.0.0 item 4: Ready Up resets when the lobby state changes
    under the players — a team-pick change resets that player;
    a setup change / grid edit / save load resets everyone."""
    for p in room["players"]:
        if player_id is None or p["player_id"] == player_id:
            p["ready"] = False


def get_player(room, player_id):
    return next((p for p in room["players"] if p["player_id"] == player_id), None)


def my_team_for(room, player_id):
    """The team a player owns in this room's career (or None)."""
    career = room.get("career")
    if not career:
        return None
    return next((t for t in career["teams"]
                 if t.get("owner_player_id") == player_id), None)


def team_takeable(room, team, now=None):
    """Whether a player with no team may take this team (v0.6.2).

    AI teams are always takeable. A team owned by a CONNECTED human
    never is. A team owned by a disconnected human becomes takeable
    once TAKEOVER_GRACE_SECONDS have passed since they left, so a
    quick reload (same player_id auto-rejoin) is never beaten to
    the team. Returns (ok, reason)."""
    owner_id = team.get("owner_player_id")
    if not owner_id:
        return True, ""
    owner = get_player(room, owner_id)
    if owner is not None and owner.get("connected"):
        return False, "That team is taken by a player who is still connected."
    disc = owner.get("disconnected_at") if owner else None
    if disc is None:
        # No disconnect timestamp (owner record gone, or an older
        # room): the owner is not here, so the team is not stranded.
        return True, ""
    now = time.time() if now is None else now
    elapsed = now - disc
    if elapsed >= TAKEOVER_GRACE_SECONDS:
        return True, ""
    left = int(TAKEOVER_GRACE_SECONDS - elapsed) + 1
    return False, (f"That team's manager disconnected recently — "
                   f"it becomes available in {left}s.")


def music_shuffle_order(ids, last_played_id=None):
    """v0.8.5: Fisher-Yates over a copy — the server-side mirror of
    the client's musicShuffleOrder (same rule: a reshuffle never
    puts the just-played song first, so nobody hears the same song
    twice in a row across a reshuffle)."""
    order = list(ids)
    random.shuffle(order)
    if len(order) > 1 and last_played_id is not None \
            and order[0] == last_played_id:
        order[0], order[1] = order[1], order[0]
    return order


def room_music(room):
    """v0.8.5: per-room server music state — the shared shuffled
    queue, the current track index, when the current track started
    (epoch seconds, so each client can seek to the elapsed position),
    and the skip-vote state (None when no vote is open). Created
    lazily so rooms created before v0.8.5 gain it on first use.
    Transient: room-only, never in the save (same precedent as the
    championship celebration)."""
    m = room.get("music")
    if m is None:
        m = {"queue": music_shuffle_order([t["id"] for t in MUSIC_PLAYLIST]),
             "idx": 0, "started_at": time.time(), "skip_vote": None}
        room["music"] = m
    return m


def music_current(room):
    """The track the room is hearing now: {id, title, artist, gain}
    plus started_at (epoch seconds)."""
    m = room_music(room)
    track_id = m["queue"][m["idx"]]
    track = next((t for t in MUSIC_PLAYLIST if t["id"] == track_id),
                 MUSIC_PLAYLIST[0])
    return {"id": track["id"], "title": track["title"],
            "artist": track["artist"], "gain": track["gain"],
            "started_at": m["started_at"]}


def music_advance(room):
    """v0.8.5: skip to the next track in the room's shared queue —
    reshuffling (without repeating the just-played song first) when
    the queue runs out. Resets started_at and clears any skip vote."""
    m = room_music(room)
    last = m["queue"][m["idx"]]
    m["idx"] += 1
    if m["idx"] >= len(m["queue"]):
        m["queue"] = music_shuffle_order(
            [t["id"] for t in MUSIC_PLAYLIST], last)
        m["idx"] = 0
    m["started_at"] = time.time()
    m["skip_vote"] = None


def music_skip_vote_state(room, viewer_player_id=None):
    """The skip-vote state for the broadcast: None when no vote is
    open, else {deadline (epoch), votes, needed, you_voted}. "All
    players" is every CONNECTED human in the room — bots do not
    vote, disconnected humans do not count. A lone human's click
    therefore skips immediately (needed == 1)."""
    m = room_music(room)
    vote = m.get("skip_vote")
    if not vote:
        return None
    needed = sum(1 for p in room["players"] if p.get("connected"))
    voters = vote.get("voters") or []
    return {"deadline": vote["deadline"], "votes": len(voters),
            "needed": max(needed, 1),
            "you_voted": viewer_player_id in voters}


def music_skip_vote(room, player_id):
    """v0.8.5: cast (or join) a skip vote. Clicking opens a
    30-second window; if every connected human has voted in time,
    the server skips to the next track at once. Returns
    (ok, message, advanced). A vote that already expired is
    replaced by a fresh one; a second click from the same player
    inside one window is refused."""
    m = room_music(room)
    now = time.time()
    vote = m.get("skip_vote")
    if vote and now > vote["deadline"]:
        vote = None
        m["skip_vote"] = None
    if vote is None:
        vote = {"deadline": now + MUSIC_SKIP_VOTE_SECONDS,
                "voters": [player_id]}
        m["skip_vote"] = vote
    elif player_id in vote["voters"]:
        return False, "You already voted to skip — waiting on the others.", False
    else:
        vote["voters"].append(player_id)
    needed = sum(1 for p in room["players"] if p.get("connected"))
    if len(vote["voters"]) >= max(needed, 1):
        music_advance(room)
        return True, "Everyone voted — skipping to the next song. ⏭", True
    return True, (f"Skip vote: {len(vote['voters'])}/{max(needed, 1)} "
                  f"voted — waiting on the others."), False


def music_report_ended(room, track_id):
    """v0.8.5: a player reports their player reached the end of a
    track (or the track errored — a dead video is treated as ended
    so the room never sits stuck on it). Advances the shared queue
    only if the ended track is still the current one: every
    player's player ends at about the same time, so later reports
    for the old track are ignored. Returns True if it advanced."""
    if track_id and track_id == music_current(room)["id"]:
        music_advance(room)
        return True
    return False


def music_public(room, viewer_player_id=None):
    """The room's music state for the broadcast: the current track
    (so a joining player can seek straight to the elapsed position)
    and the skip-vote state, if a vote is open."""
    return {"track": music_current(room),
            "skip_vote": music_skip_vote_state(room, viewer_player_id)}


def room_public(room, viewer_player_id=None):
    """Room state for broadcast. The career is the public state (perf
    stripped when the chart is off); each player's own team details go in a
    separate private my_team message."""
    career = room.get("career")
    viewer_team = my_team_for(room, viewer_player_id) if viewer_player_id else None
    return {
        "code": room["code"],
        "host_id": room["host_id"],
        # v0.1: the host override button is only ever sent to the host
        # client — the frontend shows it when this flag is true.
        "is_host": viewer_player_id == room["host_id"],
        # v0.6.2: the takeover grace period, so the client picker can
        # show "available in Xs" for a disconnected owner's team.
        "takeover_grace_seconds": TAKEOVER_GRACE_SECONDS,
        "players": [
            {"player_id": p["player_id"], "nickname": p["nickname"],
             "ready": bool(p.get("ready")), "connected": p["connected"],
             "disconnected_at": p.get("disconnected_at"),
             "is_host": p["player_id"] == room["host_id"],
             "team_id": (my_team_for(room, p["player_id"]) or {}).get("id"),
             "team_name": (my_team_for(room, p["player_id"]) or {}).get("name"),
             "team_colour": (my_team_for(room, p["player_id"]) or {}).get("colour")}
            for p in room["players"]
        ],
        "career": game.public_state(career, room["chart_on"],
                                    viewer_team["id"] if viewer_team else None) if career else None,
        "career_mode": room["career_mode"],
        "started": room["started"],
        "chart_on": room["chart_on"],
        # v0.8.5: server-scoped room music — every player hears the
        # same song (see music_public). The lobby has no room music:
        # it keeps local playback.
        "music": music_public(room, viewer_player_id),
    }


def my_team_public(room, player_id):
    """Private view of your own team: money, research pools, tuning — never
    perf, even when the chart is on this is the same data the dashboard uses
    for actions. (Perf itself is only in the broadcast when chart is on.)"""
    team = my_team_for(room, player_id)
    if not team:
        return None
    career = room["career"]
    out = {k: v for k, v in team.items() if k != "perf"}
    # v0.8.0: a driver's happiness/loyalty with their OWN team — the
    # private channel only (public_state strips these from the
    # broadcast). The per-team dicts never leave the server: only
    # the current values for this team, plus the level word.
    def _with_relation(d):
        d["happiness"] = game.happiness_with(d, team["id"])
        d["loyalty"] = game.loyalty_with(d, team["id"])
        d["happiness_word"] = happiness_word(d["happiness"])
        d.pop("happiness_by_team", None)
        d.pop("loyalty_by_team", None)
        d.pop("tuning_against_streak", None)
        d.pop("tr_bench_races", None)
        return d
    # v0.7.4: the team's Notes travel here — the private channel.
    # public_state strips them, so no other team's browser ever
    # receives them (see game.public_state).
    # v0.4: raw regulation numbers never reach a client — only the
    # percentages + cost in reg_view. Strip the raw fields here too.
    # v0.7.0: hidden team reputation NEVER reaches a client either.
    out.pop("team_rep", None)
    out.pop("reg_total", None)
    out.pop("reg_adapted", None)
    out.pop("reg_unadapted", None)
    out.pop("reg_unadapted_initial", None)
    # v0.9.5: traits/aggression are cheats-menu information (even
    # for your own team), and relation-quality tracking is internal.
    out.pop("bot_traits", None)
    out.pop("traits", None)
    out.pop("aggression", None)
    out.pop("relation_donations_count", None)
    out.pop("relation_donations_total", None)
    out.pop("relation_since_year", None)
    out["reg_view"] = game.reg_view(career, team)
    # Copy the driver dicts: never mutate the live career state here.
    out["drivers"] = []
    for did in (team["driver1_id"], team["driver2_id"]):
        if not did:
            continue
        d = game.get_driver(career, did)
        if d:
            d = dict(d)
            if not room["chart_on"]:
                d.pop("perf", None)
            # v0.3: reputation is never shown to players, in any payload.
            d.pop("rep", None)
            d.pop("qual_time", None)
            d.pop("race_time", None)
            # v0.4.3: the contract-break fee for this driver, so the
            # Drivers tab can show the Drop cost upfront (same
            # formula as a main-driver replacement).
            d["break_fee"] = game.break_fee_for_driver(career, d)
            # v0.8.0: happiness/loyalty with their own team (private).
            _with_relation(d)
            # v0.5: development contribution (same helper do_develop
            # uses) — the Drivers tab shows it per driver.
            d["dev_contrib"] = game.driver_dev_contrib(d)
            out["drivers"].append(d)
    # v0.4: your Test & Reserve drivers, with the same stripping.
    out["tr_drivers"] = []
    for d in game.team_tr_drivers(career, team):
        d = dict(d)
        if not room["chart_on"]:
            d.pop("perf", None)
        d.pop("rep", None)
        d.pop("qual_time", None)
        d.pop("race_time", None)
        # v0.4.3: same break fee — releasing a T&R driver costs
        # exactly what breaking a main driver's contract costs.
        d["break_fee"] = game.break_fee_for_driver(career, d)
        # v0.8.0: happiness/loyalty with their own team (private).
        _with_relation(d)
        # v0.5: development contribution (same helper do_develop
        # uses) — the Drivers tab shows it per driver.
        d["dev_contrib"] = game.driver_dev_contrib(d)
        out["tr_drivers"].append(d)
    # v0.4.2: your Driver Academy juniors, with the same stripping.
    out["academy_drivers"] = []
    for d in game.team_academy_drivers(career, team):
        d = dict(d)
        if not room["chart_on"]:
            d.pop("perf", None)
        d.pop("rep", None)
        d.pop("qual_time", None)
        d.pop("race_time", None)
        # v0.8.0: happiness/loyalty with their own team (private).
        _with_relation(d)
        out["academy_drivers"].append(d)
    # v0.8.0: the activity catalogue (one source of truth — the
    # client renders the Drivers-tab select from this), the team's
    # notices (poach notifications for the Drivers tab) and the
    # happy-driver messages for this team.
    out["activities"] = [dict(a) for a in game.ACTIVITIES]
    out["notices"] = [n for n in career.get("team_notices") or []
                      if n.get("team_id") == team["id"]][-5:]
    out["driver_messages"] = [m for m in career.get("driver_messages") or []
                              if m.get("team_id") == team["id"]]
    # v0.5: the team's driver development factor (1 + main 2 + T&R
    # contributions) — the Research tab shows it near Develop, and
    # do_develop uses the same helper, so display and mechanic agree.
    out["dev_factor"] = game.team_dev_factor(career, team)
    out["finances"] = game.finances_view(career, team)
    out["empty_seats"] = game.empty_seats(career, team)
    # v0.8.5: the manager assistant toggle (per-team, persisted) and
    # its top-3 suggestions + pick — only when the toggle is on
    # (None otherwise, so the dashboard shows no assistant box).
    out["manager_assistant"] = bool(team.get("manager_assistant"))
    out["assistant_suggestions"] = (
        game.assistant_suggestions(career, team)
        if team.get("manager_assistant") else None)
    return out


def ensure_winter_break_open(career, rng=None):
    """v0.4.1: when a winter-break career STARTS (start_career, after
    the humans have picked their teams), make sure the current round
    has been opened — bot teams make their offers and do last-minute
    R&D when the round opens. It must NOT run at load time: a loaded
    career has every team flagged AI (ownership was just cleared),
    so opening the round then would auto-generate offers — and spend
    R&D money — for teams a human is about to take over. A round is
    opened when every AI team has an entry in wb_offers (even an
    empty one); if any AI team is missing, open (or re-open) the
    round. Safe to call on every start: it never re-runs for an
    already-open round, so bots never double-spend on R&D."""
    if career.get("phase") != "winter_break":
        return
    offers = career.get("wb_offers") or {}
    ai_ids = [t["id"] for t in career["teams"] if t["is_ai"]]
    if any(tid not in offers for tid in ai_ids):
        game.start_winter_break_round(career, rng=rng)


async def broadcast(room, exclude=None):
    """Send room_state to everyone, plus a private my_team to each player."""
    dead = []
    for player in list(room["players"]):
        ws = player.get("ws")
        if not ws:
            continue
        try:
            await ws.send_json({"type": "room_state",
                                "room": room_public(room, player["player_id"])})
            mt = my_team_public(room, player["player_id"])
            if mt:
                await ws.send_json({"type": "my_team", "team": mt})
        except Exception:
            dead.append(player)
    for p in dead:
        p["connected"] = False
        # v0.6.2: a send failure is a disconnect too — start the
        # takeover grace period for this player's team.
        p["disconnected_at"] = time.time()
        p.pop("ws", None)
    # v0.9.0 (1/18): drain the queued pop-ups (manager-assistant
    # payment, debt warning) — each goes ONLY to the owning player's
    # WebSocket, as a private {"type": "popup"} message the client
    # shows with openInfo. Pop-ups are transient: they are popped
    # from the career here and never saved. An entry whose team has
    # no connected owner is dropped.
    career = room.get("career")
    if career:
        pending = career.pop("pending_popups", None) or []
        if pending:
            by_player = {p["player_id"]: p for p in room["players"]
                         if p.get("connected") and p.get("ws")}
            for popup in pending:
                team = game.get_team(career, popup.get("team_id"))
                if not team:
                    continue
                owner = team.get("owner_player_id")
                player = by_player.get(owner)
                if not player:
                    continue
                try:
                    await player["ws"].send_json({
                        "type": "popup", "title": popup.get("title"),
                        "message": popup.get("message")})
                except Exception:
                    pass


async def send_error(ws, message):
    try:
        await ws.send_json({"type": "error", "message": message})
    except Exception:
        pass


def promote_host_if_needed(room, now=None):
    """v0.6.4: a brief disconnect must NOT move the host crown. The
    old code promoted a new host the moment the host's WebSocket
    dropped, so a backgrounded tab lost the crown (and with it the
    ability to save) to another player. Now the crown only moves
    after a long absence: the host must have been disconnected for
    at least TAKEOVER_GRACE_SECONDS (60s). A quick reload or idle
    gap never loses the host. When the room creator reconnects,
    the crown returns to them (see the rejoin handler)."""
    now = time.time() if now is None else now
    host = get_player(room, room["host_id"]) if room.get("host_id") else None
    if host is not None and host.get("connected"):
        return
    if host is not None:
        disc = host.get("disconnected_at")
        if disc is None or (now - disc) < TAKEOVER_GRACE_SECONDS:
            return  # transient disconnect — crown stays put
    # Host is gone (record removed) or gone >= 60s: promote the
    # earliest-joined connected player. If nobody is connected,
    # leave the crown where it is (the room expires on its own).
    for p in room["players"]:
        if p["connected"]:
            room["host_id"] = p["player_id"]
            return
    if host is None and room["players"]:
        room["host_id"] = room["players"][0]["player_id"]


async def cleanup_loop():
    while True:
        await asyncio.sleep(10)
        now = time.time()
        for code in list(ROOMS):
            room = ROOMS[code]
            # v0.8.5: an expired skip vote ends with no skip — clear
            # it and tell the room (the clients count down from the
            # deadline themselves, so they already show it ending).
            m = room.get("music")
            if m and m.get("skip_vote") \
                    and now > m["skip_vote"]["deadline"]:
                m["skip_vote"] = None
                await broadcast(room)
            if not room["players"] or not any(p["connected"] for p in room["players"]):
                if room["empty_since"] is None:
                    room["empty_since"] = now
                elif now - room["empty_since"] > EMPTY_HOLD_SECONDS:
                    del ROOMS[code]
            else:
                room["empty_since"] = None

# ---------------------------------------------------------------------------
# HTTP endpoints
# ---------------------------------------------------------------------------

@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health():
    return {"ok": True, "rooms": len(ROOMS), "version": "v1.0.2"}


@app.get("/api/saves")
async def api_saves():
    return {"saves": list_saves(SAVES_DIR)}


@app.get("/api/export/{save_id}")
async def api_export(save_id: str):
    path = SAVES_DIR / f"{save_id}.json"
    if not path.exists():
        return JSONResponse({"error": "No such save."}, status_code=404)
    return FileResponse(path, filename=f"f1-career-{save_id}.json",
                        media_type="application/json")


@app.post("/api/import")
async def api_import(file: UploadFile = File(...)):
    try:
        doc = json.loads((await file.read()).decode("utf-8"))
    except Exception:
        return JSONResponse({"error": "That file is not valid JSON."}, status_code=400)
    meta, msg = import_save(doc, SAVES_DIR)
    if meta is None:
        return JSONResponse({"error": msg}, status_code=400)
    return {"save": meta}


# ---------------------------------------------------------------------------
# WebSocket
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    room = None
    player = None
    try:
        while True:
            msg = await ws.receive_json()
            mtype = msg.get("type")
            if mtype == "ping":
                if player:
                    player["last_seen"] = time.time()
                await ws.send_json({"type": "pong"})
                continue

            if mtype == "create_room":
                room = new_room(msg.get("nickname"))
                player = add_player(room, msg.get("nickname"))
                player["ws"] = ws
                # v1.0.0 item 4: the lobby opens with a default
                # Stock 2026 career already set up (18 rounds,
                # voting On) so the team table is there at once;
                # the host changes the setup or imports a save.
                room["career"] = game.build_new_career(
                    "My F1 Career", player["nickname"],
                    chart_on=room["chart_on"], season_length=18)
                room["career_mode"] = "new"
                await ws.send_json({"type": "joined", "code": room["code"],
                                    "player_id": player["player_id"],
                                    "room": room_public(room, player["player_id"])})
                await broadcast(room)
                continue

            if mtype == "join_room":
                code = (msg.get("code") or "").upper().strip()
                room = ROOMS.get(code)
                if not room:
                    await send_error(ws, f"No room with code {code}. It may have "
                                         "expired — ask the host to create a new one.")
                    room = None
                    continue
                if len(room["players"]) >= MAX_PLAYERS:
                    await send_error(ws, "That room is full (10 players max).")
                    room = None
                    continue
                player = add_player(room, msg.get("nickname"))
                player["ws"] = ws
                await ws.send_json({"type": "joined", "code": room["code"],
                                    "player_id": player["player_id"],
                                    "room": room_public(room, player["player_id"])})
                await broadcast(room)
                continue

            if mtype == "rejoin":
                code = (msg.get("code") or "").upper().strip()
                room = ROOMS.get(code)
                player = get_player(room, msg.get("player_id")) if room else None
                if not room or not player:
                    await send_error(ws, "Could not rejoin that room — it may have expired.")
                    room, player = None, None
                    continue
                player["connected"] = True
                player["last_seen"] = time.time()
                # v0.6.2: same-player auto-rejoin clears the disconnect
                # timestamp — the player keeps their team, and the
                # takeover grace period is cancelled.
                player["disconnected_at"] = None
                player["ws"] = ws
                room["empty_since"] = None
                # v0.6.4: the crown returns to the room creator when
                # they reconnect — a transient disconnect must not
                # lose the host (see promote_host_if_needed).
                if room.get("creator_id") == player["player_id"]:
                    room["host_id"] = player["player_id"]
                promote_host_if_needed(room)
                await ws.send_json({"type": "joined", "code": room["code"],
                                    "player_id": player["player_id"],
                                    "room": room_public(room, player["player_id"])})
                await broadcast(room)
                continue

            if mtype == "create_from_save":
                # v0.4: "Continue a saved career" from the home screen —
                # creates a room with that career loaded, with the host
                # in it; friends join by the room code/link as usual.
                doc = load_save(SAVES_DIR, msg.get("save_id"))
                if doc is None:
                    await send_error(ws, "Could not load that save.")
                    continue
                if doc.get("phase") == "finished":
                    await send_error(ws, "That career is finished (30 seasons played).")
                    continue
                room = new_room(msg.get("nickname"))
                player = add_player(room, msg.get("nickname"))
                player["ws"] = ws
                for t in doc["teams"]:
                    t["is_ai"] = True
                    t["owner_player_id"] = None
                doc["advanced"] = []
                doc["save_id"] = doc.get("save_id")
                room["career"] = doc
                room["career_mode"] = "loaded"
                room["chart_on"] = bool(doc.get("settings", {}).get("chart_on", True))
                # v0.4.1: do NOT open the winter-break round here — every
                # team is still flagged AI at load time, so bot offers
                # would be auto-generated for teams a human is about to
                # take over. The round opens at start_career, once the
                # humans have picked their teams.
                await ws.send_json({"type": "joined", "code": room["code"],
                                    "player_id": player["player_id"],
                                    "room": room_public(room, player["player_id"])})
                await broadcast(room)
                continue

            # Everything below needs a room + player.
            if room is None or player is None:
                await send_error(ws, "Join or create a room first.")
                continue
            player["last_seen"] = time.time()
            career = room.get("career")
            is_host = player["player_id"] == room["host_id"]
            team = my_team_for(room, player["player_id"])
            rng = random

            if mtype == "update_settings":
                if not is_host:
                    await send_error(ws, "Only the host can change settings.")
                elif room["started"]:
                    await send_error(ws, "Settings can only change in the lobby.")
                else:
                    if "chart_on" in msg:
                        room["chart_on"] = bool(msg["chart_on"])
                        if room.get("career"):
                            room["career"]["settings"]["chart_on"] = room["chart_on"]
                        reset_ready(room)
                    await broadcast(room)

            elif mtype == "kick_player":
                if not is_host:
                    await send_error(ws, "Only the host can kick players.")
                elif room["started"]:
                    await send_error(ws, "Players can only be kicked in the lobby.")
                else:
                    target = get_player(room, msg.get("player_id"))
                    if not target or target["player_id"] == player["player_id"]:
                        await send_error(ws, "Cannot kick that player.")
                    else:
                        if career:
                            t = my_team_for(room, target["player_id"])
                            if t:
                                t["is_ai"] = True
                                t["owner_player_id"] = None
                                # v0.4.1: the team is AI again — if the
                                # winter break is running, the bot
                                # manager takes over its offers for
                                # this round (offers only: no R&D
                                # spending on top of what the human
                                # may already have done). Any offers
                                # the kicked player submitted are
                                # replaced by the bot's.
                                if career.get("phase") == "winter_break":
                                    game.bot_winter_offers(career, t, rng=rng)
                        tgt_ws = target.pop("ws", None)
                        room["players"] = [p for p in room["players"]
                                           if p["player_id"] != target["player_id"]]
                        if tgt_ws:
                            try:
                                await tgt_ws.send_json(
                                    {"type": "kicked",
                                     "message": "The host removed you from the room."})
                            except Exception:
                                pass
                        promote_host_if_needed(room)
                        await broadcast(room)

            elif mtype == "leave_room":
                # v1.0.2 item 1: the lobby Back button — leave the
                # room entirely (lobby only). The picked team is
                # freed (back to AI), and if the host leaves, the
                # crown passes to the next player in line (the
                # earliest-joined remaining player). The leaver is
                # told "left_room" so their client returns to the
                # main menu; the room hears about it by broadcast.
                if room["started"]:
                    await send_error(
                        ws, "You can only leave from the lobby — "
                            "the career has already started.")
                else:
                    if career:
                        t = my_team_for(room, player["player_id"])
                        if t:
                            t["is_ai"] = True
                            t["owner_player_id"] = None
                    was_host = room["host_id"] == player["player_id"]
                    room["players"] = [
                        p for p in room["players"]
                        if p["player_id"] != player["player_id"]]
                    if room.get("creator_id") == player["player_id"]:
                        room["creator_id"] = None
                    if was_host:
                        room["host_id"] = (
                            room["players"][0]["player_id"]
                            if room["players"] else None)
                        if room["players"]:
                            room["creator_id"] = room["host_id"]
                    left_room = room
                    await ws.send_json({"type": "left_room"})
                    room, player = None, None
                    if left_room["players"]:
                        await broadcast(left_room)
                    continue

            elif mtype == "list_saves":
                await ws.send_json({"type": "saves_list",
                                    "saves": list_saves(SAVES_DIR)})

            elif mtype == "rumours":
                if not career:
                    await send_error(ws, "No career running.")
                else:
                    await ws.send_json({"type": "rumours",
                                        "rumours": game.retirement_rumours(career)})

            elif mtype == "season_detail":
                # v0.7.0: clickable champion years — the full standings
                # for one season (in-game snapshots, or the baked-in
                # real 2000-2025 table). Sent on demand, not with
                # every broadcast: the real table alone is ~58KB.
                if not career:
                    await send_error(ws, "No career running.")
                else:
                    detail = game.get_season_detail(career, msg.get("year"))
                    if detail is None:
                        await send_error(ws, "No standings recorded for that season.")
                    else:
                        await ws.send_json({"type": "season_detail",
                                            "detail": detail})

            elif mtype == "save_career":
                if not is_host:
                    await send_error(ws, "Only the host can save the career.")
                elif not career:
                    await send_error(ws, "No career to save yet.")
                else:
                    meta = save_career(career, msg.get("name") or career.get("name"),
                                       SAVES_DIR)
                    career["save_id"] = meta["save_id"]
                    await ws.send_json({"type": "saved", "save": meta})
                    await broadcast(room)

            elif mtype == "load_save":
                if not is_host:
                    await send_error(ws, "Only the host can load a career.")
                elif room["started"]:
                    await send_error(ws, "Load a career from the lobby, before starting.")
                else:
                    doc = load_save(SAVES_DIR, msg.get("save_id"))
                    if doc is None:
                        await send_error(ws, "Could not load that save.")
                    elif doc.get("phase") == "finished":
                        await send_error(ws, "That career is finished (30 seasons played).")
                    else:
                        # Clear old ownership; everyone takes over an AI team.
                        for t in doc["teams"]:
                            t["is_ai"] = True
                            t["owner_player_id"] = None
                        doc["advanced"] = []
                        doc["save_id"] = doc.get("save_id")
                        room["career"] = doc
                        room["career_mode"] = "loaded"
                        room["chart_on"] = bool(doc.get("settings", {}).get("chart_on", True))
                        reset_ready(room)
                        # v0.4.1: do NOT open the winter-break round here
                        # (see create_from_save) — it opens at
                        # start_career, once the humans have picked
                        # their teams.
                        await broadcast(room)

            elif mtype == "delete_save":
                if not is_host:
                    await send_error(ws, "Only the host can delete saves.")
                elif not delete_save(SAVES_DIR, msg.get("save_id")):
                    await send_error(ws, "Could not delete that save.")
                else:
                    await ws.send_json({"type": "saves_list",
                                        "saves": list_saves(SAVES_DIR)})

            elif mtype in ("new_career", "setup_career"):
                # v1.0.0 item 4: lobby career setup. new_career
                # (re)builds the career from the setup; setup_career
                # changes the setup in place — switching to Custom
                # rebuilds as a clean slate, switching back to
                # Stock/Modified from Custom (or Modified -> Stock)
                # rebuilds the Stock grid, Stock -> Modified just
                # relabels (the host then edits). Season length /
                # voting changes apply in place. A loaded career's
                # setup is locked (greyed in the lobby) — but
                # v1.0.1: new_career unloads it, rebuilding a fresh
                # Stock preset (picks cleared, Ready reset) when the
                # host changes their mind after loading a save.
                if not is_host:
                    await send_error(ws, "Only the host can change the career setup.")
                elif room["started"]:
                    await send_error(ws, "A career is already running.")
                elif mtype == "setup_career" and room["career_mode"] == "loaded":
                    await send_error(ws, "A loaded career's setup is locked.")
                else:
                    current = room.get("career") or {}
                    try:
                        season_length = int(msg.get(
                            "season_length",
                            current.get("season_length", 18)))
                    except (TypeError, ValueError):
                        season_length = 18
                    season_length = max(12, min(24, season_length))
                    career_type = msg.get("career_type") or \
                        current.get("career_type") or "stock"
                    if career_type not in ("stock", "modified", "custom"):
                        career_type = "stock"
                    voting_on = msg.get("voting_on")
                    if voting_on is None:
                        voting_on = current.get("voting_on", True)
                    name = msg.get("name") or current.get("name") \
                        or "My F1 Career"
                    old_type = current.get("career_type")
                    rebuild = (
                        mtype == "new_career"
                        or career_type == "custom" and old_type != "custom"
                        or old_type == "custom" and career_type != "custom"
                        or career_type == "stock" and old_type == "modified")
                    if rebuild:
                        if career_type == "custom":
                            room["career"] = game.build_custom_career(
                                name, player["nickname"],
                                chart_on=room["chart_on"],
                                season_length=season_length,
                                voting_on=bool(voting_on))
                        else:
                            room["career"] = game.build_new_career(
                                name, player["nickname"],
                                chart_on=room["chart_on"],
                                season_length=season_length,
                                career_type=career_type,
                                voting_on=bool(voting_on))
                        room["career_mode"] = "new"
                    else:
                        current["career_type"] = career_type
                        current["season_length"] = season_length
                        current["voting_on"] = bool(voting_on)
                        current["name"] = name
                    reset_ready(room)
                    await broadcast(room)

            elif mtype in ("grid_edit", "custom_grid"):
                # v1.0.0 item 4: the host saves a grid edit
                # (Modified / Stock) or the built Custom grid,
                # pre-career only. Ready Up resets for everyone.
                if not is_host:
                    await send_error(ws, "Only the host can edit the grid.")
                elif room["started"]:
                    await send_error(ws, "The grid can only be edited before the career starts.")
                elif not career or room["career_mode"] != "new":
                    await send_error(ws, "A loaded career's grid is locked.")
                elif mtype == "custom_grid" \
                        and career.get("career_type") != "custom":
                    await send_error(ws, "Switch the career type to Custom first.")
                else:
                    if mtype == "grid_edit":
                        ok, why = game.apply_grid_edit(
                            career, msg.get("edits") or [])
                    else:
                        ok, why = game.apply_custom_grid(
                            career, msg.get("teams") or [])
                        if ok:
                            # The built grid replaces the old one —
                            # team picks are cleared so everyone
                            # picks from the saved grid.
                            for t in career["teams"]:
                                t["is_ai"] = True
                                t["owner_player_id"] = None
                    if not ok:
                        await send_error(ws, why)
                    else:
                        reset_ready(room)
                        await ws.send_json({"type": "action",
                                            "action": mtype,
                                            "ok": True, "message": why})
                    await broadcast(room)

            elif mtype == "set_ready":
                # v1.0.0 item 4: Ready Up — every player including
                # the host must ready up (no override), and a
                # player needs a team first.
                if room["started"]:
                    await send_error(ws, "The career has already started.")
                elif msg.get("ready") and not team:
                    await send_error(ws, "Pick a team before readying up.")
                else:
                    player["ready"] = bool(msg.get("ready"))
                    await broadcast(room)

            elif mtype == "choose_team":
                if not career:
                    await send_error(ws, "Set up a career first (new or loaded).")
                elif room["started"] and career.get("phase") not in ("round", "winter_break"):
                    await send_error(ws, "You cannot change team now.")
                elif team:
                    await send_error(ws, "You already have a team in this career.")
                else:
                    target = next((t for t in career["teams"]
                                   if t["id"] == msg.get("team_id")), None)
                    if not target:
                        await send_error(ws, "No such team.")
                    else:
                        # v0.6.2: a team owned by a connected human is
                        # never takeable; a disconnected owner's team
                        # only becomes takeable after the grace period.
                        # The server re-validates here — the team may
                        # have been retaken by its owner reconnecting
                        # after the picker rendered.
                        ok, why = team_takeable(room, target)
                        if not ok:
                            await send_error(ws, why)
                        else:
                            ok, why = game.choose_team(
                                career, msg.get("team_id"), player["player_id"],
                                allow_takeover=bool(target.get("owner_player_id")))
                            if not ok:
                                await send_error(ws, why)
                            else:
                                reset_ready(room, player["player_id"])
                                await ws.send_json({"type": "action", "action": "choose_team",
                                                    "ok": True, "message": why})
                                await broadcast(room)

            elif mtype == "leave_team":
                # v0.6.6: leave the team you picked on the setup screen
                # (before the career starts) so you can pick a different
                # one — nobody has to remake the room. Lobby only: once
                # the career has started, the mid-career picker covers
                # takeovers and a team is never abandoned this way.
                if not career:
                    await send_error(ws, "Set up a career first (new or loaded).")
                elif room["started"]:
                    await send_error(ws, "The career has already started — you cannot leave your team now.")
                elif not team:
                    await send_error(ws, "You don't have a team to leave.")
                else:
                    ok, why = game.leave_team(career, player["player_id"])
                    if not ok:
                        await send_error(ws, why)
                    else:
                        reset_ready(room, player["player_id"])
                        await ws.send_json({"type": "action", "action": "leave_team",
                                            "ok": True, "message": why})
                        await broadcast(room)

            elif mtype == "create_custom_team":
                if not career:
                    await send_error(ws, "Set up a career first (new or loaded).")
                elif team:
                    await send_error(ws, "You already have a team in this career.")
                elif room["career_mode"] == "new" and not room["started"]:
                    # Career start: a fully custom team (name + colour).
                    ok, why, _t = game.create_custom_team(
                        career, player["player_id"], msg.get("name"),
                        msg.get("colour"), msg.get("driver1_id"), msg.get("driver2_id"))
                    if not ok:
                        await send_error(ws, why)
                    else:
                        if not room["started"]:
                            # v1.0.0: a custom team makes it a
                            # Modified career; ready resets.
                            if career.get("career_type") == "stock":
                                career["career_type"] = "modified"
                            reset_ready(room)
                        await ws.send_json({"type": "action", "action": "create_custom_team",
                                            "ok": True, "message": why})
                        await broadcast(room)
                elif (room["started"]
                        and career.get("phase") == "winter_break"):
                    # v0.9.0 (5): joining the grid in a winter break —
                    # a teamless player (e.g. one who left as
                    # principal) can create a fully custom team here
                    # too. The grid bound (12) is enforced by the
                    # game function; at 12 teams, join by taking over
                    # an existing team instead.
                    ok, why, _t = game.create_custom_team(
                        career, player["player_id"], msg.get("name"),
                        msg.get("colour"), msg.get("driver1_id"), msg.get("driver2_id"))
                    if not ok:
                        await send_error(ws, why)
                    else:
                        if not room["started"]:
                            # v1.0.0: a custom team makes it a
                            # Modified career; ready resets.
                            if career.get("career_type") == "stock":
                                career["career_type"] = "modified"
                            reset_ready(room)
                        await ws.send_json({"type": "action", "action": "create_custom_team",
                                            "ok": True, "message": why})
                        await broadcast(room)
                elif room["career_mode"] != "new":
                    await send_error(ws, "Custom teams are only for new careers. "
                                         "In a loaded career, take over an existing team.")
                else:
                    await send_error(ws, "Custom teams are picked before the career starts.")

            elif mtype == "create_stored_team":
                # v0.9.0 (5): pick an existing stored team not already
                # in the sport — no custom name/colour, hit the ground
                # running with a real team. At career start (new
                # career, not started) AND when joining the grid in a
                # winter break (teamless player). The grid bound (12)
                # is enforced by the game function.
                if not career:
                    await send_error(ws, "Set up a career first (new or loaded).")
                elif team:
                    await send_error(ws, "You already have a team in this career.")
                elif (room["career_mode"] == "new" and not room["started"]) \
                        or (room["started"]
                            and career.get("phase") == "winter_break"):
                    ok, why, _t = game.create_stored_team(
                        career, player["player_id"], msg.get("stored_name"),
                        msg.get("driver1_id"), msg.get("driver2_id"))
                    if not ok:
                        await send_error(ws, why)
                    else:
                        if not room["started"]:
                            if career.get("career_type") == "stock":
                                career["career_type"] = "modified"
                            reset_ready(room)
                        await ws.send_json({"type": "action", "action": "create_stored_team",
                                            "ok": True, "message": why})
                        await broadcast(room)
                elif room["career_mode"] != "new":
                    await send_error(ws, "Stored teams are only for new careers. "
                                         "In a loaded career, take over an existing team.")
                else:
                    await send_error(ws, "Stored teams are picked before the career starts, "
                                         "or when joining the grid in a winter break.")

            elif mtype == "leave_principal":
                # v0.9.0 (4): leave as team principal only (the team
                # stays, run by the AI) — winter break only. A custom
                # team's manager can also take the team with them
                # (leave_team_too). The player becomes teamless and
                # can pick another team (mid-career picker or a new
                # team in a winter break) or leave the lobby.
                if not room["started"] or not career:
                    await send_error(ws, "The career has not started yet.")
                elif not team:
                    await send_error(ws, "Pick a team first (take over an AI team).")
                elif career.get("phase") != "winter_break":
                    await send_error(ws, "You can only leave during the winter break.")
                else:
                    ok, why = game.leave_as_principal(
                        career, player["player_id"],
                        msg.get("leave_team_too", False))
                    if not ok:
                        await send_error(ws, why)
                    else:
                        await ws.send_json({"type": "action", "action": "leave_principal",
                                            "ok": True, "message": why})
                        await broadcast(room)

            elif mtype == "start_career":
                if not is_host:
                    await send_error(ws, "Only the host can start the career.")
                elif room["started"]:
                    await send_error(ws, "The career has already started.")
                elif not career:
                    await send_error(ws, "Set up a career first (new or loaded).")
                else:
                    without_team = [p for p in room["players"]
                                    if p["connected"] and not my_team_for(room, p["player_id"])]
                    not_ready = [p for p in room["players"]
                                 if p["connected"] and not p.get("ready")]
                    grid_problem = None
                    if not game.GRID_MIN_TEAMS <= len(career["teams"]) \
                            <= game.GRID_MAX_TEAMS:
                        grid_problem = (f"The grid needs "
                                        f"{game.GRID_MIN_TEAMS}-"
                                        f"{game.GRID_MAX_TEAMS} teams "
                                        f"(it has {len(career['teams'])}).")
                    elif room["career_mode"] == "new":
                        # Exactly-2-mains validation is for a fresh
                        # grid; a loaded winter-break career may
                        # legitimately have empty seats to fill.
                        for t in career["teams"]:
                            if not t.get("driver1_id") or not t.get("driver2_id"):
                                grid_problem = (f"{t['name']} needs exactly "
                                                "2 main drivers before "
                                                "the career can start.")
                                break
                    if grid_problem:
                        await send_error(ws, grid_problem)
                    elif not game.human_teams(career):
                        await send_error(ws, "At least one player needs to pick a team first.")
                    elif without_team:
                        names = ", ".join(p["nickname"] for p in without_team)
                        await send_error(ws, f"Waiting for {names} to pick a team.")
                    elif not_ready:
                        # v1.0.0 item 4: Ready Up — no host override.
                        names = ", ".join(p["nickname"] for p in not_ready)
                        await send_error(ws, f"Waiting for {names} to ready up.")
                    else:
                        room["started"] = True
                        if career.get("phase") not in ("round", "winter_break"):
                            career["phase"] = "round"
                        # v0.7.1: a fresh career opens its round 1 —
                        # roll illness for it now (teams are picked, so
                        # the dashboard can show the notice before
                        # qualifying). A loaded save is NOT re-rolled:
                        # its illness state (or lack of it) lives in
                        # the save, and the roll at complete_race_weekend
                        # / start_next_season covers later rounds.
                        if (career.get("phase") == "round"
                                and career.get("round") == 1
                                and not career.get("race_history")):
                            game.roll_illness(career, rng=rng)
                        # v0.4.1: open the winter-break round now that
                        # the humans have picked their teams — bot
                        # offers (and bot R&D) are generated only for
                        # teams that are still AI.
                        ensure_winter_break_open(career, rng=rng)
                        await broadcast(room)

            elif mtype == "vote_next":
                # v0.1: unanimous NEXT vote on a results page.
                if not room["started"] or not career:
                    await send_error(ws, "The career has not started yet.")
                else:
                    # v0.9.0 (16): a FRESH song after a race weekend —
                    # when the vote leaves the race results (the race
                    # weekend completes and the room returns to the
                    # dashboard), the server advances the room's shared
                    # queue instead of letting the pre-weekend song
                    # resume. Trigger: phase was race_results and is
                    # now something else.
                    phase_before = career.get("phase")
                    ok, _advanced, why = game.vote_next(
                        career, player["player_id"], rng=rng)
                    if not ok:
                        await send_error(ws, why)
                    else:
                        await ws.send_json({"type": "action", "action": "vote_next",
                                            "ok": True, "message": why})
                    if phase_before == "race_results" \
                            and career.get("phase") != "race_results":
                        music_advance(room)
                    await broadcast(room)

            elif mtype == "host_skip":
                # v0.1: host-only override — advances the results stage now.
                if not room["started"] or not career:
                    await send_error(ws, "The career has not started yet.")
                else:
                    # v0.9.0 (16): same fresh-song trigger as
                    # vote_next (see above).
                    phase_before = career.get("phase")
                    ok, _advanced, why = game.host_skip_results(
                        career, player["player_id"],
                        is_host, rng=rng)
                    if not ok:
                        await send_error(ws, why)
                    else:
                        await ws.send_json({"type": "action", "action": "host_skip",
                                            "ok": True, "message": why})
                    if phase_before == "race_results" \
                            and career.get("phase") != "race_results":
                        music_advance(room)
                    await broadcast(room)

            elif mtype == "host_advance":
                # v0.6.4: host-only override for the Advance — starts
                # the race weekend now even though not every human
                # has advanced. The escape hatch when a human has
                # disconnected and is not coming back (the advance
                # itself waits for ALL humans, connected or not).
                # v0.8.0: the advance gate blocks the host too — an
                # empty main seat anywhere stops the weekend, and
                # the refusal goes out as a pop-up, not a toast.
                if not room["started"] or not career:
                    await send_error(ws, "The career has not started yet.")
                else:
                    blockers = game.advance_blockers(career)
                    if blockers:
                        await ws.send_json({
                            "type": "gate",
                            "message": ("Cannot advance yet — "
                                        + ", ".join(blockers)
                                        + " is empty. Fill the seat first.")})
                    else:
                        ok, _raced, why = game.host_skip_advance(
                            career, player["player_id"], is_host, rng=rng)
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": "host_advance",
                                                "ok": True, "message": why})
                    await broadcast(room)

            elif mtype in ("add_academy", "release_academy"):
                # v0.4.2: academy actions work between races AND during
                # the winter break — adding a junior to the academy is
                # not a signing, so the winter-break signing block
                # does not apply to it.
                if not room["started"] or not career:
                    await send_error(ws, "The career has not started yet.")
                elif not team:
                    await send_error(ws, "Pick a team first (take over an AI team).")
                elif career.get("phase") not in ("round", "winter_break"):
                    await send_error(ws, "You cannot do that right now.")
                else:
                    if mtype == "add_academy":
                        ok, why = game.add_academy_driver(
                            career, team["id"], msg.get("driver_id"))
                    else:
                        ok, why = game.release_academy_driver(
                            career, team["id"], msg.get("driver_id"))
                    if not ok:
                        await send_error(ws, why)
                    else:
                        await ws.send_json({"type": "action", "action": mtype,
                                            "ok": True, "message": why})
                    await broadcast(room)

            elif mtype in ("donate", "propose_relation", "respond_relation",
                           "edit_relation",
                           "break_relation", "set_wanted", "remove_wanted",
                           "promote_junior_driver", "force_junior_lineup",
                           "junior_lineup"):
                # v0.6: team relationships. Donations, WANTED marks and
                # junior promotions work any time (round or winter
                # break); relation proposals / answers are winter-break
                # only, and unilateral breaks are any time with a
                # 3-round notice (v0.6.6) — the game functions enforce
                # that and return a clear message otherwise. (v0.8.0:
                # donation requests are gone — donate is the only way
                # money moves between teams now.)
                if not room["started"] or not career:
                    await send_error(ws, "The career has not started yet.")
                elif not team:
                    await send_error(ws, "Pick a team first (take over an AI team).")
                elif career.get("phase") not in ("round", "winter_break"):
                    await send_error(ws, "You cannot do that right now.")
                else:
                    if mtype == "donate":
                        ok, why = game.donate(career, team["id"],
                                              msg.get("recipient_team_id"),
                                              msg.get("amount"))
                    elif mtype == "propose_relation":
                        ok, why = game.propose_relation(
                            career, team["id"], msg.get("target_team_id"),
                            msg.get("kind"), msg.get("supplier_team_id"),
                            msg.get("years", 2), rng=rng)
                    elif mtype == "respond_relation":
                        ok, why = game.respond_relation(
                            career, team["id"], msg.get("proposal_id"),
                            msg.get("accept"))
                    elif mtype == "edit_relation":
                        # v0.9.7 item 2: counter-edit a proposal's
                        # terms (type and/or length) and send it
                        # back — no cooldown, the answer comes
                        # next round.
                        ok, why = game.edit_relation_proposal(
                            career, team["id"], msg.get("proposal_id"),
                            msg.get("kind"), msg.get("years", 2), rng=rng)
                    elif mtype == "break_relation":
                        ok, why = game.break_relation(
                            career, team["id"], msg.get("other_team_id"))
                    elif mtype == "set_wanted":
                        ok, why = game.set_wanted(career, team["id"],
                                                  msg.get("driver_id"),
                                                  msg.get("reward"),
                                                  msg.get("target_team_id"))
                    elif mtype == "remove_wanted":
                        ok, why = game.remove_wanted(career, team["id"],
                                                     msg.get("driver_id"),
                                                     msg.get("target_team_id"))
                    elif mtype == "promote_junior_driver":
                        target = msg.get("target") or {}
                        ok, why = game.promote_junior_driver(
                            career, team["id"],
                            msg.get("junior_driver_id"),
                            (target.get("kind"), target.get("seat")),
                            msg.get("swap_driver_id"))
                    elif mtype == "junior_lineup":
                        # v1.0.0 item 1: full junior lineup
                        # management (swap / replace / add / drop,
                        # within the junior team and across to the
                        # parent) — $0.5M bribe per forced move.
                        ok, why = game.junior_lineup_action(
                            career, team["id"], msg.get("driver_id"),
                            msg.get("target_team"), msg.get("target_kind"),
                            msg.get("target_seat"), msg.get("mode") or "replace")
                    elif mtype == "force_junior_lineup":
                        # v0.9.0 (8): a parent forces a driver into /
                        # out of the junior team — $0.5M bribe paid TO
                        # the junior team, which still pays the salary.
                        # Works on a human or bot junior team.
                        target = msg.get("target") or {}
                        ok, why = game.force_junior_lineup(
                            career, team["id"],
                            msg.get("driver_id"),
                            (target.get("kind"), target.get("seat")))
                    if not ok:
                        await send_error(ws, why)
                    else:
                        await ws.send_json({"type": "action", "action": mtype,
                                            "ok": True, "message": why})
                    await broadcast(room)

            elif mtype in ("research", "develop", "tuning", "reg_research",
                           "reg_adapt", "sign_driver", "sign_tr",
                           "swap_driver", "promote_tr", "release_driver",
                           "advance", "request_meeting", "activity",
                           "respond_driver_meeting",
                           "winter_offers", "winter_next", "wb_pick",
                           "calendar_vote"):
                if not room["started"] or not career:
                    await send_error(ws, "The career has not started yet.")
                elif not team:
                    await send_error(ws, "Pick a team first (take over an AI team).")
                elif mtype in ("winter_offers", "winter_next", "wb_pick") \
                        and career.get("phase") != "winter_break":
                    await send_error(ws, "That is only for the winter break.")
                elif mtype == "calendar_vote" \
                        and career.get("phase") != "round":
                    await send_error(ws, "The calendar vote happens during the season.")
                elif mtype in ("research", "develop", "tuning", "advance") \
                        and career.get("phase") == "winter_break":
                    await send_error(ws, "Winter break: make your offers, then hit NEXT.")
                elif career.get("phase") not in ("round", "winter_break"):
                    await send_error(ws, "You cannot do that right now.")
                else:
                    if mtype == "research":
                        ok, why = game.do_research(career, team["id"],
                                                   msg.get("priority"), msg.get("amount"))
                    elif mtype == "develop":
                        # v0.7.3: the pop-up respects the perf chart
                        # toggle — with the chart off it shows the
                        # success and the $1M spent, not the perf
                        # gained (see game.do_develop).
                        ok, why = game.do_develop(
                            career, team["id"],
                            chart_on=room.get("chart_on", True))
                    elif mtype == "tuning":
                        ok, why = game.do_tuning(career, team["id"], msg.get("value"))
                    elif mtype == "reg_research":
                        ok, why = game.do_reg_research(career, team["id"], msg.get("amount"))
                    elif mtype == "reg_adapt":
                        # v0.4: adapt unadapted parts ($0.50M/pt since v1.0.0); no
                        # points = adapt everything still unadapted.
                        ok, why = game.do_reg_adapt(career, team["id"], msg.get("points"))
                    elif mtype == "sign_driver":
                        ok, why = game.sign_driver(career, team["id"],
                                                   msg.get("driver_id"), msg.get("seat"),
                                                   msg.get("contract_years", 2))
                    elif mtype == "sign_tr":
                        # v0.4: sign a Test & Reserve driver (1–4 yrs).
                        ok, why = game.sign_tr_driver(career, team["id"],
                                                      msg.get("driver_id"),
                                                      msg.get("contract_years", 2))
                    elif mtype == "request_meeting":
                        # v0.8.0: a secret meeting before a poach —
                        # $0.5M to set up, the driver accepts or
                        # declines on the spot.
                        target = msg.get("target") or {}
                        ok, why = game.request_meeting(
                            career, team["id"], msg.get("driver_id"),
                            (target.get("kind"), target.get("seat")),
                            msg.get("bribe", 0.0), rng=rng)
                    elif mtype == "respond_driver_meeting":
                        # v0.9.7 item 3c: answer a driver's own
                        # secret-meeting request (accepting sets
                        # the meeting up; the signing then goes
                        # through the Driver Market as usual).
                        ok, why = game.respond_driver_meeting(
                            career, team["id"], msg.get("request_id"),
                            msg.get("accept"), rng=rng)
                    elif mtype == "activity":
                        # v0.8.1: an activity with one of your drivers
                        # (any happiness level; unhappy drivers may
                        # turn it down, one per driver per round,
                        # costs money).
                        ok, why = game.do_activity(
                            career, team["id"], msg.get("driver_id"),
                            msg.get("activity_id"), rng=rng)
                    elif mtype == "release_driver":
                        # v0.4.3: release (drop) a main or T&R driver —
                        # break fee = main-driver formula. v0.6.5: round
                        # and winter break (was round only).
                        ok, why = game.release_driver(career, team["id"],
                                                      msg.get("driver_id"))
                    elif mtype == "swap_driver":
                        # v0.4: swap a main driver with a T&R driver.
                        ok, why = game.swap_main_tr(career, team["id"],
                                                    msg.get("seat"), msg.get("tr_driver_id"))
                    elif mtype == "promote_tr":
                        # v0.4: promote a T&R driver to an empty seat.
                        ok, why = game.promote_tr_to_main(career, team["id"],
                                                         msg.get("tr_driver_id"),
                                                         msg.get("seat"))
                    elif mtype == "winter_offers":
                        # v0.9.5 item 6: submit this round's
                        # approaches (unlimited; exponential cost).
                        ok, why = game.submit_winter_offers(career, team["id"],
                                                           msg.get("offers") or [])
                    elif mtype == "wb_pick":
                        # v0.9.5 item 6: rank this round's
                        # acceptances in the picking phase.
                        ok, why = game.submit_wb_picks(
                            career, team["id"], msg.get("picks") or {})
                    elif mtype == "calendar_vote":
                        # v0.9.5 item 9: vote on next season's length.
                        ok, why = game.cast_calendar_vote(
                            career, team["id"], msg.get("delta"))
                    elif mtype == "winter_next":
                        # v0.4: ready for the round — resolves when every
                        # human team is ready (bots are always ready).
                        ok, _advanced, why = game.winter_next(career, team["id"], rng=rng)
                    elif mtype == "advance":
                        # v0.8.0: the advance gate — an empty main seat
                        # stops the weekend, and the refusal goes out
                        # as a pop-up (not a toast) naming the seat.
                        blockers = game.advance_blockers(career, team["id"])
                        if blockers:
                            await ws.send_json({
                                "type": "gate",
                                "message": ("Cannot advance yet — "
                                            + ", ".join(blockers)
                                            + " is empty. Fill the seat first.")})
                            await broadcast(room)
                            continue
                        ok, _raced, why = game.advance_team(
                            career, team["id"], rng=rng)
                    if not ok:
                        await send_error(ws, why)
                    else:
                        # v0.1: confirm every action back to the actor so
                        # the frontend can toast it (e.g. "Tuning set to +2 ✓").
                        await ws.send_json({"type": "action", "action": mtype,
                                            "ok": True, "message": why})
                    await broadcast(room)

            elif mtype in ("music_skip_vote", "music_ended"):
                # v0.8.5: server-scoped room music. A skip vote opens
                # (or joins) a 30-second window; unanimous votes skip
                # at once. A track-ended report advances the room's
                # shared queue — but only if the ended track is still
                # the current one (every player's player ends at
                # about the same time, so later reports for the old
                # track are ignored). No team needed: any connected
                # player in the room can vote or report.
                if mtype == "music_skip_vote":
                    ok, why, _advanced = music_skip_vote(
                        room, player["player_id"])
                    if not ok:
                        await send_error(ws, why)
                    else:
                        await ws.send_json({"type": "action",
                                            "action": mtype, "ok": True,
                                            "message": why})
                    await broadcast(room)
                else:
                    if music_report_ended(room, msg.get("track_id")):
                        await broadcast(room)

            elif mtype in ("save_note", "delete_note", "cheat_state",
                           "cheat_adjust", "cheat_driver",
                           "cheat_retirements", "cheat_team_retirements",
                           "cheat_retire_toggle",
                           "cheat_force_join", "cheat_force_leave",
                           "cheat_swap_team",
                           "cheat_traits", "cheat_team_traits_toggle",
                           "cheat_bot_vote",
                           "assistant_toggle"):
                # v0.7.4: Notes and the cheats menu. Notes work between
                # races and in the winter break (the tab is on the
                # dashboard in both); the cheats menu opens from the
                # Notes tab and its adjustments are server-authoritative
                # (a client-side edit would be overwritten by the next
                # broadcast).
                if not room["started"] or not career:
                    await send_error(ws, "The career has not started yet.")
                elif not team:
                    await send_error(ws, "Pick a team first (take over an AI team).")
                elif career.get("phase") not in ("round", "winter_break"):
                    await send_error(ws, "You cannot do that right now.")
                else:
                    if mtype == "save_note":
                        text = (msg.get("text") or "")
                        if text.strip() == _NOTE_TRIGGER:
                            # Exact match: open the menu, save nothing.
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                        else:
                            ok, why = game.save_note(career, team["id"], text,
                                                     msg.get("note_id"))
                            if not ok:
                                await send_error(ws, why)
                            else:
                                await ws.send_json({"type": "action", "action": mtype,
                                                    "ok": True, "message": why})
                            await broadcast(room)
                    elif mtype == "delete_note":
                        ok, why = game.delete_note(career, team["id"],
                                                   msg.get("note_id"))
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                        await broadcast(room)
                    elif mtype == "cheat_state":
                        await ws.send_json({"type": "cheat_state",
                                            "cheat": game.cheat_state(career)})
                    elif mtype == "cheat_adjust":
                        ok, why = game.cheat_adjust(career, msg.get("team_id"),
                                                    msg.get("perf_delta"),
                                                    msg.get("money_delta"),
                                                    msg.get("reliability_delta"))
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)
                            # Fresh menu data for the requester (the
                            # broadcast does not carry real perf when
                            # the chart is off).
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                    elif mtype == "cheat_driver":
                        # v1.0.2: the driver pop-up also edits
                        # reputation (clamped 1.0-5.0) when sent.
                        if msg.get("rep") is not None:
                            ok, why = game.cheat_set_rep(
                                career, msg.get("driver_id"),
                                msg.get("rep"))
                        else:
                            ok, why = game.cheat_set_rating(
                                career, msg.get("driver_id"),
                                msg.get("rating"))
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                    elif mtype == "cheat_retirements":
                        # v0.7.5: the master toggle — turning it off
                        # clears every driver toggle (game does that).
                        ok, why = game.set_custom_retirements(career, msg.get("on"))
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                    elif mtype == "cheat_team_retirements":
                        # v0.9.1 (4): the NEW "Custom Team
                        # Retirements" toggle — same shape as the
                        # driver master toggle above.
                        ok, why = game.set_custom_team_retirements(
                            career, msg.get("on"))
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                    elif mtype == "cheat_team_traits_toggle":
                        # v0.9.5 item 3: the "Team Traits" toggle —
                        # OFF = the game reshuffles bot traits each
                        # rollover (traits stay editable); ON = only
                        # the player changes them.
                        ok, why = game.set_team_traits_custom(
                            career, msg.get("on"))
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                    elif mtype == "cheat_traits":
                        # v1.0.0 item 12: edit a team's bot traits
                        # (one Primary + Auxiliary, per-trait
                        # levels; server-authoritative).
                        ok, why = game.cheat_set_traits(
                            career, msg.get("team_id"),
                            msg.get("bot_traits"))
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                    elif mtype == "cheat_bot_vote":
                        # v0.9.7 item 4: set (or clear, delta null)
                        # one bot team's calendar vote.
                        ok, why = game.cheat_set_bot_vote(
                            career, msg.get("team_id"), msg.get("delta"))
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                    elif mtype == "cheat_retire_toggle":
                        ok, why = game.set_retire_toggle(career, msg.get("driver_id"),
                                                         msg.get("on"))
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                    elif mtype in ("cheat_force_join", "cheat_force_leave"):
                        # v0.9.0 (14): force a bot team to join/leave
                        # at the earliest time — immediately if in a
                        # winter break, else queued for the next one.
                        # The menu picks the team (stored teams to
                        # join, grid teams to leave).
                        ok, why = game.cheat_force_grid(
                            career, msg.get("team_name"),
                            mtype == "cheat_force_join", rng=rng)
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                    elif mtype == "cheat_swap_team":
                        # v0.9.3 (1): swap-a-team — a stored identity
                        # buys a grid team (rebranding it) at the
                        # earliest winter break; keep_relations is
                        # the menu's per-swap toggle.
                        ok, why = game.cheat_swap_team(
                            career, msg.get("grid_team"),
                            msg.get("stored_team"),
                            keep_relations=bool(
                                msg.get("keep_relations", True)),
                            rng=rng)
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)
                            await ws.send_json({"type": "cheat_state",
                                                "cheat": game.cheat_state(career)})
                    elif mtype == "assistant_toggle":
                        # v0.8.5: the manager assistant toggle — a
                        # per-team persisted setting (Settings tab).
                        # The broadcast carries the new toggle state
                        # (and suggestions) in my_team.
                        ok, why = game.set_manager_assistant(
                            career, team["id"], msg.get("on"))
                        if not ok:
                            await send_error(ws, why)
                        else:
                            await ws.send_json({"type": "action", "action": mtype,
                                                "ok": True, "message": why})
                            await broadcast(room)

            elif mtype == "start_next_season":
                if not room["started"] or not career:
                    await send_error(ws, "The career has not started yet.")
                else:
                    ok, why = game.start_next_season(career, rng=rng)
                    if not ok:
                        await send_error(ws, why)
                    else:
                        await ws.send_json({"type": "action", "action": "start_next_season",
                                            "ok": True,
                                            "message": f"Season {career['year']} starts ✓"})
                    await broadcast(room)

            else:
                await send_error(ws, f"Unknown message: {mtype}")
    except WebSocketDisconnect:
        pass
    finally:
        if player is not None:
            player["connected"] = False
            # v0.6.2: record when the player left — their team becomes
            # takeable by another player once the grace period passes.
            player["disconnected_at"] = time.time()
            player.pop("ws", None)
        if room is not None:
            promote_host_if_needed(room)
            # v0.6.4: a disconnect must NOT complete the vote — the
            # disconnected voter is still pending, so this is a no-op
            # unless every human has already voted.
            career = room.get("career")
            if career and career.get("phase") in ("qual_results", "race_results"):
                game.check_results_vote(career)
            if not any(p["connected"] for p in room["players"]):
                room["empty_since"] = time.time()
            await broadcast(room)
