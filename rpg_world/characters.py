"""Character projections extracted from migration/recovered/story.py."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from .state import data, dump, row, sha, val

def attitude(r):
    """Projection, not an assertion of friendship or inner state beyond Caerness."""
    if r is None:return 'unknown'
    if r['stance']<=-15 or r['trust']<=-15 or r['resentment']>=35:return 'adverse'
    if r['stance']>=20 or r['trust']>=25:return 'favorable'
    return 'neutral'

class Person:
    def __init__(self,id,name):
        self.id=id;self.name=name;self.relationships={};self.siblings=[]
        self.is_captivated_by=[];self.spouse=None;self.love_interest=None
    @property
    def friends(self):return [p for p,a in self.relationships.items() if a=='favorable']
    def dislikes(self,p):return self.relationships.get(p)=='adverse'
    def likes(self,p):return p is self or self.relationships.get(p)=='favorable'

class Town:
    def __init__(self,people,companies=()):
        self.residents=list(people);self.companies=list(companies)
    def businesses_of_type(self,business_type):
        return [v for v in self.companies if type(v).__name__==business_type]

class CharacterOperations:
    def partners(self,c,actor):
        loc=val(c,'select current_location_id from actors where id=?',(actor,))
        return [r[0] for r in c.execute("""select distinct a.id from kinship_links k join actors a on a.id=k.actor_b_id where k.actor_a_id=? and k.ended_day is null and a.current_location_id=? and a.status='active' order by a.id""",(actor,loc))]

    def learn(self,c,action,actor,signature):
        n=self.api.NAc();prior=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'mem.json'
            if prior:
                assert sha(prior[0])==prior[1];p.write_bytes(prior[0]);n.load(str(p),apply_decay=False)
            clock=self.clock(c)*1800
            with patch('time.time',return_value=clock):
                v=n.observe(event_type='action',event_signature=signature,outcome_type='result',outcome_signature='completed',outcome_valence=self.api.Valence.POSITIVE,delta_seconds=0).predicted_value
                n.get_links_for_event(signature)[0].last_observed=clock;n.save(str(p),overwrite=True)
            blob=p.read_bytes()
        h=sha(blob);c.execute('insert into explore_memory values(?,?,?) on conflict(actor) do update set memory=excluded.memory,sha256=excluded.sha256',(actor,blob,h))
        c.execute('insert into sched_learning values(?,?,?,?,?)',(action,actor,signature,v,h));return v

    def reward_need(self,c,actor,need,amount,activity,duration=0.5):
        ch=data(c,'select payload from explore_minds where actor=?',(actor,))
        ch['needs'][need]=round(max(0,ch['needs'][need]-amount),2)
        t=self.clock(c);self.recent(ch,{'day':t//48,'hour':t%48/2},activity,duration)
        c.execute('update explore_minds set payload=? where actor=?',(dump(ch),actor))

    def memory(self,c,actor,source,correct=None):
        n=self.api.NAc();key=f'information-source:{source}'
        prior=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'memory.json'
            if prior:
                assert sha(prior[0])==prior[1];p.write_bytes(prior[0]);n.load(str(p),apply_decay=False)
            links=n.get_links_for_event(key);previous=links[0].predicted_value if links else None
            if correct is None:return previous
            clock=self.clock(c)*1800
            with patch('time.time',return_value=clock):
                v=n.observe(event_type='tool',event_signature=key,outcome_type='result',outcome_signature='report_accuracy',outcome_valence=self.api.Valence.POSITIVE if correct else self.api.Valence.NEGATIVE,delta_seconds=0.).predicted_value
                n.get_links_for_event(key)[0].last_observed=clock
                n.save(str(p),overwrite=True)
            blob=p.read_bytes();c.execute('insert into explore_memory values(?,?,?) on conflict(actor) do update set memory=excluded.memory,sha256=excluded.sha256',(actor,blob,sha(blob)))
        return v

    def memory_bias(self,c,actor,signature,scale):
        prior=row(c,'select memory,sha256 from explore_memory where actor=?',(actor,))
        if prior is None:return 0.0
        assert sha(prior[0])==prior[1];n=self.api.NAc()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'mem.json';p.write_bytes(prior[0]);n.load(str(p),apply_decay=False)
        links=n.get_links_for_event(signature)
        return round(scale*(sum(x.predicted_value for x in links)/len(links)-0.5),5) if links else 0.0

    def score_action(self,character,world,action):
        return self.api.score_self_directed_action(character,world,action)['score']

    def planning_person(self,c,actor):
        ch=data(c,'select payload from explore_minds where actor=?',(actor,))
        person=self.new_person(str(actor))
        person['condition'].update(nourishment=100-ch['needs']['hunger'],rest=100-ch['needs']['fatigue'])
        return person
