"""Native latent ownership inventory."""
import sqlite3
import unittest
from rpg_world.population import latent_background_participants


class LatentBackgroundParticipantsTest(unittest.TestCase):
    def test_native_ownership_filters(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table latent_entities(id,latent_kind,status);
                create table background_population_identity_links(partition_id,local_uid,latent_entity_id,actor_id,status);
                insert into latent_entities values(10,'person','latent'),(11,'person','retired'),
                    (12,'person','crystallized'),(13,'person','partially_crystallized');
                insert into background_population_identity_links values
                    (1,1,10,null,'latent'),(1,2,11,null,'latent'),
                    (1,3,12,99,'crystallized'),(1,4,13,null,'latent'),
                    (2,1,10,null,'dead');
            """)
            before=list(c.iterdump())
            self.assertEqual(latent_background_participants(c),
                [('background',1,((1,1),),10),('background',1,((4,4),),13)])
            self.assertEqual(list(c.iterdump()),before)
