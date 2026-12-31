"""Unified authoritative participant validation."""
import unittest
from unittest.mock import patch
from rpg_world import population as p


class UnifiedValidationTest(unittest.TestCase):
    def test_both_verifiers_receive_same_snapshot(self):
        snapshot=[p.ExecutionParticipant('background',1,((1,1000000),),'background',None)]
        with patch.object(p,'universal_execution_participants',return_value=snapshot) as inventory, patch.object(
            p,'verify_execution_handles') as handles, patch.object(
            p,'verify_compressed_execution_membership') as compressed:
            self.assertEqual(p.verify_universal_execution_participants(None),snapshot)
            inventory.assert_called_once_with(None)
            handles.assert_called_once_with(None,snapshot)
            compressed.assert_called_once_with(None,snapshot)
            self.assertIs(handles.call_args.args[1],compressed.call_args.args[1])

    def test_failure_propagates(self):
        for name in ('verify_execution_handles','verify_compressed_execution_membership'):
            with patch.object(p,'verify_execution_handles'), patch.object(
                p,'verify_compressed_execution_membership'), patch.object(
                p,name,side_effect=ValueError('invalid ownership')):
                with self.assertRaisesRegex(ValueError,'invalid ownership'):
                    p.verify_universal_execution_participants(None,[])
