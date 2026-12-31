"""Independent native living actor coverage."""
import sqlite3
import unittest
from rpg_world.population import ExecutionParticipant as P, verify_living_actor_coverage


class LivingActorCoverageTest(unittest.TestCase):
    def test_missing_roster_and_counted_ownership(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table actors(id,actor_type,status);
                create table sched_native_identities(actor,origin,partition_id,uid);
                create table sched_group_identities(actor,cohort,uid,retired,execution_owner);
                insert into actors values(1,'character','active'),(2,'character','active'),
                    (3,'character','dead'),(4,'institution','active');
                insert into sched_native_identities values(1,'native',0,1),(2,'cohort',8,500);
                insert into sched_group_identities values(2,8,500,0,'counted');
            """)
            actor=P('native',0,((1,1),),'actor',1)
            group=P('cohort',8,((1,1000000000),),'counted',None)
            verify_living_actor_coverage(c,[actor,group])
            with self.assertRaisesRegex(ValueError,'Living actor 1'):
                verify_living_actor_coverage(c,[group])
            with self.assertRaisesRegex(ValueError,'Living counted actor 2'):
                verify_living_actor_coverage(c,[actor])
            c.execute('delete from sched_native_identities where actor=1')
            with self.assertRaisesRegex(ValueError,'Living actor 1'):
                verify_living_actor_coverage(c,[actor,group])
