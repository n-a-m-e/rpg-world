"""Unified background identity participant view."""
import sqlite3
import unittest
from unittest.mock import patch
from rpg_world import population


class BackgroundParticipantsTest(unittest.TestCase):
    def test_combined_partition_membership(self):
        with sqlite3.connect(':memory:') as c:
            c.execute('create table background_population_partitions(id,status)')
            c.execute('create table sched_background_uid_ranges(partition_id)')
            c.executemany('insert into background_population_partitions values(?,?)',
                          [(3,'active'),(1,'active'),(2,'inactive')])
            before=list(c.iterdump())
            with patch.object(population,'unresolved_sampled_identity_intervals',
                              side_effect=lambda c,p:[(1,3)] if p==1 else []), patch.object(
                    population,'unresolved_implicit_identity_intervals',
                    side_effect=lambda c,p:[(4,1000000)] if p==1 else []):
                self.assertEqual(population.unresolved_background_participants(c),
                                 [('background',1,((1,1000000),),None)])
            self.assertEqual(list(c.iterdump()),before)
