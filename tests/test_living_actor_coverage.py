"""Independent native living actor coverage."""
import sqlite3
import unittest
from rpg_world.population import ExecutionParticipant as P, verify_living_actor_coverage


class LivingActorCoverageTest(unittest.TestCase):
    def test_linked_actor_cannot_be_replaced_by_counted_interval(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table actors(id,actor_type,status);
                create table sched_native_identities(actor,origin,partition_id,uid);
                insert into actors values(1,'character','active'),(2,'character','active'),
                    (3,'character','dead'),(4,'institution','active');
                insert into sched_native_identities values(1,'native',0,1),(2,'cohort',8,500);
            """)
            actor=P('native',0,((1,1),),'actor',1)
            linked=P('cohort',8,((500,500),),'actor',2)
            group=P('cohort',8,((1,499),(501,1000000000)),'counted',None)
            verify_living_actor_coverage(c,[actor,linked,group])
            with self.assertRaisesRegex(ValueError,'Living actor 1'):
                verify_living_actor_coverage(c,[linked,group])
            with self.assertRaisesRegex(ValueError,'Living actor 2'):
                verify_living_actor_coverage(c,[actor,group])
            duplicate=P('cohort',8,((1,1000000000),),'counted',None)
            with self.assertRaises(ValueError):
                verify_living_actor_coverage(c,[actor,linked,duplicate])
            with self.assertRaisesRegex(ValueError,'Living actor 2'):
                verify_living_actor_coverage(c,[actor,duplicate])
            c.execute('delete from sched_native_identities where actor=1')
            with self.assertRaisesRegex(ValueError,'Living actor 1'):
                verify_living_actor_coverage(c,[actor,linked,group])
