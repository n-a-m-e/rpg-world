"""Regression contract for player-independent native advancement."""
import sqlite3
import unittest
import tempfile
from pathlib import Path
from contextlib import closing
from rpg_world.state import advance_native_day, advance_to_native_day, connect, digest


class NativePlayerIndependenceTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)
        self.c.executescript("""
            create table actors(id integer primary key);
            insert into actors values(17), (23);
            create table player_state(id integer primary key,
                player_actor_id integer references actors(id),
                current_location_id integer);
            insert into player_state values(1,17,4);
            create table calendar(day integer);
            insert into calendar values(10);
        """)
        self.c.commit()

    def designation(self):
        return self.c.execute(
            "select player_actor_id,current_location_id from player_state where id=1"
        ).fetchone()

    def current_day(self, c):
        return c.execute("select day from calendar").fetchone()[0]

    def advance_connection(self, c, days):
        self.assertEqual(tuple(c.execute(
            "select player_actor_id,current_location_id from player_state where id=1"
        ).fetchone()), (None, None))
        self.assertEqual([tuple(r) for r in c.execute("select id from actors order by id")],
                         [(17,), (23,)])
        c.execute("update calendar set day=day+?", (days,))
        return ["advanced"]

    def test_single_day_releases_designation_before_native_review(self):
        self.c.execute("begin")
        self.assertEqual(advance_native_day(self, self.c, 11), ["advanced"])
        self.assertEqual(self.designation(), (None, None))
        self.c.rollback()
        self.assertEqual(self.designation(), (17, 4))
        self.assertEqual(self.current_day(self.c), 10)

    def test_multi_day_releases_designation_before_native_review(self):
        self.c.execute("begin")
        self.assertEqual(advance_to_native_day(self, self.c, 13), 13)
        self.assertEqual(self.designation(), (None, None))
        self.c.rollback()
        self.assertEqual(self.designation(), (17, 4))
        self.assertEqual(self.current_day(self.c), 10)

    def test_reopen_preserves_saved_state_then_advances_without_player(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "world.db"
            with closing(sqlite3.connect(path)) as saved:
                self.c.backup(saved)
                saved.execute("create table explore_clock(tick integer)")
                saved.execute("insert into explore_clock values(480)")
                saved.commit()
                opening = digest(saved)
            with closing(connect(path)) as reopened:
                self.assertEqual(digest(reopened), opening)
                reopened.execute("begin")
                self.assertEqual(advance_native_day(self, reopened, 11), ["advanced"])
                self.assertEqual(self.current_day(reopened), 11)
                reopened.rollback()
                self.assertEqual(digest(reopened), opening)
                reopened.execute("begin")
                advance_native_day(self, reopened, 11)
                reopened.execute("update explore_clock set tick=528")
                reopened.commit()
                advanced = digest(reopened)
            with closing(connect(path)) as reopened:
                self.assertEqual(digest(reopened), advanced)
                self.assertEqual(tuple(reopened.execute(
                    "select player_actor_id,current_location_id from player_state where id=1"
                ).fetchone()), (None, None))


if __name__ == "__main__":
    unittest.main()
