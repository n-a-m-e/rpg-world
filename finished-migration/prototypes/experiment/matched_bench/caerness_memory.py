from engine.memory import retention_days
import json
print(json.dumps([retention_days(99,'trade-betrayal',s) for s in [1,2,3,4,5]]))