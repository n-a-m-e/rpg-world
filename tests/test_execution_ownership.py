"""Exclusive ownership across compressed participant representations."""
import sqlite3
import unittest
from unittest.mock import patch
from rpg_world import population


class ExecutionOwnershipTest(unittest.TestCase):
    def test_large_disjoint_intervals_and_namespaces(self):
        P=population.ExecutionParticipant
        population.validate_execution_ownership([
            P('background',1,((1,999999999),),'background',None),
            P('background',1,((1000000000,1000000000),),'actor',10),
            P('background',2,((1,1),),'latent',10),
            P('cohort',1,((1,1),),'counted',None)])

    def test_overlapping_owners_rejected_by_inventory(self):
        with sqlite3.connect(':memory:') as c, patch.object(population,'execution_participants',return_value=[
            ('background',1,((500,500),),10)]), patch.object(
            population,'unresolved_background_participants',return_value=[
            ('background',1,((1,1000000),),None)]), patch.object(
            population,'latent_background_participants',return_value=[]):
            with self.assertRaisesRegex(ValueError,'execution ownership'):
                population.universal_execution_participants(c)

    def test_empty_and_internal_overlap(self):
        P=population.ExecutionParticipant
        for intervals in ((),((1,5),(5,9))):
            with self.assertRaises(ValueError):
                population.validate_execution_ownership([
                    P('cohort',1,intervals,'counted',None)])
