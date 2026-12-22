import json
from game.identity_evidence import transmitted_subject_account,description_match_score,subject_account_conflict_read
appearance={'build':'slender','complexion':'pale','eye_color':'green','hair':{'color':'black','length':'long','texture':'straight','style':'braid'},'worn_items':[{'slot':'outer','label':'cloak','color':'blue','item_id':'secret-1','emblem':'oak'}]}
a={'identification':'recognized','suspect_eid':140,'presented_name':'Witness-known person','identity_confidence':.9,'description':appearance,'observation':{'quality':.9}}
b={**a,'suspect_eid':142,'presented_name':'Other person','description':{**appearance,'build':'broad','complexion':'dark','eye_color':'brown','hair':{'color':'red'}}}
reports=[transmitted_subject_account(a,channel='rumor',source_eid=99,confidence=.9,propagation_depth=d,corruption_kind='actor_blur' if d==4 else '') for d in range(1,5)]
print(json.dumps({'original':a,'conflicting':b,'reports':reports,'conflict':subject_account_conflict_read(a,b),'similarity':description_match_score(appearance,b['description'])}))
