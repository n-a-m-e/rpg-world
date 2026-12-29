"""Historical seller loyalty and buyer response profiles; trusted upstream inputs."""
import argparse, sys, os, json
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.state import backup
from rpg_world.characters import score_named_actions,supplier_allocation_feedback
from rpg_world.economy import dispatch_trade,buyer_offer_scores,conditional_joint_purchase

def dispatch(merchant,c,buyer,offer,quantity):
 contract=dispatch_trade(c,merchant,buyer,offer,quantity,require_fulfilled=False)
 return c.execute('select status from merchant_trade_contracts where id=?',(contract,)).fetchone()[0]

def finish(c,simulation):
 simulation.advance_connection(c,7)
 return dict(day=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))

def joint_procurement(c,branch,prior,simulation,merchant,civilian,agriculture,NAc,score):
 from migration.consolidated.drama_profiles import social_character,social_tradeoff
 day=simulation.current_day(c)
 loc,good=c.execute('select location_id,good_id from commercial_stock limit 1').fetchone()
 supplier=civilian.create_enterprise(c,'Joint test supplier','merchant_house',location_id=loc,cash=0,owner_actor_id=99)
 stock=agriculture._stock_upsert(c,supplier,loc,good,10,day)
 offer=merchant.create_trade_offer(c,supplier,stock,10,6)
 ents={a:civilian.create_enterprise(c,'Joint test buyer '+str(a),'merchant_house',location_id=loc,cash=30,owner_actor_id=a) for a in (140,645)}
 choices={};contracts=[]
 for actor,partner in [(140,645),(645,140)]:
  n=NAc();n.load(str(prior/f'{branch}-{actor}.json'),apply_decay=False)
  v=n.get_links_for_event(f'cooperate:{partner}')[0].predicted_value
  sc=social_tradeoff(score,day,social_character(57,50,v),action='cooperate')
  choices[actor]=max(sc,key=sc.get)
 contracts=conditional_joint_purchase(c,merchant,choices,ents,offer,5)
 cash=[list(x) for x in c.execute('select id,cash from civilian_enterprises where id in (?,?,?)',(supplier,*ents.values()))]
 stocks=[list(x) for x in c.execute('select enterprise_id,sum(quantity) from commercial_stock where enterprise_id in (?,?,?) and good_id=? group by enterprise_id',(supplier,*ents.values(),good))]
 end=finish(c,simulation)
 assert end['integrity']=='ok' and not end['fk']
 return dict(choices=choices,contracts=contracts,cash=cash,stocks=stocks,**end)


def run_joint(source,p,memory,db,simulation,merchant,civilian,agriculture,NAc,score):
 out={};previous=os.environ.get('CAERNESS_DB_PATH')
 try:
  for branch in ('full','partial'):
   dest=p/(branch+'.db');backup(source/(branch+'.db'),dest)
   os.environ['CAERNESS_DB_PATH']=str(dest)
   with closing(db.connect()) as c,c:
    c.execute('begin immediate')
    out[branch]=joint_procurement(c,branch,memory or source,simulation,merchant,civilian,agriculture,NAc,score)
 finally:
  if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
  else:os.environ['CAERNESS_DB_PATH']=previous
 (p/'results.json').write_text(json.dumps(out,indent=2))
 print(json.dumps(out,indent=2))
 return out


