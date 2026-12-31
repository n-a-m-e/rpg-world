"""Independent latent person coverage."""
import sqlite3
import unittest
from rpg_world.population import ExecutionParticipant as P, verify_living_latent_coverage


class LivingLatentCoverageTest(unittest.TestCase):
    def test_linked_and_unlinked_people(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table latent_entities(id,latent_kind,status,count_estimate);
                create table background_population_identity_links(latent_entity_id,partition_id,local_uid,actor_id,status);
                insert into latent_entities values(1,'person','latent',1),
                    (2,'person','retired',1),(3,'person','crystallized',1);
                insert into background_population_identity_links values(1,4,8,null,'latent');
            """)
            participant=P('background',4,((8,8),),'latent',1)
            verify_living_latent_coverage(c,[participant])
            with self.assertRaisesRegex(ValueError,'Living latent person 1'):
                verify_living_latent_coverage(c,[])
            c.execute("insert into latent_entities values(4,'person','latent',1)")
            with self.assertRaisesRegex(ValueError,'Native latent person 4'):
                verify_living_latent_coverage(c,[participant])
