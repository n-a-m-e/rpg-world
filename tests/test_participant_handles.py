"""Representation-specific participant constraints."""
import unittest
from rpg_world.population import ExecutionParticipant as P, validate_execution_ownership


class ParticipantHandlesTest(unittest.TestCase):
    def test_valid_handles(self):
        validate_execution_ownership([
            P('background',1,((1,1),),'actor',7),
            P('background',1,((2,2),),'latent',7),
            P('background',1,((3,1000000),),'background',None),
            P('cohort',1,((1,1000000),),'counted',None)])

    def test_invalid_handles_and_membership(self):
        for participant in (
            P('native',0,((1,1),),'actor',None),
            P('native',0,((1,1),),'actor',True),
            P('background',1,((1,1),),'latent',0),
            P('background',1,((1,2),),'latent',7),
            P('native',0,((1,1),(2,2)),'actor',7),
            P('background',1,((1,2),),'background',7),
            P('cohort',1,((1,2),),'counted',7),
            P('native',0,((1,1),),'unknown',None),
            P('cohort',1,((1,1),),'latent',7),
            P('background',1,((1,1),),'counted',None)):
            with self.subTest(participant=participant), self.assertRaises(ValueError):
                validate_execution_ownership([participant])
