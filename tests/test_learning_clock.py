import time
import unittest
from rpg_world.characters import learning_clock

class LearningClockTests(unittest.TestCase):
    def test_seconds_only(self):
        original = time.time_ns
        with learning_clock(123.5):
            self.assertEqual(time.time(), 123.5)
            self.assertIs(time.time_ns, original)

    def test_both_and_exception_cleanup(self):
        original = time.time, time.time_ns
        with self.assertRaisesRegex(ValueError, 'failure'):
            with learning_clock(123.5, nanoseconds=True):
                self.assertEqual(time.time(), 123.5)
                self.assertEqual(time.time_ns(), 123500000000)
                raise ValueError('failure')
        self.assertEqual((time.time, time.time_ns), original)

    def test_none_and_nested(self):
        with learning_clock(42, nanoseconds=True):
            with learning_clock(None, nanoseconds=True):
                self.assertEqual(time.time(), 42)
            with learning_clock(0):
                self.assertEqual(time.time(), 0)
                self.assertEqual(time.time_ns(), 42000000000)
            self.assertEqual(time.time(), 42)
