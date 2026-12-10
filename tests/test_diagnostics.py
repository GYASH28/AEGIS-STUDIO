import unittest
from aegis.diagnostics import parse_framestats,parse_meminfo,parse_density,accessibility_hints
class Diagnostics(unittest.TestCase):
    def test_frames(self):
        raw="""---PROFILEDATA---
Flags,IntendedVsync,FrameDeadline,FrameCompleted,
0,1000000000,1016666667,1010000000,
0,1020000000,1036666667,1040000000,
1,1020000000,1036666667,1040000000,
0,0,0,9223372036854775807,
---PROFILEDATA---"""
        r=parse_framestats(raw)
        self.assertEqual(r["sampled_count"],2);self.assertEqual(r["p50_ms"],15)
        self.assertEqual(r["p95_ms"],20);self.assertEqual(r["missed_deadlines"],1)
        self.assertEqual(parse_framestats("unavailable")["status"],"unavailable")
    def test_memory_density(self):
        self.assertEqual(parse_meminfo("TOTAL PSS: 12,345")["pss_kib"],12345)
        self.assertIsNone(parse_meminfo("no data")["pss_kib"])
        self.assertEqual(parse_density("Physical density: 420\nOverride density: 320"),320)
    def test_a11y(self):
        raw=b'<hierarchy><node package="com.example.app" clickable="true" enabled="true" bounds="[0,0][20,20]"/></hierarchy>'
        self.assertEqual(len(accessibility_hints(raw,"com.example.app",160)),2)
        self.assertEqual(accessibility_hints(raw,"com.other",160),[])
        raw=b'<hierarchy><node package="com.example.app" clickable="true" enabled="true" bounds="[0,0][100,100]"><node text="Save"/></node></hierarchy>'
        self.assertEqual(accessibility_hints(raw,"com.example.app",160),[])
