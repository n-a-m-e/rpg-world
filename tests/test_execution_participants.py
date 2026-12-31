"""Read-only permanent execution participant qualification."""
import sqlite3
import unittest
from rpg_world.population import execution_participants
from rpg_world.state import dump


class ExecutionParticipantsTest(unittest.TestCase):
    def test_mixed_owners_without_materialisation(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table actors(id integer,status text);
                create table sched_roster(actor integer);
                create table sched_native_identities(actor integer,origin text,partition_id integer,uid integer);
                create table sched_group_identities(cohort integer,uid integer,actor integer,retired integer);
                create table sched_group_execution_membership(cohort integer,payload text,first_uid integer,last_uid integer,observed_tick integer);
                insert into actors values(10,'active'),(11,'active'),(12,'dead');
                insert into sched_roster values(10),(11),(12);
                insert into sched_native_identities values(10,'native',0,10),(11,'cohort',7,1),(12,'native',0,12);
                insert into sched_group_identities values(7,1,11,0),(7,2,null,0);
            """)
            c.execute('insert into sched_group_execution_membership values(?,?,?,?,?)',
                      (7,dump({'needs':{'fatigue':80}}),2,2,0))
            before=list(c.iterdump())
            self.assertEqual(execution_participants(c),[
                ('cohort',7,((1,1),),11),('cohort',7,((2,2),),None),('native',0,((10,10),),10)])
            self.assertEqual(list(c.iterdump()),before)
            c.execute('savepoint duplicate')
            c.execute('update sched_group_execution_membership set first_uid=1')
            with self.assertRaisesRegex(ValueError,'permanent identity census'):
                execution_participants(c)
            c.execute('rollback to duplicate')
            c.execute('release duplicate')
            c.execute('savepoint missing')
            c.execute('delete from sched_group_execution_membership')
            with self.assertRaisesRegex(ValueError,'permanent identity census'):
                execution_participants(c)
            c.execute('rollback to missing')
            c.execute('release missing')
            c.execute('delete from sched_group_identities where uid=2')
            with self.assertRaises(ValueError):
                execution_participants(c)
