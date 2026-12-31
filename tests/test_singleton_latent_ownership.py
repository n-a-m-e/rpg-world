"""Authoritative native singleton latent ownership."""
import sqlite3
import unittest
from rpg_world.population import ExecutionParticipant as P, verify_execution_handles, verify_living_latent_coverage


class SingletonLatentOwnershipTest(unittest.TestCase):
    def test_singleton_owner_and_wrong_identity(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table latent_entities(id,latent_kind,count_estimate,status,crystallized_entity_id);
                create table background_population_identity_links(latent_entity_id,partition_id,local_uid,actor_id,status);
                insert into latent_entities values(42,'person',1,'latent',null);
            """)
            participant=P('latent',0,((42,42),),'latent',42)
            verify_execution_handles(c,[participant])
            verify_living_latent_coverage(c,[participant])
            with self.assertRaises(ValueError):
                verify_execution_handles(c,[P('latent',0,((43,43),),'latent',42)])
            with self.assertRaises(ValueError):
                verify_living_latent_coverage(c,[])
