"""Typed participant inventory qualification."""
import sqlite3
import unittest
from unittest.mock import patch
from rpg_world import population


class UniversalParticipantsTest(unittest.TestCase):
    def test_distinct_handles_and_permanent_membership(self):
        with sqlite3.connect(':memory:') as c, patch.object(population,'execution_participants',return_value=[
            ('native',0,((10,10),),10),('cohort',3,((1,5),),None)]), patch.object(
            population,'unresolved_background_participants',return_value=[
            ('background',2,((1,8),),None)]), patch.object(
            population,'latent_background_participants',return_value=[
            ('background',2,((9,9),),10)]):
            c.executescript("""
                create table latent_entities(id,latent_kind,count_estimate,status,crystallized_entity_id);
                create table background_population_identity_links(latent_entity_id);
                insert into latent_entities values(10,'person',1,'latent',null),
                    (11,'person',1,'latent',null),(12,'person',2,'latent',null);
                insert into background_population_identity_links values(10);
            """)
            result=population.universal_execution_participants(c)
        P=population.ExecutionParticipant
        self.assertEqual(result,[P('background',2,((1,8),),'background',None),
            P('background',2,((9,9),),'latent',10),
            P('cohort',3,((1,5),),'counted',None),
            P('latent',0,((11,11),),'latent',11),
            P('native',0,((10,10),),'actor',10)])
