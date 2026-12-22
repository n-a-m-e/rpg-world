import math
import random
from datetime import datetime
from rumor_engine import Rumor
from memory_core import MemoryNode

random.seed(42)
clock = datetime(2000, 1, 1)
truth = MemoryNode('A merchant left', (0, 0), ['merchant'], ['witnessed'], event_id='event-1', timestamp=clock)
origin = Rumor('A merchant might return', 'witness', (0, 0), source_memory=truth, rumor_id='rumor-1', timestamp_created=clock)
heard = origin.spread('witness', 'listener', mutation_chance=0)
assert heard.heard_by == {'witness', 'listener'}
assert origin.heard_by == {'witness'}
assert heard.source_memory is truth and heard.timestamp_created == clock
assert heard.spread_count == 1 and heard.content == origin.content
heard.decay(time_passed_hours=24)
assert math.isclose(heard.confidence_level, math.exp(-0.05 * 24))
assert origin.confidence_level == 1.0
assert truth.description == 'A merchant left'
print('PASS: transmission, listener isolation, provenance, explicit clock, confidence decay')
