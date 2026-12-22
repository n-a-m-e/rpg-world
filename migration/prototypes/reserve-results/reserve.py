from popsim.resources import Economy
from popsim.primitives import operate,DomainConflict,available
from copy import deepcopy

def reserve(c,actor,seller,buyer,ct,day,before):
 a=str(actor); loc=str(c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]); assert loc==str(c.execute('select location_id from civilian_enterprises where id=?',(buyer,)).fetchone()[0]); e=Economy(); e.positions[a]={'node':loc}; key=f'food:{seller}'; e.holdings[key]={'id':key,'owner':a,'quantity':before[str(seller)]['food'],'resource':'food','location':loc,'carrier':None}; tick=day*48; pid=ct.id
 def op(kind,target,qty,process):
  operate(e,a,process,tick,{'kind':'reserve','version':1,'terms':{'kind':kind,'target':target,'quantity':qty,'start':tick,'end':tick+1}})
 op('time',a,1,pid);op('stock',key,ct.qty,pid)
 failures=[]
 for kind,target,qty in [('time',a,1),('stock',key,e.holdings[key]['quantity'])]:
  old=deepcopy(e.reservations)
  try:op(kind,target,qty,'competing');raise AssertionError('conflict admitted')
  except DomainConflict as ex:failures.append(str(ex));assert old==e.reservations
 assert available(e,key)==before[str(seller)]['food']-ct.qty
 return e,{'actor':actor,'tick':tick,'reservations':deepcopy(e.reservations),'rejected':failures}
