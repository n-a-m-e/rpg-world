import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from rpg_world.economy import fulfil_historical_procurement

class FulfilmentTests(unittest.TestCase):
    def test_order_and_identity(self):
        world, contract = object(), SimpleNamespace(id='C-1')
        calls = Mock()
        fulfil_historical_procurement(world, calls.board, contract, '87', calls.check)
        from unittest.mock import call
        self.assertEqual(calls.mock_calls, [call.board.fulfil(world, 'C-1', '87'), call.check(world, calls.board)])
    def test_failure_does_not_validate(self):
        board, check = Mock(), Mock()
        board.fulfil.side_effect = ValueError('not accepted')
        with self.assertRaises(ValueError):
            fulfil_historical_procurement(object(), board, SimpleNamespace(id='C-1'), '87', check)
        check.assert_not_called()
    def test_validation_failure_propagates(self):
        board, check = Mock(), Mock(side_effect=AssertionError('invalid board'))
        with self.assertRaises(AssertionError):
            fulfil_historical_procurement(object(), board, SimpleNamespace(id='C-1'), '87', check)
        board.fulfil.assert_called_once()
