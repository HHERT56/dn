"""Offline checks for free catalogs, downloads, ranking and privacy."""
import base64
import io
import json
import unittest
from contextlib import nullcontext, redirect_stdout
from unittest import mock

from test_dn_cli import dn_sr as sr


class TestFreeSearch(unittest.TestCase):
    def tearDown(self):
        sr.TOR_PORT = 0

    def test_default_skips_indexes_and_udemy(self):
        out = io.StringIO()
        with mock.patch.object(sr, "execute_search_plan", side_effect=AssertionError), \
                mock.patch.object(sr, "catalog", return_value=[
                    ("Python", "https://github.com/microsoft/ML-For-Beginners")]), \
                mock.patch.object(sr, "probe_file", return_value=100), redirect_stdout(out):
            rc = sr.main(["https://www.udemy.com/course/python-bootcamp/",
                          "--source", "microsoft", "--json"])
        self.assertEqual(rc, 0)
        item = json.loads(out.getvalue())["results"][0]
        self.assertTrue(item["free_verified"])
        self.assertEqual(item["method"], "https")
        self.assertTrue(item["url"].startswith("https://codeload.github.com/"))

    def test_login_page_is_not_zip(self):
        with mock.patch.object(sr, "stream_url", return_value=nullcontext(
                (io.BytesIO(b"<html>pay to enroll"), 200))):
            with self.assertRaises(sr.SourceError):
                sr.probe_file("https://example.org/course.zip", "zip")

    def test_mit_expands_and_deduplicates(self):
        root = sr.MIT + "/courses/example/"
        item = dict(source="mit", page=root+"download/", _score=1, _breakdown={})
        pages = [b'<a href="/courses/example/resources/lecture-videos/"><a href="/courses/example/1.mp4">',
                 b'<a href="/courses/example/1.mp4"><a href="/courses/example/2.mp4"><a href="https://other.org/3.mp4">']
        with mock.patch.object(sr, "http_get", side_effect=pages), \
                mock.patch.object(sr, "probe_file", return_value=500):
            result = sr.verify_course(item, "video", True)
        self.assertEqual(result["_urls"], [root+"1.mp4", root+"2.mp4"])
        self.assertEqual(result["files"], 2)
        self.assertEqual(result["size"], 0)

    def test_arabic_query(self):
        self.assertEqual(sr.topic_context(sr.parse_input_context("كورس بايثون مجاني")).cleaned, "python")

    def test_equivalent_hash_encodings(self):
        raw = bytes(range(20))
        mag = sr.make_magnet(base64.b32encode(raw).decode(), "course")
        self.assertEqual(sr.extract_hash_from_magnet(mag), raw.hex())

    def test_duplicate_editions(self):
        items = [dict(name="Python 2024 " + res, method="torrent", _score=score)
                 for res, score in [("720p", 2), ("1080p", 9)]]
        args = sr.build_parser().parse_args(["python"])
        result = sr.organize(items, args)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["alternatives"], 1)
        self.assertEqual(result[0]["_score"], 9)
        args.all_versions = True
        self.assertEqual(len(sr.organize(items, args)), 2)

    def test_no_tor_fallback(self):
        with mock.patch.object(sr.socket, "create_connection", side_effect=OSError), \
                mock.patch.object(sr, "open_search") as search:
            self.assertEqual(sr.main(["python", "--tor"]), 3)
            search.assert_not_called()

    def test_redirects(self):
        self.assertFalse(sr.allowed_redirect(sr.MIT, "https://other.com/file"))
        self.assertFalse(sr.allowed_redirect(sr.MIT, "http://ocw.mit.edu/"))
        self.assertTrue(sr.allowed_redirect("https://archive.org", "https://x.archive.org/file"))

    def test_bad_metadata(self):
        self.assertEqual(sr.decode_torrent(b"d1:ali3eee"), {b"a": [3]})
        for bad in (b"d", b"deinvalid", b"d1:a9:xe", b"l"*60):
            with self.assertRaises(ValueError):
                sr.decode_torrent(bad)

    def test_unverified_auto_blocked(self):
        item = dict(name="Python", _score=80, seeders=100, size=500)
        with mock.patch.object(sr, "execute_search_plan", return_value=([item], set(), [])), \
                mock.patch.object(sr, "hand_to_dn") as launch:
            self.assertEqual(sr.main(["python", "--source", "tpb", "--auto"]), 1)
            launch.assert_not_called()

    def test_udemy_index_aliases_removed(self):
        def results(phrase, use_cache=True):
            return [dict(name=name, magnet=sr.make_magnet("a"*40, name),
                         source="test", seeders=20, size=20000000)
                    for name in ("Python", "U.demy Python")]
        ctx, _, selected = sr.build_search_plan("python", max_queries=1)
        items, failed, _ = sr.execute_search_plan(ctx, selected, sources=[("test", results)], exclude_udemy=True)
        self.assertFalse(failed)
        self.assertFalse(items)
