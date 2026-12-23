"""Dependency-free news boundaries; actual native diffusion is replayed separately."""
import sqlite3
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from rpg_world.information import NewsScheduler, SCHEMA
from rpg_world.state import digest


class NewsMigrationTest(unittest.TestCase):
    def fixture(self):
        c = sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.row_factory = sqlite3.Row
        c.executescript(SCHEMA + """
            create table actors(id integer,name text,status text,
                actor_type text,current_location_id integer);
            insert into actors values
                (1,'Sender','active','character',51),
                (2,'Recipient','active','character',51),
                (3,'Stranger','active','character',51);
            create table relationships(actor_a_id integer,actor_b_id integer,
                stance integer,trust integer,resentment integer,familiarity integer);
            insert into relationships values
                (1,2,30,40,0,50),(2,1,-20,-20,0,50),(1,3,30,40,0,50);
            create table interactions(id integer,status text);
            insert into interactions values(10,'accepted'),(11,'accepted'),(12,'pending');
            create table interaction_actions(id integer,interaction_id integer,
                action_type text,actor_id integer);
            insert into interaction_actions values(100,11,'accept',1),
                (101,11,'reject',2),(102,12,'accept',2);
            create table story_contacts(interaction integer,actor integer,target integer);
            insert into story_contacts values(10,1,2);
            create table claim_evidence(id integer,reliability real);
            insert into claim_evidence values(21,1.0);
            create table information_claims(id integer,proposition_text text);
            insert into information_claims values(1,'Completed paid work');
            create table actor_evidence_access(evidence_id integer,actor_id integer,received_day integer);
            insert into actor_evidence_access values(21,1,10);
            create table actor_beliefs(actor_id integer,claim_id integer,stance text,
                confidence real,updated_day integer);
            insert into actor_beliefs values(1,1,'accepts',0.9,10);
            insert into news_origins values('C-0001',1,1,'work:0',48,5,21);
            insert into news_access values(1,1,21,1,null,0,480,null);
        """)
        scheduler = NewsScheduler.__new__(NewsScheduler)
        scheduler.clock = lambda db: 480
        scheduler.info = SimpleNamespace(MAX_TESTIMONY_AGE_DAYS=30,
                                         _testimony_reliability=Mock(return_value=0))
        return c, scheduler

    def test_current_access_acceptance_age_and_directed_contact_boundaries(self):
        c, s = self.fixture()
        before = digest(c)
        self.assertEqual([r['claim'] for r in s.known(c, 1)], [1])
        self.assertEqual(s.known(c, 2), [])
        self.assertEqual(s.candidate_report(c, 1, 2)['claim'], 1)
        self.assertEqual(set(s.news_candidates(c, 1)), {2})
        self.assertEqual(digest(c), before)
        # Lack of a grant, future grant, or rejected belief must hide the
        # historical report even though the objective origin still exists.
        for sql in (
            'delete from actor_evidence_access',
            'update actor_evidence_access set received_day=11',
            "update actor_beliefs set stance='rejects'",
        ):
            with self.subTest(sql=sql):
                c.execute('begin immediate')
                c.execute(sql)
                self.assertEqual(s.known(c, 1), [])
                self.assertIsNone(s.candidate_report(c, 1, 2))
                self.assertEqual(s.news_candidates(c, 1), {})
                c.rollback()
                self.assertEqual(digest(c), before)
        c.execute('begin immediate')
        c.execute("insert into news_contacts(interaction,action,actor,target,invitation_tick)"
                  " values(11,'news:0',1,2,337)")
        self.assertEqual(s.news_candidates(c, 1), {})  # 143 ticks since request
        s.clock = lambda db: 481
        self.assertEqual(set(s.news_candidates(c, 1)), {2})  # cooldown has elapsed
        c.execute("update interactions set status='accepted' where id=12")
        c.execute("insert into news_contacts(interaction,action,actor,target,invitation_tick)"
                  " values(12,'news:1',1,2,481)")
        s.clock = lambda db: 625
        self.assertEqual(s.news_candidates(c, 1), {})  # two-contact maximum
        c.rollback()
        self.assertEqual(digest(c), before)
        # Stale history is still known but cannot prompt or be selected
        # for fresh testimony; the age is based on the original event.
        s.clock = lambda db: 32 * 48
        self.assertEqual([r['claim'] for r in s.known(c, 1)], [1])
        self.assertIsNone(s.candidate_report(c, 1, 2))
        self.assertEqual(s.news_candidates(c, 1), {})
        s.clock = lambda db: 480
        # Movement, negative sender relationship, and pending requests
        # each independently block a new local invitation.
        for sql in (
            'update actors set current_location_id=52 where id=2',
            'update relationships set stance=-30 where actor_a_id=1 and actor_b_id=2',
            "insert into news_contacts(interaction,action,actor,target,invitation_tick)"
            " values(12,'news:0',1,2,479)",
        ):
            with self.subTest(sql=sql):
                c.execute('begin immediate')
                c.execute(sql)
                self.assertEqual(s.news_candidates(c, 1), {})
                c.rollback()
                self.assertEqual(digest(c), before)

    def test_transmission_requires_current_sender_access_and_real_recipient_reply(self):
        c, s = self.fixture()
        c.execute("insert into news_contacts(interaction,action,actor,target,invitation_tick)"
                  " values(11,'news:0',1,2,336),(12,'news:1',1,2,479)")
        c.commit()
        report = s.candidate_report(c, 1, 2)
        before = digest(c)
        for interaction, proof, evidence in (
            (11, 100, 21),  # accept action belongs to the proposer
            (11, 101, 21),  # recipient rejected rather than accepted
            (11, 102, 21),  # accept action belongs to a different conversation
            (12, 102, 21),  # actual conversation is still pending
            (11, 100, 99),  # forged evidence absent from sender's own knowledge
        ):
            with self.subTest(interaction=interaction, proof=proof, evidence=evidence):
                with self.assertRaises(AssertionError):
                    s.transmit(c, 1, 2, dict(report, evidence=evidence), interaction, proof)
                self.assertEqual(digest(c), before)
        s.info._testimony_reliability.assert_not_called()
        c.execute('begin immediate')
        c.execute("insert into interaction_actions values(103,11,'accept',2)")
        accepted = digest(c)
        self.assertIsNone(s.transmit(c, 1, 2, report, 11, 103))
        s.info._testimony_reliability.assert_called_once_with(
            0.9, 1.0, {'trust': 0, 'familiarity': 0.5})
        self.assertEqual(digest(c), accepted)
        c.rollback()
        self.assertEqual(digest(c), before)
        c.execute('begin immediate')
        c.execute('insert into news_access values(1,2,22,1,21,1,480,11)')
        already_seen = digest(c)
        self.assertIsNone(s.candidate_report(c, 1, 2))
        self.assertIsNone(s.transmit(c, 1, 2, report, 11, 100))
        self.assertEqual(digest(c), already_seen)
        c.rollback()
        self.assertEqual(digest(c), before)
