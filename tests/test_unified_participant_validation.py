"""Unified authoritative participant validation."""
import unittest
from unittest.mock import patch
from rpg_world import population as p


class UnifiedValidationTest(unittest.TestCase):
    def test_verifiers_receive_same_snapshot(self):
        owners=[('native',0,((7,7),),7)]
        snapshot=[p.ExecutionParticipant('native',0,((7,7),),'actor',7),
                  p.ExecutionParticipant('background',1,((1,1000000),),'background',None)]
        with patch.object(p,'execution_participants',return_value=owners) as census, patch.object(
            p,'universal_execution_participants',return_value=snapshot) as inventory, patch.object(
            p,'verify_execution_handles') as handles, patch.object(
            p,'verify_compressed_execution_membership') as compressed, patch.object(
            p,'verify_living_actor_coverage') as coverage, patch.object(
            p,'verify_living_latent_coverage') as latent:
            result=p.verify_universal_execution_participants(None)
            self.assertEqual(result,snapshot)
            census.assert_called_once_with(None)
            inventory.assert_called_once_with(None,owners=owners)
            self.assertIs(inventory.call_args.kwargs['owners'],owners)
            for verifier in (handles,compressed):
                verifier.assert_called_once_with(None,snapshot,owners=owners)
                self.assertIs(verifier.call_args.args[1],result)
                self.assertIs(verifier.call_args.kwargs['owners'],owners)
            for verifier in (coverage,latent):
                verifier.assert_called_once_with(None,snapshot)
                self.assertIs(verifier.call_args.args[1],result)

    def test_failure_propagates(self):
        for name in ('verify_execution_handles','verify_compressed_execution_membership','verify_living_actor_coverage','verify_living_latent_coverage'):
            with self.subTest(verifier=name), patch.object(p,'execution_participants',return_value=[]), patch.object(
                p,'verify_execution_handles'), patch.object(p,'verify_compressed_execution_membership'), patch.object(
                p,'verify_living_actor_coverage'), patch.object(p,'verify_living_latent_coverage'), patch.object(p,name,side_effect=ValueError('invalid ownership')):
                with self.assertRaisesRegex(ValueError,'invalid ownership'):
                    p.verify_universal_execution_participants(None,[])
