import sys,glob,sqlite3,os,json
from pathlib import Path
p=Path(__file__).parent
sys.path[:0]=[glob.glob('/tmp/rpgtest/agrarian-*')[0],'/mnt/data/newtests/Caerness-master']
from simulation import AgrarianSimulation,Institution
from engine import db,simulation,politics
out=[]
for name,tax,rent in [('low',.05,.15),('high',.35,.55)]:
 s=AgrarianSimulation(households=120,seed=7,institution=Institution(tax_rate=tax,rent_share=rent,uprising_threshold=1.1));s.step(50);m=s.metrics();land=sum(h.land for h in s.households)
 dest=p/(name+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect('/mnt/data/chain_next/success.db') as a,sqlite3.connect(dest) as z:a.backup(z)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  pid,initial=c.execute('select id,stability from political_polities order by id limit 1').fetchone();rate=-20*m['uprising_pressure'];politics.add_political_process(c,pid,'stability',rate_per_30_days=rate,threshold=10,cadence_days=30,notes='Agrarian scenario pressure projection');simulation.advance_connection(c,90);final=c.execute('select stability from political_polities where id=?',(pid,)).fetchone()[0];out.append(dict(branch=name,tax=tax,rent=rent,metrics=m,land=land,rate=rate,initial=initial,final=final,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall())))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
