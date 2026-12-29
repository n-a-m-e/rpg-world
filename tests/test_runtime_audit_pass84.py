"""Shared paths are tested without asserting pinned-native qualification."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N

from rpg_world.characters import advance_actor_minds, local_contact_responses, record_actor_outcome, read_actor_memory
from rpg_world.environment import exploration_trace
from rpg_world.runtime import scheduler_cli
from rpg_world.state import connect, digest, val


class SharedCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/'world.db'
        with connect(self.db) as c:
            c.executescript('create table receipts(id text primary key,actor integer,dc integer);')

    def factory(self,layer,fail=None):
        outer=self
        class Stub:
            def __init__(self,sources):
                outer.assertEqual(sources,'not-native')
            def step(self,c,action,actor=None,dc=12):
                outer.assertTrue(c.in_transaction)
                c.execute('insert into receipts values(?,?,?)',(action,actor,dc))
                if action==fail:raise RuntimeError('injected failure')
                return dict(id=action,actor=actor,dc=dc,layer=layer)
            def verify_full(self,c):outer.assertFalse(c.in_transaction)
            check=verify_full
            def summary_(self,c):return {'layer':layer,'receipts':val(c,'select count(*) from receipts')}
            summary=summary_story=summary_supply=summary_news=summary_
            def scene(self,c,actor):return {'actor':actor,'layer':layer}
            def install_(self,c):
                c.execute(f'create table {layer}_config(id integer)')
            install_work=install_story=install_supply=install_news=install_
        return Stub

    def invoke(self,layer,args,*,factories=None,db=None):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            scheduler_cli(['--sources','not-native','--db',str(db or self.db),*args],
                          factories or {layer:self.factory(layer)},default_layer=layer)
        return [json.loads(v) for v in out.getvalue().splitlines()]

    def test_run_resume_and_failed_action_rollback(self):
        with self.assertRaisesRegex(RuntimeError,'injected failure'):
            self.invoke('work',['run','--count','3','--prefix','day'],
                        factories={'work':self.factory('work','day:1')})
        with connect(self.db) as c:
            self.assertEqual([r[0] for r in c.execute('select id from receipts')],['day:0'])
        self.assertEqual(self.invoke('work',['step','day:1','--actor','645']),
                         [{'id':'day:1','actor':645,'dc':12,'layer':'work'}])
        self.assertEqual(self.invoke('work',['verify']),[{'layer':'work','receipts':2}])

    def test_layer_dispatch_view_and_guard_before_construction(self):
        factories={x:self.factory(x) for x in ('supply','news')}
        self.assertEqual(self.invoke('news',['--layer','supply','view','--actor','142'],factories=factories),
                         [{'actor':142,'layer':'supply'}])
        with connect(self.db) as c:c.execute('create table news_config(id integer)')
        for layer in ('scheduler','work','story','supply'):
            with self.subTest(layer=layer),contextlib.redirect_stderr(io.StringIO()) as err:
                def forbidden(sources):self.fail('constructed obsolete layer')
                with self.assertRaises(SystemExit):
                    self.invoke(layer,['step','bad'],factories={layer:forbidden})
                self.assertIn('news',err.getvalue())
        self.assertEqual(self.invoke('news',['view','--actor','645']),
                         [{'actor':645,'layer':'news'}])

    def test_install_copies_parent_and_scheduler_dc(self):
        with connect(self.db) as c:before=digest(c)
        target=self.db.with_name('child.db')
        self.assertEqual(self.invoke('story',['install','--base',str(self.db)],db=target),
                         [{'layer':'story','receipts':0}])
        with connect(self.db) as c:self.assertEqual(digest(c),before)
        with self.assertRaises(FileExistsError):
            self.invoke('story',['install','--base',str(self.db)],db=target)
        self.assertEqual(self.invoke('scheduler',['step','check','--actor','7','--dc','19']),
                         [{'id':'check','actor':7,'dc':19,'layer':'scheduler'}])


class SharedOperationTests(unittest.TestCase):
    def test_contact_handlers_nest_and_cancel_only_owned_contact(self):
        with connect(':memory:') as c:
            c.executescript("""
            create table actors(id integer,current_location_id integer,status text);
            insert into actors values(1,3,'active'),(2,3,'active'),(3,4,'active'),(4,null,'active');
            create table story_contacts(interaction integer,actor integer,target integer);
            insert into story_contacts values(10,1,2),(11,1,4);
            create table news_contacts(interaction integer,actor integer,target integer);
            insert into news_contacts values(20,1,2),(21,1,3);
            create table interactions(id integer,status text,resolved_day integer,resolution_summary text);
            insert into interactions values(10,'pending',null,null),(11,'pending',null,null),(20,'pending',null,null),(21,'pending',null,null);
            """)
            def relationship(c,x,y):return (x,y)
            interactions=N(relationship_view=relationship,InteractionResult=lambda *args:args)
            def respond(c,i,day):return interactions.relationship_view(c,1,2)
            interactions._social_response=respond
            relationships=N(relationship_view=relationship)
            with local_contact_responses(interactions,relationships,'news_contacts','news unavailable'):
                with local_contact_responses(interactions,relationships,'story_contacts','story unavailable'):
                    self.assertEqual(interactions._social_response(c,{'id':10},7),(2,1))
                    self.assertEqual(interactions._social_response(c,{'id':20},7),(2,1))
                    self.assertEqual(interactions._social_response(c,{'id':99},7),(1,2))
                    self.assertEqual(interactions._social_response(c,{'id':11},7),(11,'cancelled','undelivered','story unavailable'))
                    self.assertEqual(interactions._social_response(c,{'id':21},7),(21,'cancelled','undelivered','news unavailable'))
            self.assertIs(interactions._social_response,respond)
            self.assertIs(interactions.relationship_view,relationship)
            self.assertEqual([tuple(r) for r in c.execute("select id,resolution_summary from interactions where status='cancelled' order by id")],
                             [(11,'story unavailable'),(21,'news unavailable')])
            with self.assertRaisesRegex(RuntimeError,'fault'):
                with local_contact_responses(interactions,relationships,'news_contacts','x'):
                    raise RuntimeError('fault')
            self.assertIs(interactions._social_response,respond)

    def test_shared_mind_progression_and_trace_receipts(self):
        with connect(':memory:') as c:
            c.executescript("""
            create table explore_minds(actor integer,payload text);
            insert into explore_minds values(1,'{"hours":0}'),(2,'{"hours":0}'),(3,'{"hours":0}');
            create table explore_runs(id text,source integer,recipient integer,site integer,request text,tick integer,result text);
            create table explore_stages(run text,seq integer,stage text,payload text);
            """)
            def awake(ch,h):ch['hours']+=h
            def sleep(ch,h):ch['hours']-=h
            advance_actor_minds(c,4,awake,sleep=sleep,sleep_actor=2,skip_actor=3)
            self.assertEqual([json.loads(r[0])['hours'] for r in c.execute('select payload from explore_minds order by actor')],[2,-2,0])
            stage,finish=exploration_trace(c,'r',1,2,3,{'retry':'o'},48,lambda c:52)
            stage('first',{'value':1});stage('second',{'value':2})
            result=finish('confirmed',objective='o')
            self.assertEqual(result,{'run':'r','status':'confirmed','tick_before':48,'tick_after':52,'objective':'o'})
            self.assertEqual(json.loads(val(c,'select result from explore_runs')),result)
            self.assertEqual([tuple(r) for r in c.execute('select seq,stage from explore_stages')],[(0,'first'),(1,'second')])

    def test_shared_record_outcome_uses_owned_memory_and_clock(self):
        with connect(':memory:') as c:
            c.executescript("""
            create table explore_memory(actor integer,memory blob,sha256 text);
            insert into explore_memory values(1,x'31','a'),(2,x'32','b');
            """)
            def load(prior,path):
                self.assertEqual(tuple(prior),(b'2','b'));return 'loaded'
            def observe(memory,path,clock,**kwargs):
                self.assertEqual((memory,clock),('loaded',0))
                self.assertEqual(kwargs,dict(event_type='action',signature='s',outcome='rejected',positive=False,delay=48,first_link=False))
                path.write_bytes(b'observed');return N(predicted_value=.2)
            def store(c,a,blob):
                self.assertEqual((a,blob),(2,b'observed'));return 'hash'
            runtime=N(load_memory=load,observe_outcome=observe,store_memory=store,clock=lambda c:99)
            link,h=record_actor_outcome(runtime,c,2,event_type='action',signature='s',outcome='rejected',positive=False,delay=48,clock=0,first_link=False)
            self.assertEqual((link.predicted_value,h),(.2,'hash'))

    def test_read_actor_memory_does_not_create_memory_for_absent_actor(self):
        with connect(':memory:') as c:
            c.executescript("create table explore_memory(actor integer,memory blob,sha256 text); insert into explore_memory values(1,x'31','a');")
            seen=[]
            def load(prior,path):
                seen.append(tuple(prior));return 'memory'
            runtime=N(load_memory=load)
            before=digest(c)
            self.assertIsNone(read_actor_memory(runtime,c,2))
            self.assertEqual(read_actor_memory(runtime,c,1),'memory')
            self.assertEqual(seen,[(b'1','a')])
            self.assertEqual(digest(c),before)

    def test_shared_native_worker_adapters_preserve_request_shape(self):
        from rpg_world.upstream import majority_tally, mediation_challenge
        def tally(world,institution,session):
            self.assertEqual(list(world.agents),['1','2','3'])
            self.assertTrue(all(a.alive for a in world.agents.values()))
            self.assertEqual(institution.members,['1','2','3'])
            self.assertEqual(institution.rules,{'decision_rule':'majority'})
            return session.votes
        votes={'1':'yes','2':'no','3':'yes'}
        self.assertEqual(majority_tally(tally,list(votes),votes),votes)
        def create(key,enc,partner,name):
            self.assertEqual((key,partner,name),('rivalry','140','Reeve'))
            return {'step_results':[]}
        def resolve(game,state,attempt):
            self.assertEqual(game.current_character().get_skill('persuasion'),8)
            self.assertEqual((game._consume_invoke_bonus(),attempt),(0,'attempt'))
            state['step_results'].append('success')
        social=N(create_encounter_state=create,resolve_challenge_step=resolve,get_challenge_resolution=lambda state:('full_success','settled'))
        result=mediation_challenge(social,'rivalry',{'type':'challenge','steps':[1,2]},140,'Reeve','Investigator',lambda skill:8,7)
        self.assertEqual(result,{'encounter':'rivalry','steps':['success','success'],'resolution':('full_success','settled')})
        with self.assertRaisesRegex(ValueError,'Not a challenge'):
            mediation_challenge(social,'bad',{'type':'other'},140,'Reeve','Investigator',lambda s:0,7)
