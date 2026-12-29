"""Focused synthetic checks for canonical extraction of quest, social and food logic."""
import sqlite3
from types import SimpleNamespace as N
import unittest

from rpg_world.economy import (advance_quest_projection, procurement_shortfall,
    project_procurement_terminal, reconcile_procurement)
from rpg_world.characters import local_informant_scores,resolve_family_activity
from rpg_world.information import publish_location_lead,observed_injury_inference
from rpg_world.runtime import perceived_state


class Pass82(unittest.TestCase):
    def test_quest_projection_clock_mismatch_rolls_back(self):
        with sqlite3.connect(':memory:') as c:
            c.execute('create table calendar(day)');c.execute('insert into calendar values(20)');c.commit()
            sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],
                  advance_connection=lambda c,n:c.execute('update calendar set day=day+?',(n,)))
            class Quest:
                day=7
                def step(self,n):self.day+=n
            with c:
                self.assertEqual(advance_quest_projection(c,Quest(),sim,3),23)
            class Wrong(Quest):
                def step(self,n):self.day+=n+1
            with self.assertRaises(AssertionError),c:
                advance_quest_projection(c,Wrong(),sim,2)
            self.assertEqual(sim.current_day(c),23)

    def test_terminal_projections_and_stale_drafts_are_not_settlements(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
              create table opportunity_proposals(id,status,fulfilled_day,metadata_json);
              create table opportunity_agreements(proposal_id,status,end_day);
              insert into opportunity_proposals values(1,'accepted',null,'{"external_contract":"a"}'),
                (2,'draft',null,'{"external_contract":"b"}'),(3,'draft',null,'{"external_contract":"c"}');
              insert into opportunity_agreements values(1,'active',null);
            """)
            c.execute('begin immediate')
            project_procurement_terminal(c,1,'fulfilled',12)
            project_procurement_terminal(c,1,'expired',13,draft_expiry_only=True)
            changed=reconcile_procurement(c,lambda cid:'expired' if cid=='b' else 'open')
            self.assertEqual([x['proposal'] for x in changed],[2])
            self.assertEqual(reconcile_procurement(c,lambda cid:'expired' if cid=='b' else 'open'),[])
            self.assertEqual(c.execute('select status,fulfilled_day from opportunity_proposals where id=1').fetchone(),('fulfilled',12))
            self.assertEqual(c.execute('select status,end_day from opportunity_agreements').fetchone(),('fulfilled',12))
            self.assertEqual(procurement_shortfall({'1':{'food':1,'coin':0},'2':{'food':0,'coin':4}},1,2,2,5),
                             dict(gap=5,affordable=2,unaffordable=3,unfilled=1))

    def test_remote_sources_and_injuries_are_not_observed(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table actors(id,current_location_id);insert into actors values(1,10),(2,10),(3,11)')
            n=N(get_links_for_event=lambda k:[N(predicted_value=.7)] if k=='lead:2' else self.fail('remote or self memory used'))
            scores,_=local_informant_scores(c,lambda ch,w,a:{'score':ch['activity_preferences']['socialize']},
                lambda:{'day':1,'hour':10},1,[1,2,3],n,connection=57)
            self.assertEqual(scores,{2:70})
            with self.assertRaises(ValueError):
                publish_location_lead(c,None,None,3,1,10,'here',claim_key='lead')
            with self.assertRaises(ValueError):
                observed_injury_inference(c,1,3,None,None,None,None,tick=1,presence_statement='observed')

    def test_family_duration_and_planning_projection(self):
        mind={'needs':{'family_responsibility':80}}
        def resolve(w,c,a):
            c['needs']['family_responsibility']-=40;w['hour']+=1
            return {'duration_hours':1}
        r,n=resolve_family_activity(resolve,lambda *a:None,mind,2,100,require_same_day=True)
        self.assertEqual((n,mind['needs']['family_responsibility']),(2,40))
        with self.assertRaises(ValueError):
            resolve_family_activity(lambda *a:{'duration_hours':0},lambda *a:self.fail('zero activity'),mind,2,100)
        person={'condition':{},'preferences':{},'competencies':{'recipes':['prepare']},'routine':{}}
        v=perceived_state(lambda *args:args,1,100,person,{'food':1},[],source='direct observation',budget=3,commitment={})
        self.assertEqual(v[3]['food'],dict(value=1,tick=100,source='direct observation',confidence=1))
        self.assertEqual(v[6],['prepare'])
