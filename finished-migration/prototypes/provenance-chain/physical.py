import json,sys
from game.system_support.item_provenance_runtime import stamp_item_provenance,item_entitlement_for_actor
owner,context=json.loads(sys.argv[1]);item={'owner_eid':owner,'owner_tag':'private' if owner else 'scene'}
item['metadata']=stamp_item_provenance(None,item,source_context=context)
print(json.dumps(item_entitlement_for_actor(None,140,item)))
