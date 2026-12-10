import unittest
from aegis.repair import validate_patch_text
class PatchReview(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_patch_text("--- a/src/Main.java\n+++ b/src/Main.java\n@@ -1 +1 @@\n-old\n+new\n"),["src/Main.java"])
    def test_unsafe(self):
        for p in ("--- a/../secret\n+++ b/../secret\n","--- a/.git/config\n+++ b/.git/config\n","GIT binary patch","--- /dev/null\n+++ b/file"):
            with self.assertRaises(ValueError):validate_patch_text(p)
