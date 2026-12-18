"""Single-input delivery with a persistent record of unresolved actions."""
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
import subprocess
import time


VERIFY_REASON = {
    "deployment_drag": "direction_selected", "deployment_face": "formation_verified",
    "select": "same_offer", "confirm": "paid", "deploy": "formation_verified",
    "swap": "formation_verified", "move": "formation_verified",
    "turn": "formation_verified", "promote": "formation_verified", "ready": "ready",
}


@dataclass(frozen=True)
class Scene:
    game: str
    frame: int
    round: int
    page: str
    layout: str
    size: tuple[int, int]
    own: bool


@dataclass(frozen=True)
class Input:
    scene: Scene
    action: str
    gesture: str
    args: tuple[int, ...]
    expires_at: float

    def validate(self, current):
        expected_page = {"confirm": "detail", "deployment_face": "direction"}.get(self.action, "shop")
        if (self.scene != current or current.own is not True or current.page != expected_page
                or not current.game or not current.layout or current.round <= 0
                or current.frame < 0 or self.action not in VERIFY_REASON):
            raise ValueError("input does not match current observation")
        if not self.expires_at > time.monotonic():
            raise ValueError("input expired")
        if self.gesture not in ("tap", "swipe"):
            raise ValueError("unknown gesture")
        tap_action = self.action in ("select", "confirm", "promote", "ready")
        if tap_action != (self.gesture == "tap"):
            raise ValueError("gesture does not match action")
        if len(self.args) != (2 if self.gesture == "tap" else 5) or any(
                type(value) is not int for value in self.args):
            raise ValueError("invalid gesture arguments")
        width, height = current.size
        coords = [self.args[:2]] if self.gesture == "tap" else [self.args[:2], self.args[2:4]]
        if any(not (0 <= x < width and 0 <= y < height) for x, y in coords):
            raise ValueError("gesture outside viewport")
        if self.gesture == "swipe" and self.args[4] <= 0:
            raise ValueError("invalid swipe duration")


