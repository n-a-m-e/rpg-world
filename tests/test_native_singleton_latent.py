"""Unlinked native singleton latent inventory."""
import sqlite3
import unittest
from rpg_world.population import native_singleton_latent_participants, ExecutionParticipant, validate_execution_ownership


class NativeSingletonLatentTest(unittest.TestCase):
    def test_unlinked_singletons_only(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table latent_entities(id,latent_kind,count_estimate,status,crystallized_entity_id);
                create table background_population_identity_links(latent_entity_id);
                insert into latent_entities values(1,'person',1,'latent',null),
                    (2,'person',1,'latent',null),(3,'person',5,'latent',null),
                    (4,'person',1,'crystallized',10),(5,'institution',1,'latent',null);
                insert into background_population_identity_links values(2);
            """)
            result=native_singleton_latent_participants(c)
            self.assertEqual(result,[('latent',0,((1,1),),1)])
            validate_execution_ownership([ExecutionParticipant('latent',0,((1,1),),'latent',1)])
