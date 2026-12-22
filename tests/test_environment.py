import sqlite3
import tempfile
import unittest
from pathlib import Path


class EnvironmentTest(unittest.TestCase):
    def test_sqlite_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'probe.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE probe (id INTEGER PRIMARY KEY)')
                db.execute('INSERT INTO probe VALUES (1)')
            db.close()
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone(), ('ok',))
                self.assertEqual(db.execute('SELECT id FROM probe').fetchall(), [(1,)])
            db.close()


class ExplorationMigrationTest(unittest.TestCase):
    def test_legacy_clock_and_midnight_rejected(self):
        from rpg_world.environment import Loop
        from rpg_world.state import digest
        loop = Loop.__new__(Loop)
        with sqlite3.connect(':memory:') as c:
            c.execute('create table integration_clock(tick integer)')
            before = digest(c)
            with self.assertRaisesRegex(ValueError, 'shared-clock migration'):
                loop.init(c)
            self.assertEqual(digest(c), before)
            c.execute('create table explore_clock(tick integer)')
            c.execute('insert into explore_clock values (47)')
            before = digest(c)
            with self.assertRaisesRegex(ValueError, 'Day boundary'):
                loop.advance(c, 1)
            self.assertEqual(digest(c), before)

    def test_layout_integrity_and_receipt_idempotence(self):
        from rpg_world.environment import Loop
        from rpg_world.state import digest, dump, sha
        loop = Loop.__new__(Loop)
        with sqlite3.connect(':memory:') as c:
            c.executescript('''
                create table locations(id integer primary key, notes text);
                create table explore_sites(site integer primary key, layout_hash text);
                create table explore_runs(id text primary key, request text, result text);
            ''')
            layout = {'rooms': [{'x': 2, 'y': 3, 'w': 4, 'h': 5}]}
            c.execute('insert into locations values (?,?)', (3, dump(layout)))
            c.execute('insert into explore_sites values (?,?)', (3, sha(dump(layout))))
            self.assertEqual(loop.layout(c, 3), layout)
            c.execute("update locations set notes='{}' where id=3")
            with self.assertRaisesRegex(ValueError, 'World layout changed'):
                loop.layout(c, 3)
            request = dict(source=1, recipient=2, site=3, skill=100, dc=1,
                           target=0, close=False, rest=False)
            result = {'status': 'confirmed'}
            c.execute('insert into explore_runs values (?,?,?)', ('one', dump(request), dump(result)))
            before = digest(c)
            self.assertEqual(loop.run(c, 'one', 1, 2, 3), result)
            with self.assertRaisesRegex(ValueError, 'different parameters'):
                loop.run(c, 'one', 1, 2, 3, dc=2)
            self.assertEqual(digest(c), before)

    def test_access_worker_single_and_multiple_actors(self):
        # Tiny upstream import fixture: exercises subprocess scope and result
        # shape, not the real BAKERRRR access rules.
        from rpg_world.upstream import run_worker
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / 'bakerrrr-fixture'
            for package in ('engine', 'game'):
                (project / package).mkdir(parents=True)
                (project / package / '__init__.py').touch()
            (project / 'engine/ecs.py').write_text('class ECS: pass\n')
            (project / 'game/property_access.py').write_text(
                'from dataclasses import dataclass\n'
                '@dataclass\nclass Access:\n    permitted: bool\n'
                'def evaluate_property_access(sim, actor, prop, *, x, y, z):\n'
                "    assert sim.structure_at(x, y, z)['building_id'] == prop['id']\n"
                '    return Access(actor == 1)\n')
            request = {'layout': {'rooms': [
                {'x': 0, 'y': 0, 'w': 3, 'h': 3, 'room_type': 'public'}]},
                'prop': {'id': 'fixture'}, 'hour': 12}
            self.assertEqual(run_worker(root, 'access', dict(request, actor=1)),
                             [{'room': 0, 'permitted': True}])
            self.assertEqual(run_worker(root, 'access', dict(request, actors=[1, 2])),
                             [{'actor': 1, 'room': 0, 'permitted': True},
                              {'actor': 2, 'room': 0, 'permitted': False}])
