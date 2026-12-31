"""Qualification of sampled permanent identity enumeration."""
import sqlite3
import sys
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch
import numpy as np
from rpg_world.population import unresolved_sampled_identity_intervals


class SampledIdentityIntervalsTest(unittest.TestCase):
    def setUp(self):
        native=ModuleType('engine.background_population')
        native.load_partition=Mock()
        engine=ModuleType('engine')
        engine.__path__=[]
        engine.background_population=native
        modules=patch.dict(sys.modules,{'engine':engine,'engine.background_population':native})
        modules.start()
        self.addCleanup(modules.stop)
        self.native=native

    def test_survival_links_and_read_only_intervals(self):
        native=self.native
        state=SimpleNamespace(
            uid=np.arange(1,9,dtype=np.int64),
            alive=np.array([True,True,False,True,True,True,False,True]),
            active_uids=np.array([7,0,1,3,4,5],dtype=np.int64))
        with sqlite3.connect(':memory:') as c:
            c.execute('create table background_population_identity_links(partition_id,local_uid)')
            c.executemany('insert into background_population_identity_links values(?,?)',
                          [(1,2),(1,5),(2,8)])
            before=list(c.iterdump())
            with patch.object(native,'load_partition',return_value=({'status':'active'},state)):
                self.assertEqual(unresolved_sampled_identity_intervals(c,1),
                                 [(1,1),(4,4),(6,6),(8,8)])
                self.assertEqual(unresolved_sampled_identity_intervals(c,2),
                                 [(1,2),(4,6)])
            self.assertEqual(list(c.iterdump()),before)

    def test_inactive_empty_and_duplicate_membership(self):
        native=self.native
        state=SimpleNamespace(uid=np.array([1,2]),alive=np.array([True,True]),
                              active_uids=np.array([0,0]))
        with sqlite3.connect(':memory:') as c:
            c.execute('create table background_population_identity_links(partition_id,local_uid)')
            with patch.object(native,'load_partition',return_value=({'status':'inactive'},state)):
                self.assertEqual(unresolved_sampled_identity_intervals(c,1),[])
            with patch.object(native,'load_partition',return_value=({'status':'active'},state)):
                with self.assertRaises(ValueError):
                    unresolved_sampled_identity_intervals(c,1)
                state.active_uids=np.array([],dtype=np.int64)
                self.assertEqual(unresolved_sampled_identity_intervals(c,1),[])
