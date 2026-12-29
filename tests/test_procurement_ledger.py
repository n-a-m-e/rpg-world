import unittest
from rpg_world.economy import verify_procurement_ledger

class LedgerTests(unittest.TestCase):
    def test_matching_and_mismatching(self):
        balances={'1':{'coin':3,'food':4},'2':{'coin':7,'food':0}}
        class Ledger:
            def balance(self,i,k):return balances[i][k]
        ledger=Ledger()
        verify_procurement_ledger(balances,ledger,str,[1,2])
        verify_procurement_ledger(balances,ledger,str,['1','2'])
        with self.assertRaises(AssertionError):
            verify_procurement_ledger({'1':{'coin':4,'food':4},'2':{'coin':6,'food':0}},ledger,str,[1,2])
        with self.assertRaises(AssertionError):
            verify_procurement_ledger({'1':balances['1']},ledger,str,[1,2])
