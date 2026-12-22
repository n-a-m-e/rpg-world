"""Dependency-free story boundary fixtures; native replay is recorded separately."""
import contextlib
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rpg_world import story
from rpg_world.state import connect, digest, val


class StoryMigrationTest(unittest.TestCase):
    def test_cues_require_participation_received_evidence_and_accepted_belief(self):
        scheduler = story.StoryScheduler.__new__(story.StoryScheduler)
        scheduler.clock = lambda c: 480
        with sqlite3.connect(':memory:') as c:
            c.row_factory = sqlite3.Row
            c.executescript("""
                create table story_contacts(interaction integer, actor integer,
                    target integer, claim integer, evidence integer, reply_tick integer);
                create table interactions(id integer, status text);
                create table information_claims(id integer, proposition_text text);
                create table actor_evidence_access(actor_id integer, evidence_id integer,
                    received_day integer);
                create table actor_beliefs(actor_id integer, claim_id integer,
                    confidence real, stance text);
                insert into story_contacts values(7,1,2,8,9,478);
                insert into interactions values(7,'accepted');
                insert into information_claims values(8,'The recipient accepted.');
                insert into actor_evidence_access values(1,9,10),(2,9,11),(3,9,10);
                insert into actor_beliefs values(1,8,1,'accepts'),(2,8,1,'accepts'),
                    (3,8,1,'accepts');
            """)
            before = digest(c)
            self.assertEqual(scheduler.visible_cues(c, 1), [
                {'interaction': 7, 'claim': 8, 'evidence': 9, 'type': 'observed_reply',
                 'confidence': 1, 'text': 'The recipient accepted.'}])
            self.assertEqual(scheduler.visible_cues(c, 2), [])  # Not received yet.
            self.assertEqual(scheduler.visible_cues(c, 3), [])  # Not a participant.
            self.assertEqual(digest(c), before)
            c.execute('update actor_evidence_access set received_day=10 where actor_id=2')
            self.assertEqual(len(scheduler.visible_cues(c, 2)), 1)
            c.execute("update actor_beliefs set stance='rejects' where actor_id=2")
            self.assertEqual(scheduler.visible_cues(c, 2), [])
            c.execute('delete from actor_evidence_access where actor_id=1')
            self.assertEqual(scheduler.visible_cues(c, 1), [])

    def test_pattern_lifecycle_retains_identity_and_is_idempotent(self):
        scheduler = story.StoryScheduler.__new__(story.StoryScheduler)
        tick = 480
        scheduler.clock = lambda c: tick
        key = 'mutual_animosity:1:2'
        pattern = {'kind': 'mutual_animosity', 'subjects': [1, 2],
                   'basis': {'relationships': [{'id': 7}]}}
        scheduler.patterns = lambda c: {key: pattern}
        with sqlite3.connect(':memory:') as c:
            c.row_factory = sqlite3.Row
            c.executescript(story.SCHEMA)
            self.assertEqual(scheduler.refresh_patterns(c), {'recognized': 1})
            before = digest(c)
            self.assertEqual(scheduler.refresh_patterns(c), {})
            self.assertEqual(digest(c), before)
            tick += 1
            pattern['basis']['relationships'][0]['trust'] = -20
            self.assertEqual(scheduler.refresh_patterns(c), {'updated': 1})
            tick += 1
            scheduler.patterns = lambda c: {}
            self.assertEqual(scheduler.refresh_patterns(c), {'resolved': 1})
            self.assertEqual(val(c, 'select status from story_patterns'), 'resolved')
            tick += 1
            scheduler.patterns = lambda c: {key: pattern}
            self.assertEqual(scheduler.refresh_patterns(c), {'reopened': 1})
            self.assertEqual(tuple(c.execute(
                'select id,status,first_tick,changed_tick from story_patterns').fetchone()),
                (key, 'active', 480, 483))
            self.assertEqual(val(c, 'select count(*) from story_pattern_changes'), 4)

    def test_story_cli_refuses_later_layers_before_loading_engines(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'campaign.db'
            with sqlite3.connect(path) as c:
                c.execute('create table supply_config(id integer)')
            prefix = ['--sources', directory, '--db', str(path)]
            for layer in ('supply', 'news'):
                if layer == 'news':
                    with sqlite3.connect(path) as c:
                        c.execute('create table news_config(id integer)')
                with connect(path) as c:
                    before = digest(c)
                for command in (['run', '--prefix', 'probe'], ['step', 'probe'],
                                ['view', '--actor', '1'], ['verify']):
                    with self.subTest(layer=layer, command=command[0]), \
                         patch.object(story, 'StoryScheduler') as scheduler, \
                         contextlib.redirect_stderr(io.StringIO()) as err:
                        with self.assertRaises(SystemExit) as stopped:
                            story.main(prefix + command)
                        self.assertEqual(stopped.exception.code, 2)
                        self.assertIn(f'--layer {layer}', err.getvalue())
                        scheduler.assert_not_called()
                        with connect(path) as c:
                            self.assertEqual(digest(c), before)
