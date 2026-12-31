"""Sparse native background identity membership."""
import sqlite3
import unittest
from rpg_world.population import unresolved_implicit_identity_intervals


class BackgroundIntervalsTest(unittest.TestCase):
    def test_sparse_ranges_exclude_retirement_and_native_links(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table sched_background_uid_ranges(partition_id,first_uid,last_uid);
                create table sched_background_retired_ranges(partition_id,first_uid,last_uid);
                create table background_population_identity_links(partition_id,local_uid);
                insert into sched_background_uid_ranges values(1,101,1000000),(1,1000002,1000010),(2,101,200);
                insert into sched_background_retired_ranges values(1,105,110),(1,1000000,1000000);
                insert into background_population_identity_links values(1,103),(1,107),(1,1000002),(2,102);
            """)
            before=list(c.iterdump())
            self.assertEqual(unresolved_implicit_identity_intervals(c,1),
                [(101,102),(104,104),(111,999999),(1000003,1000010)])
            self.assertEqual(unresolved_implicit_identity_intervals(c,2),[(101,101),(103,200)])
            self.assertEqual(unresolved_implicit_identity_intervals(c,3),[])
            self.assertEqual(list(c.iterdump()),before)
