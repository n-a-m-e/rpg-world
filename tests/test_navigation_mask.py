import unittest
import numpy as np
from rpg_world.environment import navigation_mask, public_room_mask

class NavigationMaskTests(unittest.TestCase):
    def setUp(self):
        self.layout = {'tiles': [[8, 14, 0], [20, 57, 59]], 'rooms': [
            dict(x=0,y=0,w=1,h=2,room_type='common_room'),
            dict(x=1,y=1,w=2,h=1,room_type='kitchen')]}
    def test_axis_dtype_and_policy(self):
        mask = public_room_mask(self.layout)
        np.testing.assert_array_equal(mask, [[1,1],[1,0],[0,0]])
        self.assertEqual(mask.dtype, np.int16)
    def test_independent_permissions(self):
        np.testing.assert_array_equal(navigation_mask(self.layout,[0]), [[0,0],[1,1],[0,1]])
        np.testing.assert_array_equal(navigation_mask(self.layout,[]), [[1,1],[1,1],[0,1]])
    def test_invalid_index(self):
        with self.assertRaises(IndexError): navigation_mask(self.layout,[2])
    def test_actor_projection_isolation(self):
        from rpg_world.environment import actor_navigation_mask
        rows=[dict(actor=142,room=1,permitted=False),dict(actor=645,room=0,permitted=False),dict(actor=142,room=0,permitted=True)]
        np.testing.assert_array_equal(actor_navigation_mask(self.layout,rows,142),public_room_mask(self.layout))
        np.testing.assert_array_equal(actor_navigation_mask(self.layout,rows,645),navigation_mask(self.layout,[0]))
        np.testing.assert_array_equal(actor_navigation_mask(self.layout,rows,999),navigation_mask(self.layout,[]))
