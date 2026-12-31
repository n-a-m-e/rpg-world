"""Permanent group census is independent of social membership."""
import sqlite3
import unittest

from rpg_world.population import group_view


class GroupViewIdentityTest(unittest.TestCase):
    def test_social_membership_does_not_change_census(self):
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript("""
                create table cohorts(id integer primary key,name,location_id,population_estimate,status);
                create table sched_population_groups(cohort integer primary key,model,next_tick);
                create table sched_group_identities(cohort,uid,actor,retired);
                create table cohort_memberships(cohort_id,actor_id,membership_status);
                create table sched_actor_detail(actor,mode);
                insert into cohorts values (1,'Population',1,3,'active');
                insert into sched_population_groups values (1,'native/adult',48);
                insert into sched_group_identities values
                    (1,1,10,0),(1,2,11,0),(1,3,null,0);
                insert into sched_actor_detail values (10,'detailed'),(11,'aggregate');
                insert into cohort_memberships values (1,10,'member'),(1,11,'member');
            """)
            opening=group_view(c,1)
            self.assertEqual(opening['population_estimate'],3)
            self.assertEqual(opening['resolved'],2)
            self.assertEqual(opening['identified_aggregate'],1)
            self.assertEqual(opening['identified_detailed'],1)
            self.assertEqual(opening['anonymous'],1)
            c.execute("update cohort_memberships set membership_status='former' where actor_id=10")
            self.assertEqual(group_view(c,1),opening)
            c.executemany("insert into cohort_memberships values (1,?,'member')",[(20,),(21,),(22,)])
            self.assertEqual(group_view(c,1),opening)
            c.execute('delete from cohort_memberships')
            self.assertEqual(group_view(c,1),opening)
            before=list(c.iterdump())
            self.assertEqual(group_view(c,1),opening)
            self.assertEqual(list(c.iterdump()),before)

            # Detail changes do not transfer execution ownership.
            c.execute('savepoint detail_transition')
            c.execute("update sched_actor_detail set mode='aggregate' where actor=10")
            self.assertEqual(group_view(c,1),dict(opening,identified_aggregate=2,identified_detailed=0))
            c.execute("update sched_actor_detail set mode='detailed' where actor=11")
            self.assertEqual(group_view(c,1),opening)
            c.execute('rollback to detail_transition')
            c.execute('release detail_transition')
            self.assertEqual(list(c.iterdump()),before)

            # Calibrate settled retirement state, including native census decrement.
            for uid,expected in (
                (1,dict(opening,population_estimate=2,resolved=1,identified_detailed=0)),
                (2,dict(opening,population_estimate=2,resolved=1,identified_aggregate=0)),
                (3,dict(opening,population_estimate=2,anonymous=0)),
            ):
                c.execute('savepoint retirement')
                c.execute('update sched_group_identities set retired=1 where cohort=1 and uid=?',(uid,))
                c.execute('update cohorts set population_estimate=2 where id=1')
                self.assertEqual(group_view(c,1),expected)
                self.assertEqual(c.execute('select count(*) from sched_group_identities').fetchone()[0],3)
                c.execute('rollback to retirement')
                c.execute('release retirement')
                self.assertEqual(list(c.iterdump()),before)

            # Once linked, a permanent identity remains native even in aggregate detail.
            c.execute('savepoint identity_link')
            self.assertEqual(tuple(c.execute('select uid,actor,retired from sched_group_identities where cohort=1 and uid=2').fetchone()),(2,11,0))
            self.assertEqual(c.execute('select mode from sched_actor_detail where actor=11').fetchone()[0],'aggregate')
            c.execute("update sched_group_identities set actor=12 where cohort=1 and uid=3")
            c.execute("insert into sched_actor_detail values (12,'detailed')")
            self.assertEqual(group_view(c,1),dict(opening,resolved=3,identified_detailed=2,anonymous=0))
            self.assertEqual([tuple(r) for r in c.execute('select uid,actor,retired from sched_group_identities order by uid')],[
                (1,10,0),(2,11,0),(3,12,0)])
            c.execute('rollback to identity_link')
            c.execute('release identity_link')
            self.assertEqual(list(c.iterdump()),before)
            self.assertEqual(group_view(c,1),opening)
