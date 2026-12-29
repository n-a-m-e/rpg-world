"""Synthetic shared adapter checks, not upstream/native qualification."""
import json,sqlite3
from dataclasses import dataclass
from types import SimpleNamespace as N
import unittest
from rpg_world import upstream
from rpg_world.characters import capacity_check,loom_state,roll_in_state
from rpg_world.economy import load_historical_board,persist_historical_board,local_stock_projection
from rpg_world.environment import (validated_rooms,layout_objects,property_projection,validate_navigation_path,
    expedition_role_checks,expedition_progress,room_navigation_preview,move_actor_verified)
from rpg_world.state import historical_popsim_snapshot,persist_historical_popsim,historical_aevum_snapshot,persist_historical_aevum
from rpg_world.world import register_site_layout


class RuntimeExtraction81(unittest.TestCase):
    def test_loom_full_context_and_single_actor_modes(self):
        states=[]
        def evaluate(state,rule,ctx):
            states.append((state,rule,ctx))
            return {'roll':10,'degree':'success'}
        api=N(evaluate_action=evaluate,make_context=lambda state,actor,seed:(actor,seed))
        roles={'nav':{1:8,2:0},'guard':{1:0,2:8}}
        historical=expedition_role_checks(api,[1,2],roles,15,5,full_context=True)
        self.assertTrue(historical['success'])
        self.assertEqual([set(x[0]['entities']) for x in states],[{'1','2'},{'1','2'}])
        states.clear()
        self.assertEqual(expedition_role_checks(api,[1,2],roles,15,5),historical)
        self.assertEqual([set(x[0]['entities']) for x in states],[{'1'},{'2'}])
        state=loom_state([1,2],epoch=100,world_seed=42)
        roll_in_state(state,2,4,12,7,evaluate,api.make_context)
        self.assertIs(states[-1][0],state)

    def test_snapshot_persistence_roundtrip_and_rejection(self):
        @dataclass
        class Economy:
            positions:dict
            holdings:dict
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table integration_questless(day,snapshot,sha256);'
                            'create table integration_popsim(day,snapshot,sha256);'
                            'create table integration_aevum(actor,day,tick,snapshot,sha256);')
            snapshot=({'status':'accepted'},[],{},[],[])
            self.assertGreater(persist_historical_board(c,3,snapshot,mode='insert'),0)
            self.assertEqual(load_historical_board(c,3)[0],snapshot)
            e=local_stock_projection(lambda:Economy({},{}),1,7,'food:3',5)
            persist_historical_popsim(c,3,e,mode='insert')
            self.assertEqual(historical_popsim_snapshot(c,3,Economy),e)
            c.execute('insert into integration_aevum values(1,3,144,"{}","bad")')
            persist_historical_aevum(c,145,{'needs':{'hunger':4}})
            self.assertEqual(historical_aevum_snapshot(c,3,expected_tick=145)[3],{'needs':{'hunger':4}})
            with self.assertRaises(AssertionError):historical_aevum_snapshot(c,3,expected_tick=146)
            c.execute("update integration_questless set sha256='bad'")
            with self.assertRaises(ValueError):load_historical_board(c,3)

    def test_layout_graph_object_policy_and_diagonal_routes(self):
        import numpy as np
        layout={'rooms':[{'x':0,'y':0,'w':1,'h':1,'connected_to':[1]},
                         {'x':1,'y':1,'w':1,'h':1,'connected_to':[0]}]}
        self.assertEqual(len(list(validated_rooms(layout))),2)
        self.assertEqual(list(layout_objects([[8,0],[0,8]],enumerate(layout['rooms']),{8:'BED'})),
                         [(0,0,0,'BED'),(1,1,1,'BED')])
        with self.assertRaises(AssertionError):list(layout_objects([[0,8]],enumerate(layout['rooms']),{8:'BED'}))
        layout['rooms'][0]['connected_to']=[-1]
        with self.assertRaises(AssertionError):list(validated_rooms(layout))
        mask=np.ones((3,3))
        self.assertEqual(validate_navigation_path(mask,(0,0),[(1,1),(2,2)],destination=(2,2),allow_diagonal=True),(2,2))
        with self.assertRaises(AssertionError):validate_navigation_path(mask,(0,0),[(1,1)])
        with self.assertRaises(AssertionError):
            room_navigation_preview(mask,mask,dict(x=2,y=2,w=1,h=1),(0,0),lambda *a:[(2,2)],permitted=True)

    def test_access_context_lifetime_and_identity_shape(self):
        @dataclass
        class Assessment: permitted:bool
        layout=dict(width=3,height=1,rooms=[dict(x=i,y=0,w=1,h=1,room_type='common_room') for i in range(3)])
        prop=property_projection('site',None,[0,23],layout)
        created=[]
        def ecs():
            obj=object();created.append(obj);return obj
        def evaluate(sim,actor,p,**kw):return Assessment(True)
        a=upstream.property_access_matrix(layout,prop,[5],[9],evaluate,ecs,include_actor=False)
        self.assertEqual(len(created),1)
        self.assertEqual(a,[dict(room=i,permitted=True) for i in range(3)])
        b=upstream.property_access_matrix(layout,prop,[5],[9],evaluate,ecs,include_hour=True,fresh_per_room=True)
        self.assertEqual(len(created),4)
        self.assertEqual(b,[dict(room=i,permitted=True,actor=5,hour=9) for i in range(3)])

    def test_native_location_and_arrival_consistency(self):
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript("create table locations(id integer primary key,name,kind,parent_location_id,notes);"
                            "insert into locations values(1,'parent','region',null,'{}');"
                            "create table actors(id,current_location_id);insert into actors values(1,1);"
                            "create table travel_plans(id,subject_id,status,current_location_id);")
            site=register_site_layout(c,1,'site','{"rooms":[]}')
            c.execute("insert into travel_plans values(3,1,'arrived',?)",(site,))
            with self.assertRaises(AssertionError):expedition_progress(c,{1:3},target=site)
            move_actor_verified(c,lambda c,k,a,l:c.execute('update actors set current_location_id=? where id=?',(l,a)),1,site,origin=1)
            self.assertTrue(expedition_progress(c,{1:3},target=site)['arrived'])
            with self.assertRaises(AssertionError):expedition_progress(c,{1:3},target=1)
            with self.assertRaises(AssertionError):expedition_progress(c,{2:3},target=site)