class InputLedger:
    def __init__(self, path):
        self.path = Path(path)
        with closing(self._connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS inputs (
                    device TEXT NOT NULL, game TEXT NOT NULL, frame INTEGER NOT NULL,
                    round INTEGER NOT NULL, layout TEXT NOT NULL, action TEXT NOT NULL,
                    gesture TEXT NOT NULL, arguments TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('started','sent','unknown','verified','expired')),
                    evidence_frame INTEGER, error TEXT, receipt TEXT,
                    PRIMARY KEY (device, game, frame)
                );
                CREATE TABLE IF NOT EXISTS matches (
                    device TEXT NOT NULL, game TEXT NOT NULL, plan TEXT NOT NULL,
                    last_frame INTEGER NOT NULL DEFAULT -1, combat INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (device, game)
                );
                CREATE TABLE IF NOT EXISTS settlements (
                    device TEXT NOT NULL, game TEXT NOT NULL, summary TEXT NOT NULL,
                    PRIMARY KEY (device, game)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_pending_input
                ON inputs(device) WHERE status IN ('started','sent','unknown');
            """)
            db.execute("BEGIN IMMEDIATE")
            columns = {row[1] for row in db.execute("PRAGMA table_info(inputs)")}
            if "receipt" not in columns:
                db.execute("ALTER TABLE inputs ADD COLUMN receipt TEXT")

    def _connect(self):
        return sqlite3.connect(self.path)

    def open_match(self, device, game, plan, resume):
        """Bind the plan before input. Verified ledger rows are the durable step cursor."""
        key = device, game
        encoded = json.dumps(plan, sort_keys=True)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT plan,last_frame,combat FROM matches WHERE device=? AND game=?",
                             key).fetchone()
            history = db.execute("""
                SELECT round,action FROM inputs WHERE device=? AND game=? AND status='verified'
                ORDER BY frame
            """, key).fetchall()
            if row is None:
                if resume or history:
                    return "checkpoint_missing"
                db.execute("INSERT INTO matches(device,game,plan) VALUES(?,?,?)", (*key, encoded))
                return -1, 0, []
            if not resume:
                return "resume_required"
            if row[0] != encoded:
                return "plan_changed"
            return row[1], row[2], history

    def observe_match(self, device, scene, combat):
        with closing(self._connect()) as db, db:
            return db.execute("""
                UPDATE matches SET last_frame=?,combat=max(combat,?)
                WHERE device=? AND game=? AND last_frame<?
            """, (scene.frame, scene.round if combat else 0, device, scene.game,
                  scene.frame)).rowcount == 1

    def settled(self, device, game):
        with closing(self._connect()) as db:
            return db.execute("SELECT 1 FROM settlements WHERE device=? AND game=?",
                              (device, game)).fetchone() is not None

    def record_settlement(self, device, game, summary):
        with closing(self._connect()) as db, db:
            result = db.execute("INSERT OR IGNORE INTO settlements VALUES(?, ?, ?)",
                                (device, game, json.dumps(summary, ensure_ascii=False)))
            return result.rowcount == 1

    def dispatch(self, device, command, current, send, *, receipt=None,
                 follows=None, sender_stopped=False):
        if not device:
            raise ValueError("missing device")
        command.validate(current)
        key = (device, current.game, current.frame)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM settlements WHERE device=? AND game=?", key[:2]).fetchone():
                raise ValueError("already settled")
            if follows is not None:
                reason = {"confirm": "same_offer", "deployment_face": "direction_selected"}[command.action]
                if not self._reconcile(db, device, follows, current, reason, sender_stopped):
                    return "unverified"
            consumed = db.execute("""
                SELECT max(coalesce(evidence_frame, frame)) FROM inputs
                WHERE device=? AND game=?
            """, key[:2]).fetchone()[0]
            if consumed is not None and current.frame < consumed:
                raise ValueError("old observation")
            try:
                db.execute("""
                    INSERT INTO inputs(device, game, frame, round, layout, action,
                                       gesture, arguments, receipt, status)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, 'started')
                """, (*key, current.round, current.layout, command.action,
                      command.gesture, json.dumps(command.args),
                      None if receipt is None else json.dumps(receipt)))
            except sqlite3.IntegrityError as error:
                raise RuntimeError("input already logged or device awaiting verification") from error
        if not command.expires_at > time.monotonic():
            self._mark_sent(key, "expired")
            return "expired"
        try:
            send(device, command.gesture, command.args)
        except (OSError, subprocess.SubprocessError) as error:
            self._mark_sent(key, "unknown", type(error).__name__)
            return "unknown"
        self._mark_sent(key, "sent")
        return "sent"

    def _mark_sent(self, key, status, error=None):
        with closing(self._connect()) as db, db:
            db.execute("""
                UPDATE inputs SET status=?, error=?
                WHERE device=? AND game=? AND frame=? AND status='started'
            """, (status, error, *key))

    def reconcile(self, device, source_frame, observed, reason, *, sender_stopped=False):
        """Apply evidence checked by the state machine.

        Set sender_stopped only after confirming the previous sender has exited.
        """
        with closing(self._connect()) as db, db:
            return self._reconcile(db, device, source_frame, observed, reason, sender_stopped)

    @staticmethod
    def _reconcile(db, device, source_frame, observed, reason, sender_stopped):
        row = db.execute("""
            SELECT round, layout, action, status FROM inputs
            WHERE device=? AND game=? AND frame=? AND status IN ('started','sent','unknown')
        """, (device, observed.game, source_frame)).fetchone()
        if (not row or observed.own is not True or observed.frame <= source_frame
                or row[:2] != (observed.round, observed.layout)
                or VERIFY_REASON[row[2]] != reason
                or (row[3] == "started" and not sender_stopped)):
            return False
        expected = {
            "direction_selected": {"direction"}, "same_offer": {"detail"}, "paid": {"shop"}, "formation_verified": {"shop"},
            "ready": {"ready", "battle", "defense", "boss"},
        }
        if observed.page not in expected[reason]:
            return False
        result = db.execute("""
            UPDATE inputs SET status='verified', evidence_frame=?
            WHERE device=? AND game=? AND frame=? AND status IN ('started','sent','unknown')
        """, (observed.frame, device, observed.game, source_frame))
        return result.rowcount == 1

    def pending(self, device):
        with closing(self._connect()) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("""
                SELECT * FROM inputs WHERE device=? AND status IN ('started','sent','unknown')
            """, (device,)).fetchone()
            return dict(row) if row else None


def adb_sender(adb):
    """Build a transport for explicit use by a device integration."""
    def send(serial, gesture, args):
        subprocess.run([str(adb), "-s", serial, "shell", "input", gesture, *map(str, args)],
                       check=True, timeout=5)
    return send
