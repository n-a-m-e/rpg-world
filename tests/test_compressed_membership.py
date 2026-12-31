"""Compressed membership verification without identity expansion."""
import unittest
from unittest.mock import patch
from rpg_world import population as p


class CompressedMembershipTest(unittest.TestCase):
    def test_exact_membership_and_partition_independence(self):
        P=p.ExecutionParticipant
        with patch.object(p,'execution_participants',return_value=[
            ('cohort',1,((1,5),),None),('native',0,((7,7),),7)]), patch.object(
            p,'unresolved_background_participants',return_value=[
            ('background',1,((1,1000000000),),None)]):
            cohort=P('cohort',1,((1,5),),'counted',None)
            background=P('background',1,((1,1000000000),),'background',None)
            p.verify_compressed_execution_membership(None,[cohort,background])
            p.verify_compressed_execution_membership(None,[cohort,
                P('background',1,((1,5),),'background',None),
                P('background',1,((6,1000000000),),'background',None)])
            for invalid in ([cohort],[background],
                [cohort,P('background',1,((2,1000000000),),'background',None)],
                [cohort,P('background',1,((1,1000000001),),'background',None)],
                [cohort,P('background',2,((1,1000000000),),'background',None)]):
                with self.assertRaisesRegex(ValueError,'authoritative population'):
                    p.verify_compressed_execution_membership(None,invalid)
