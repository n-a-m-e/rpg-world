from aevum.character.decision import score_self_directed_action
import json
out=[]
for h in [10,50,90]:
 for o in [0,100]:
  c={'needs':{'hunger':h,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':o},'activity_preferences':{},'recent_actions':[]}
  acts=[{'name':'Stay safe','action_type':'rest','satisfies':{'safety':30}}, {'name':'Paid expedition','action_type':'train','satisfies':{'hunger':40},'tags':['risk']},{'name':'Help family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
  out.append([h,o,[score_self_directed_action(c,{'day':1,'hour':10},a)['score'] for a in acts]])
print(json.dumps(out))