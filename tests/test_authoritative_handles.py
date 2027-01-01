"""Authoritative participant handle verification."""
import sqlite3
import unittest
from unittest.mock import patch
from rpg_world import population as p


class AuthoritativeHandlesTest(unittest.TestCase):
    def test_actor_and_latent_identity_matching(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table sched_native_identities(actor,origin,partition_id,uid);
                create table sched_roster(actor);
                create table sched_group_execution_membership(cohort);
                create table sched_group_identities(cohort,retired,actor);
                create table actors(id,actor_type,status);
                insert into sched_native_identities values(7,'native',0,9);
                insert into sched_roster values(7);
                insert into actors values(7,'character','active');
            """)
            with patch.object(p,'verify_native_identity_links'), patch.object(
                    p,'latent_background_participants',return_value=[('background',2,((3,3),),7)]):
                actor=p.ExecutionParticipant('native',0,((9,9),),'actor',7)
                latent=p.ExecutionParticipant('background',2,((3,3),),'latent',7)
                p.verify_execution_handles(c,[actor,latent])
                for invalid in (p.ExecutionParticipant('native',0,((8,8),),'actor',7),
                                p.ExecutionParticipant('background',2,((4,4),),'latent',7)):
                    with self.assertRaises(ValueError):
                        p.verify_execution_handles(c,[invalid])
                c.execute("update actors set status='dead'")
                with self.assertRaises(ValueError):
                    p.verify_execution_handles(c,[actor])
