"""Typed participant inventory qualification."""
import unittest
from unittest.mock import patch
from rpg_world import population


class UniversalParticipantsTest(unittest.TestCase):
    def test_distinct_handles_and_permanent_membership(self):
        with patch.object(population,'execution_participants',return_value=[
            ('native',0,((10,10),),10),('cohort',3,((1,5),),None)]), patch.object(
            population,'unresolved_background_participants',return_value=[
            ('background',2,((1,8),),None)]), patch.object(
            population,'latent_background_participants',return_value=[
            ('background',2,((9,9),),10)]):
            result=population.universal_execution_participants(None)
        P=population.ExecutionParticipant
        self.assertEqual(result,[P('background',2,((1,8),),'background',None),
            P('background',2,((9,9),),'latent',10),
            P('cohort',3,((1,5),),'counted',None),
            P('native',0,((10,10),),'actor',10)])
