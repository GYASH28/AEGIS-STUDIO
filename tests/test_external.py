import unittest
from aegis.external import parse_junit
class External(unittest.TestCase):
    def test_report(self):
        raw=b'<testsuite tests="999"><testcase name="a"/><testcase name="b"><failure/></testcase><testcase name="c"><skipped/></testcase></testsuite>'
        self.assertEqual(parse_junit(raw)["counts"],{"passed":1,"failed":1,"error":0,"skipped":1})
        with self.assertRaises(ValueError):parse_junit(b"<!DOCTYPE x><testsuite/>")
