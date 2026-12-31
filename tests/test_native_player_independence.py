"""Regression contract for player-independent native advancement."""
import sqlite3
import unittest
from rpg_world.state import advance_native_day, advance_to_native_day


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
        self.assertEqual(self.designation(), (None, None))
        self.assertEqual(c.execute("select id from actors order by id").fetchall(),
                         [(17,), (23,)])
        c.execute("update calendar set day=day+?", (days,))
        return ["advanced"]

    @unittest.expectedFailure
    def test_single_day_releases_designation_before_native_review(self):
        self.c.execute("begin")
        self.assertEqual(advance_native_day(self, self.c, 11), ["advanced"])
        self.assertEqual(self.designation(), (None, None))
        self.c.rollback()
        self.assertEqual(self.designation(), (17, 4))
        self.assertEqual(self.current_day(self.c), 10)

    @unittest.expectedFailure
    def test_multi_day_releases_designation_before_native_review(self):
        self.c.execute("begin")
        self.assertEqual(advance_to_native_day(self, self.c, 13), 13)
        self.assertEqual(self.designation(), (None, None))
        self.c.rollback()
        self.assertEqual(self.designation(), (17, 4))
        self.assertEqual(self.current_day(self.c), 10)


if __name__ == "__main__":
    unittest.main()
