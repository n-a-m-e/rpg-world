"""Focused synthetic tests for the final three candidate extractions."""
import sqlite3
import unittest
from types import SimpleNamespace as N
import json

from rpg_world.state import advance_historical_subday,sha,digest
from rpg_world.information import (infer_known_facts,completed_anonymous_mission,verify_pending_mission,
    note_anonymous_observation,publish_identity_allegation,unverified_policy_vote)
from rpg_world.story import historical_social_projection,social_interaction_candidates
from rpg_world.economy import register_craft_order
from rpg_world.upstream import identity_transmission_series


class Pass83(unittest.TestCase):
    def test_transitive_inference_prohibits_identity_assertion(self):
        facts={name:name for name in ('testimony','verify','review','identity','sanction')}
        rules={'a':({'testimony'},'verify'),'b':({'verify'},'review'),'c':({'identity'},'sanction')}
        def api(result):
            return N(build_demo_world=lambda:N(player_id='p'),Fact=N,FactInferenceRule=N,
                MysteryGraph=N(infer_events=lambda *a:[N(fact_id=x) for x in result]))
        self.assertEqual([e.fact_id for e in infer_known_facts(api(['verify','review']),facts,rules,{'testimony'},5)],
                         ['verify','review'])
        with self.assertRaises(AssertionError):
            infer_known_facts(api(['sanction']),facts,rules,{'testimony'},5)
        with self.assertRaises(ValueError):
            infer_known_facts(api([]),facts,{'bad':({'secret'},'verify')},{'testimony'},5)

    def test_legacy_subday_clock_bounds(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table integration_clock(day,tick);insert into integration_clock values(3,190);create table integration_aevum(tick);insert into integration_aevum values(190)')
            c.execute('begin immediate')
            before=digest(c)
            for elapsed in (0,-1,2):
                with self.assertRaises(AssertionError):advance_historical_subday(c,3,190,elapsed)
                self.assertEqual(digest(c),before)
            self.assertEqual(advance_historical_subday(c,3,190,1),191)
            self.assertEqual(c.execute('select tick from integration_aevum').fetchone(),(191,))

    def test_mission_binding_and_in_place_worker_mutation(self):
        with sqlite3.connect(':memory:') as c:
            c.execute('create table integration_aeon(tick,snapshot,sha256)')
            def update(description):
                snap=json.dumps({'missions':{'1':{'is_active':False,'rewards':{'intel_gathered':True},'target_entity_id':None,'description':description}}})
                c.execute('delete from integration_aeon');c.execute('insert into integration_aeon values(?,?,?)',(10,snap,sha(snap)))
            update('Investigate anonymous report 148')
            with self.assertRaises(AssertionError):completed_anonymous_mission(c,10,1,48,False)
            update('Investigate anonymous report 48')
            self.assertEqual(completed_anonymous_mission(c,10,1,48,False)['description'],'Investigate anonymous report 48')
        prior={'missions':{'1':{'is_active':True}}};rng=[1]
        def bad_worker(request):
            request['snapshot']['missions']['1']['is_active']=False
            request['rng'].append(2)
            return dict(request,results=[])
        with self.assertRaises(AssertionError):verify_pending_mission(bad_worker,prior,10,rng=rng)
        self.assertTrue(prior['missions']['1']['is_active']);self.assertEqual(rng,[1])

    def test_unnamed_observation_and_testimony_do_not_grant_identity(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table actors(id,current_location_id);insert into actors values(1,2),(3,2),(4,null);create table locations(id,name);insert into locations values(2,"home")')
            memory={'3':{'where':'old'}}
            account={'suspect_eid':None,'identity_confidence':0,'description':{'shape':'unknown'}}
            key,_=note_anonymous_observation(c,lambda m,k,*a:m.update({k:list(a)}),memory,1,3,2,100,2,account)
            self.assertIn(key,memory)
            self.assertEqual(memory['3'],{'where':'old'})
            with self.assertRaises(AssertionError):publish_identity_allegation(c,None,1,1,account,3)
            with self.assertRaises(AssertionError):unverified_policy_vote(c,lambda *a:'adopted',[1,3,4],['no','no','yes'],False)

    def test_social_projection_excludes_unknown_location_and_keeps_direction(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table actors(id,current_location_id);insert into actors values(3,9),(2,9),(1,null),(4,null);create table relationships(actor_a_id,actor_b_id,stance);insert into relationships values(3,2,30),(1,4,-20),(4,1,-20)')
            class Recognizer:
                def __init__(self,w):self.people=w.town.residents
                def _excavate_rivalries(self):return [N(subjects=(a,b)) for a in self.people for b in self.people if a.dislikes(b) and b.dislikes(a)]
                def _excavate_asymmetric_friendships(self):return [N(subjects=(a,b)) for a in self.people for b in a.friends if a not in b.friends]
            projection=historical_social_projection(c,Recognizer)
            self.assertEqual(projection['rivalries'],[(1,4)])
            self.assertEqual(projection['local_rivalries'],[])
            self.assertEqual(projection['asymmetric_friendships'],[(3,2)])
            self.assertEqual({x['actor'] for x in social_interaction_candidates(c,projection,100)},{2,3})

    def test_identity_transmission_source_is_immutable_and_bad_recipe_rejected(self):
        original={'description':{'quality':1}}
        def mutate(report,**kw):
            report['description']['quality']=kw['propagation_depth']
            return report
        records=identity_transmission_series(mutate,original,1,.9,[1,2])
        self.assertEqual([r['description']['quality'] for r in records],[1,2])
        self.assertEqual(original,{'description':{'quality':1}})
        with self.assertRaises(ValueError):
            register_craft_order(None,None,None,1,2,3,'k','n',[(3,'material',0)],2)
