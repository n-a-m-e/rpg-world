from maxim.decisions.nac import NAc
from maxim.decisions.causal_link import Valence
import json
n=NAc();out=[]
for i in range(40):
 for name,v in [('safe',Valence.POSITIVE if i<20 else Valence.NEGATIVE),('risky',Valence.NEGATIVE if i<20 else Valence.POSITIVE)]:
  l=n.observe(event_type='tool',event_signature=name,outcome_type='result',outcome_signature='result',outcome_valence=v,delta_seconds=1.)
  if i in [0,4,9,19,24,29,39]:out.append([i+1,name,l.predicted_value])
print(json.dumps(out))