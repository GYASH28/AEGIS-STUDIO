import unittest
from aegis.flows import validate_flow,select_control
class AuthoredFlow(unittest.TestCase):
    def test_contract(self):
        flow={"initial_text":"0","steps":[{"selector":{"label":"Increment"},"expect_text":"1"}]}
        self.assertEqual(validate_flow(flow),flow)
        candidates=[(1,2,"id","Increment",""),(3,4,"id2","Other","")]
        self.assertEqual(select_control(candidates,{"label":"Increment"}),candidates[0])
        with self.assertRaises(ValueError):select_control(candidates+candidates[:1],{"label":"Increment"})
        with self.assertRaises(ValueError):validate_flow({"initial_text":"0","steps":[{"selector":{"shell":"anything"},"expect_text":"1"}]})
