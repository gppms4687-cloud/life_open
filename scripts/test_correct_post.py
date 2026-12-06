import copy
import json
import tempfile
import unittest
from pathlib import Path
import correct_post as c

M=c.load((c.MANIFESTS/"20261206.json").read_bytes())
class TestCorrection(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(len(c.validate_manifest(M)["posts"]),3)
    def test_duplicate(self):
        m=copy.deepcopy(M); m["posts"].append(m["posts"][0])
        with self.assertRaises(ValueError): c.validate_manifest(m)
    def test_wrong_id(self):
        m=copy.deepcopy(M); m["posts"][0]["post_id"]="12345678901"
        with self.assertRaises(ValueError): c.validate_manifest(m)
    def test_new_post_denied(self):
        m=copy.deepcopy(M); m["mode"]="publish"
        with self.assertRaises(ValueError): c.validate_manifest(m)
    def test_ref_not_pinned(self):
        m=copy.deepcopy(M); m["source_commit"]="main"
        with self.assertRaises(ValueError): c.validate_manifest(m)
    def test_source_host(self):
        self.assertTrue(c.is_official("https://www.kinfa.or.kr/example"))
        self.assertFalse(c.is_official("https://go.kr.example.org/"))
        self.assertFalse(c.is_official("https://www.kinfa.or.kr@evil.example/"))
    def test_real_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"result"
            r=c.build("20261206",path)
            self.assertFalse(r["new_publish_allowed"])
            self.assertFalse(r["naver_write_attempted"])
            self.assertFalse(r["paid_generation_used"])
            self.assertEqual(len(r["posts"]),3)
            self.assertTrue((path/"정정작업.html").is_file())
            for p in r["posts"]:
                assist=(path/p["post_id"]/"edit-assist.html").read_text(encoding="utf-8")
                self.assertIn(p["url"],assist)
                self.assertEqual(assist.count("<img src="),5)
                self.assertIn("문구 복사",assist)
                self.assertNotIn("fetch(",assist)
                self.assertNotIn("XMLHttpRequest",assist)
                self.assertEqual(len(list((path/p["post_id"]).glob("*.png"))),5)
                self.assertEqual(p["status"],"awaiting_editor")
                self.assertTrue(1800<=p["body_chars"]<=2500)
                for f,h in p["files_sha256"].items():
                    self.assertEqual(c.digest((path/p["post_id"]/f).read_bytes()),h)
            with self.assertRaises(FileExistsError): c.build("20261206",path)
if __name__=="__main__": unittest.main()