def run(profile,source,p,memory,db,simulation,merchant,civilian,agriculture,NAc,Valence,score_self_directed_action):
 out={}
 for branch,need in [('loyalty',0),('financial_pressure',80)]:
  dest=p/(branch+'.db')
  backup(source if profile=='seller' else source/(branch+'.db'),dest)
  os.environ['CAERNESS_DB_PATH']=str(dest)
  with closing(db.connect()) as c, c:
   if profile=='seller':
    n=NAc();n.load(str(memory),apply_decay=False)
    day=simulation.current_day(c);loc,good=c.execute('select location_id,good_id from commercial_stock limit 1').fetchone(); seller=civilian.create_enterprise(c,'Test trader','merchant_house',location_id=loc,cash=0,owner_actor_id=140); buyers={t:civilian.create_enterprise(c,'Test buyer '+str(t),'merchant_house',location_id=loc,cash=100,owner_actor_id=t) for t in [645,142]};stock=agriculture._stock_upsert(c,seller,loc,good,5,day)
    char={'needs':{'connection':57,'hunger':need},'traits':{'rule_obedience':0},'activity_preferences':{},'recent_actions':[]}
    scores=buyer_offer_scores(lambda ch,w,act:score_self_directed_action(ch,w,act)['score'],char,{'day':day,'hour':10},n,[(645,4),(142,10)])
    # separate loyalty from financial utility: native score uses price-derived need satisfaction; sweep below
    chosen=max(scores);_,t,price=chosen
    offer=merchant.create_trade_offer(c,seller,stock,5,price,metadata={'experiment':'competing buyers'});status=dispatch(merchant,c,buyers[t],offer,5);end=finish(c,simulation)
    out[branch]=dict(scores=scores,chosen=t,price=price,status=status,cash=[list(x) for x in c.execute('select id,cash from civilian_enterprises where id in (?,?,?)',(seller,*buyers.values()))],**end)
   else:
    day=simulation.current_day(c);loc,good=c.execute('select location_id,good_id from commercial_stock where enterprise_id=107').fetchone();alt=civilian.create_enterprise(c,'Alternative supplier','merchant_house',location_id=loc,cash=0,owner_actor_id=99);stock=agriculture._stock_upsert(c,alt,loc,good,10,day);offer=merchant.create_trade_offer(c,alt,stock,10,6);rows=[]
    for actor,ent in [(645,108),(142,109)]:
     qty=c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=?',(ent,good)).fetchone()[0];cash=c.execute('select cash from civilian_enterprises where id=?',(ent,)).fetchone()[0];n=NAc();v=supplier_allocation_feedback(n,Valence,140,qty,5)
     # inventory shortfall mapped to need; alternative procurement and waiting are fixture actions
     char={'needs':{'hunger':max(0,5-qty)*16,'connection':40},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v,'work':50},'recent_actions':[]};actions=[{'name':'wait','action_type':'socialize','satisfies':{'connection':40}},{'name':'buy','action_type':'work','satisfies':{'hunger':40}}];scores=score_named_actions(score_self_directed_action,char,lambda:{'day':day,'hour':10},actions);choice=max(scores,key=scores.get);status=None
     if choice=='buy' and cash>=30:
      merchant.observe_trade_offer(c,ent,actor,offer);status=dispatch(merchant,c,ent,offer,5)
     n.save(str(p/f'{branch}-{actor}.json'),overwrite=True);rows.append(dict(actor=actor,initial_qty=qty,initial_cash=cash,expectation=v,scores=scores,choice=choice,status=status))
    end=finish(c,simulation);out[branch]=dict(actors=rows,cash=[list(x) for x in c.execute('select id,cash from civilian_enterprises where id in (107,108,109,?)',(alt,))],stock=[list(x) for x in c.execute('select enterprise_id,sum(quantity) from commercial_stock where enterprise_id in (107,108,109,?) and good_id=? group by enterprise_id',(alt,good))],**end)
  print(branch,out[branch],flush=True)
 (p/'results.json').write_text(json.dumps(out,indent=2))
 return out

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('profile',choices=['seller','buyer','joint'])
 parser.add_argument('--source',type=Path,required=True,help='Seller source DB or buyer directory containing both seller branch DBs')
 parser.add_argument('--memory',type=Path)
 parser.add_argument('--upstream',type=Path,required=True)
 parser.add_argument('--output',type=Path,required=True)
 args=parser.parse_args()
 if sys.flags.optimize:parser.error('Assertions must be enabled')
 if args.profile=='seller' and not args.memory:parser.error('seller requires --memory')
 args.output.mkdir(parents=True,exist_ok=False)
 sys.path[:0]=[str(args.upstream/x) for x in ('Caerness-master','Maxim-main/src','Aevum-main/src')]
 from engine import db,simulation,merchant,civilian,agriculture
 from maxim.decisions.nac import NAc,Valence
 from aevum.character.decision import score_self_directed_action
 if args.profile=='joint':return run_joint(args.source,args.output.resolve(),args.memory,db,simulation,merchant,civilian,agriculture,NAc,score_self_directed_action)
 run(args.profile,args.source,args.output,args.memory,db,simulation,merchant,civilian,agriculture,NAc,Valence,score_self_directed_action)

if __name__=='__main__':main()
