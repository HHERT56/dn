"""Unit tests for dn-cli (dn-sr, dn-drm, dn-udemy, dn, install.sh)."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import shutil
import sqlite3
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_script_module(name: str, rel_path: str):
    path = str(REPO_ROOT / rel_path)
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


dn_sr = load_script_module("dn_sr_mod", "bin/dn-sr")
dn_drm = load_script_module("dn_drm_mod", "bin/dn-drm")
dn_udemy = load_script_module("dn_udemy_mod", "bin/dn-udemy")
dn_cn = load_script_module("dn_cn_mod", "bin/dn-cn")
dn_proxy = load_script_module("dn_proxy_mod", "bin/dn-proxy")


class TestDnSrExpansionAndRanking(unittest.TestCase):
    def test_generates_over_100_unique_candidates_across_query_types(self):
        queries = [
            "go",
            "python",
            "The Complete Python Bootcamp From Zero to Hero in Python",
            "https://www.udemy.com/course/the-web-developer-bootcamp/",
            "C++ Data Structures & Algorithms by Scott Barrett",
            "Node.js REST API 2025",
            "Docker and Kubernetes Complete Guide",
            "ethical hacking pentest",
        ]
        for q in queries:
            with self.subTest(query=q):
                ctx, all_ranked, selected = dn_sr.build_search_plan(q, max_queries=8)
                self.assertTrue(ctx.cleaned)
                self.assertGreaterEqual(
                    len(all_ranked), 100, f"expected >=100 candidates for {q!r}, got {len(all_ranked)}"
                )
                keys = [c.text.lower() for c in all_ranked]
                self.assertEqual(len(keys), len(set(keys)), f"duplicate candidate texts for {q!r}")
                self.assertEqual(len(selected), 8)
                self.assertTrue(all(c.selected for c in selected))

    def test_udemy_url_slug_and_pinning(self):
        url = "https://www.udemy.com/course/100-days-of-code-123456/"
        ctx, all_ranked, selected = dn_sr.build_search_plan(url, max_queries=6)
        self.assertTrue(ctx.is_udemy_url)
        self.assertNotIn("123456", ctx.cleaned)
        self.assertTrue(any("udemy" in c.tokens for c in selected))
        self.assertGreaterEqual(len(all_ranked), 100)

    def test_mmr_diversity_and_short_core_selection(self):
        long_q = "The Complete Full-Stack Web Development Bootcamp Modern Edition 2026"
        _ctx, _all, selected = dn_sr.build_search_plan(long_q, max_queries=8)
        self.assertTrue(any(2 <= len(c.core_tokens) <= 3 for c in selected))
        unique_strats = {c.strategy for c in selected}
        self.assertGreaterEqual(len(unique_strats), 3)

    def test_score_item_v2_word_boundaries_and_cpp(self):
        ctx_go = dn_sr.parse_input_context("go")
        it_bad = {"name": "Google Workspace Admin Guide", "seeders": 50, "size": 2_000_000_000}
        it_good = {"name": "Go Programming Complete Course Udemy 2025", "seeders": 20, "size": 2_000_000_000}
        sc_bad, bd_bad = dn_sr.score_item_v2(it_bad, ctx_go)
        sc_good, bd_good = dn_sr.score_item_v2(it_good, ctx_go)
        self.assertGreater(sc_good, sc_bad)
        self.assertEqual(bd_bad["coverage"], 0.0)
        self.assertGreater(bd_good["coverage"], 20.0)

        ctx_cpp = dn_sr.parse_input_context("c++ data structures")
        it_cpp = {"name": "Mastering Data Structures using C++ Udemy 2025", "seeders": 15, "size": 1_500_000_000}
        sc_cpp, bd_cpp = dn_sr.score_item_v2(it_cpp, ctx_cpp)
        self.assertGreater(bd_cpp["coverage"], 20.0)
        self.assertGreater(sc_cpp, 45.0)

    def test_spam_and_tiny_size_penalties_vs_book_query(self):
        ctx_course = dn_sr.parse_input_context("python bootcamp")
        it_spam = {"name": "python bootcamp keygen setup.exe", "seeders": 100, "size": 500_000}
        _sc_spam, bd_spam = dn_sr.score_item_v2(it_spam, ctx_course)
        self.assertLess(bd_spam["penalty"], -30.0)

        ctx_book = dn_sr.parse_input_context("python bootcamp pdf book")
        it_book = {"name": "Python Bootcamp Handbook PDF", "seeders": 10, "size": 4_000_000}
        _sc_book, bd_book = dn_sr.score_item_v2(it_book, ctx_book)
        self.assertEqual(bd_book["penalty"], 0.0)

    def test_dedup_and_consensus_bonus(self):
        h = "a" * 40
        mag = dn_sr.make_magnet(h, "Python Course")
        ctx = dn_sr.parse_input_context("python bootcamp")
        raw = [
            {"name": "Python Bootcamp", "magnet": mag, "seeders": 5, "size": 1_000_000_000, "source": "TPB", "_query": "python bootcamp"},
            {"name": "Python Bootcamp Complete Udemy 2025", "magnet": mag, "seeders": 25, "size": 1_200_000_000, "source": "Solid", "_query": "python bootcamp udemy"},
        ]
        merged = dn_sr.merge_and_rank_results(raw, ctx)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["seeders"], 25)
        self.assertEqual(merged[0]["size"], 1_200_000_000)
        self.assertEqual(merged[0]["source"], "Solid+TPB")
        self.assertGreater(merged[0]["_breakdown"]["consensus"], 0.0)

    def test_make_magnet_validation_and_encoding(self):
        self.assertIsNone(dn_sr.make_magnet("invalid-hash", "test"))
        self.assertIsNone(dn_sr.make_magnet("", "test"))
        h_hex = "0123456789abcdef" * 2 + "01234567"
        mag = dn_sr.make_magnet(h_hex, "Course A&B")
        assert mag is not None
        self.assertIn(f"urn:btih:{h_hex}", mag)
        self.assertIn("dn=Course%20A%26B", mag)
        self.assertIn("&tr=udp%3A%2F%2F", mag)
        h_b32 = "A" * 32
        self.assertIsNotNone(dn_sr.make_magnet(h_b32, "B32 Course"))

    def test_parsers(self):
        # TPB
        self.assertEqual(dn_sr._tpb_parse({}), [])
        self.assertEqual(dn_sr._tpb_parse([{"id": "0", "name": "No results returned"}]), [])
        parsed = dn_sr._tpb_parse([{
            "id": "123", "name": "Python &amp; Django", "info_hash": "b" * 40,
            "seeders": "12", "size": "500000000",
        }])
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["name"], "Python & Django")
        self.assertEqual(parsed[0]["seeders"], 12)

        # Solid
        self.assertIsNone(dn_sr._solid_items({"error": "bad"}))
        self.assertEqual(len(dn_sr._solid_items({"results": [{"title": "x"}]})), 1)
        self.assertEqual(len(dn_sr._solid_items([{"title": "y"}])), 1)

        # 1337x
        html = '<a href="/torrent/42/Python-Bootcamp/">Python Bootcamp</a>'
        links = dn_sr._x1337_links(html)
        self.assertEqual(links, [("/torrent/42/Python-Bootcamp/", "42", "Python-Bootcamp")])
        page = '<h1> <span>Python</span> Bootcamp &amp; Labs </h1>'
        self.assertEqual(dn_sr._x1337_title(page, "fallback-slug"), "Python Bootcamp & Labs")

    def test_circuit_breaker_and_early_stop(self):
        dn_sr.reset_runtime_state(use_cache=False)
        calls = {"fail": 0, "ok": 0}

        def failing_source(phrase, use_cache=True):
            calls["fail"] += 1
            raise dn_sr.SourceError("down")

        def good_source(phrase, use_cache=True):
            calls["ok"] += 1
            h_base = f"{calls['ok']:02x}"
            return [
                {
                    "name": f"Python Bootcamp Udemy 2026 Part {i} {calls['ok']}",
                    "magnet": dn_sr.make_magnet((h_base + f"{i:02x}") * 10, f"P{i}"),
                    "seeders": 30,
                    "size": 2_000_000_000,
                    "source": "oksrc",
                }
                for i in range(4)
            ]

        dn_sr._SOURCE_GUARDS["badsrc"] = dn_sr.SourceGuard(min_interval=0.0, fail_threshold=2)
        dn_sr._SOURCE_GUARDS["oksrc"] = dn_sr.SourceGuard(min_interval=0.0, fail_threshold=3)

        ctx, _all, selected = dn_sr.build_search_plan("python bootcamp", max_queries=8)
        items, failed, executed = dn_sr.execute_search_plan(
            ctx,
            selected,
            workers=2,
            use_cache=False,
            early_stop=True,
            early_stop_hits=6,
            early_stop_min_queries=2,
            sources=[("badsrc", failing_source), ("oksrc", good_source)],
        )
        self.assertEqual(calls["fail"], 2, "circuit breaker should stop hitting badsrc after 2 failures")
        self.assertLess(len(executed), 8, "early stop should trigger before running all 8 queries")
        self.assertIn("badsrc", failed)
        self.assertGreaterEqual(len(items), 6)

    def test_all_sources_down_vs_zero_hits_exit_codes(self):
        with mock.patch.object(dn_sr, "SOURCES", [("tpb", mock.Mock(side_effect=dn_sr.SourceError("down")))]):
            rc = dn_sr.main(["python bootcamp", "--source", "tpb", "--max-queries", "2", "--list-only"])
            self.assertEqual(rc, 3)

        with mock.patch.object(dn_sr, "SOURCES", [("tpb", lambda p, use_cache=True: [])]):
            rc = dn_sr.main(["python bootcamp", "--source", "tpb", "--max-queries", "2", "--list-only"])
            self.assertEqual(rc, 1)

    def test_cli_plan_only_json(self):
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "bin/dn-sr"), "python bootcamp", "--plan-only", "--json", "--max-queries", "6"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertGreaterEqual(data["candidates_total"], 100)
        self.assertEqual(data["candidates_selected"], 6)
        self.assertEqual(len(data["selected"]), 6)


class TestDnDrmFixes(unittest.TestCase):
    def test_chromium_cookie_dbs_includes_snap_and_flatpak(self):
        with tempfile.TemporaryDirectory() as td:
            snap_db = Path(td) / "snap/chromium/common/chromium/Default/Cookies"
            flat_db = Path(td) / ".var/app/org.chromium.Chromium/config/chromium/Profile 1/Cookies"
            snap_db.parent.mkdir(parents=True)
            flat_db.parent.mkdir(parents=True)
            snap_db.write_bytes(b"")
            flat_db.write_bytes(b"")
            with mock.patch.object(dn_drm, "expand_path", lambda p: str(Path(td) / p.removeprefix("~/"))):
                dbs = dn_drm.chromium_cookie_dbs("chromium")
            self.assertIn(str(snap_db), dbs)
            self.assertIn(str(flat_db), dbs)
            # Default profile sorted before Profile 1
            self.assertEqual(dbs[0], str(snap_db))

    def test_read_browser_cookies_uses_safe_bundle_and_cleans_wal(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "cookies.sqlite"
            conn = sqlite3.connect(str(db))
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("CREATE TABLE moz_cookies (host TEXT, name TEXT, value TEXT)")
            conn.execute("INSERT INTO moz_cookies VALUES ('.example.com', 'sid', 'tok123')")
            conn.commit()
            # Keep conn open briefly so WAL sidecar exists during copy
            with mock.patch.object(dn_drm, "firefox_cookie_dbs", return_value=[str(db)]):
                got = dn_drm.read_browser_cookies("firefox", "example.com")
            conn.close()
            self.assertEqual(got.get("sid"), "tok123")
            # Source dir untouched and no leftover dn-drm-ck files inside td
            self.assertEqual(list(Path(td).glob("dn-drm-ck-*")), [])

    def test_no_tempfile_mktemp_in_dn_drm(self):
        src = (REPO_ROOT / "bin/dn-drm").read_text(encoding="utf-8")
        self.assertNotIn("tempfile.mktemp", src)
        self.assertIn("has_drm = False", src)
        self.assertIn("grouped_items.append((base, [(path, info)]))", src)
        self.assertIn("max(0, int(cookie.get(\"expires\") or 0))", src)
        self.assertIn("os.chmod(out_path, 0o600)", src)


class TestDnUdemyFixes(unittest.TestCase):
    def test_write_netscape_cookies_sets_0600(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "cookies.txt"
            dn_udemy.write_netscape_cookies(str(out), {"access_token": "secret"})
            mode = stat.S_IMODE(out.stat().st_mode)
            self.assertEqual(mode, 0o600)
            self.assertIn("access_token\tsecret", out.read_text(encoding="utf-8"))

    def test_firefox_cookies_fallback_cleans_up_temp_bundle(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "cookies.sqlite"
            out = Path(td) / "out.txt"
            conn = sqlite3.connect(str(db))
            conn.execute("CREATE TABLE moz_cookies (host TEXT, name TEXT, value TEXT)")
            conn.execute("INSERT INTO moz_cookies VALUES ('.udemy.com', 'client_id', 'abc')")
            conn.commit()
            conn.close()
            with mock.patch.object(dn_udemy, "browser_cookie_db", return_value=str(db)):
                ok = dn_udemy.firefox_cookies_fallback(str(out))
            self.assertTrue(ok)
            self.assertFalse(Path(str(out) + ".sqlite").exists())
            self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)

    def test_plugin_lookup_and_tmp_cookie_cleanup_in_source(self):
        src = (REPO_ROOT / "bin/dn-udemy").read_text(encoding="utf-8")
        self.assertIn("/usr/local/share/dn-cli/plugins", src)
        self.assertIn("~/.local/share/dn-cli/plugins", src)
        # Ensure mkstemp appears after `try:` in main()
        main_idx = src.index("def main(")
        main_src = src[main_idx:]
        self.assertLess(main_src.index("try:"), main_src.index("tempfile.mkstemp"))


class TestBashAndPackaging(unittest.TestCase):
    def test_bash_syntax_ok(self):
        for rel in ("install.sh", "bin/dn"):
            proc = subprocess.run(["bash", "-n", str(REPO_ROOT / rel)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"bash -n failed for {rel}: {proc.stderr}")

    def test_dn_sr_dispatch_and_guards(self):
        dn_src = (REPO_ROOT / "bin/dn").read_text(encoding="utf-8")
        self.assertIn("get_dn_sr_bin()", dn_src)
        self.assertIn("sr|search)", dn_src)
        self.assertNotIn('$(cat "$LATEST_FILE")', dn_src)
        self.assertIn("# 6) YouTube video file matching video ID in OUT_DIR", dn_src)

        # Dispatch test using bin/dn sr with --plan-only --json (isolated HOME)
        with tempfile.TemporaryDirectory() as td:
            env = {**os.environ, "HOME": td, "XDG_CONFIG_HOME": str(Path(td) / ".config")}
            proc = subprocess.run(
                [str(REPO_ROOT / "bin/dn"), "sr", "python bootcamp", "--plan-only", "--json", "--max-queries", "5"],
                capture_output=True, text=True, check=False, env=env,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["candidates_selected"], 5)
        self.assertGreaterEqual(payload["candidates_total"], 100)

    def test_install_sh_installs_only_dn_public_command(self):
        inst = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn('"$REPO_DIR/bin/dn" /usr/local/bin/dn', inst)
        self.assertIn("install -d -m 0755 /usr/local/share/dn-cli/bin", inst)
        self.assertIn("for helper in dn-proxy dn-drm dn-udemy dn-sr dn-cn dn-coure", inst)
        self.assertIn('"/usr/local/share/dn-cli/bin/$helper"', inst)
        self.assertIn("for legacy in dn-drm dn-udemy dn-sr dn-cn dn-coure", inst)
        self.assertNotIn('"$REPO_DIR/bin/dn-sr" /usr/local/bin/dn-sr', inst)
        self.assertNotIn("ln -sf /usr/local/bin/dn-sr /usr/local/bin/dn-coure", inst)

    def test_dn_resolves_internal_helpers_from_libexec(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            public_dir = root / "prefix" / "bin"
            libexec = root / "prefix" / "share" / "dn-cli" / "bin"
            home = root / "home"
            public_dir.mkdir(parents=True)
            libexec.mkdir(parents=True)
            home.mkdir()
            shutil.copy2(REPO_ROOT / "bin/dn", public_dir / "dn")
            for name in ("dn-proxy", "dn-sr", "dn-drm", "dn-udemy", "dn-cn", "dn-coure"):
                shutil.copy2(REPO_ROOT / "bin" / name, libexec / name)
            env = {
                **os.environ,
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(home / ".config"),
            }
            proc = subprocess.run(
                [str(public_dir / "dn"), "sr", "python bootcamp", "--plan-only", "--json", "--max-queries", "5"],
                capture_output=True, text=True, check=False, env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["candidates_selected"], 5)
            proc_udemy = subprocess.run(
                [str(public_dir / "dn"), "udemy", "--help"],
                capture_output=True, text=True, check=False, env=env,
            )
            self.assertEqual(proc_udemy.returncode, 0, proc_udemy.stderr)
            self.assertIn("usage", proc_udemy.stdout.lower())
            proc_drm = subprocess.run(
                [str(public_dir / "dn"), "drm", "--help"],
                capture_output=True, text=True, check=False, env=env,
            )
            self.assertEqual(proc_drm.returncode, 0, proc_drm.stderr)
            self.assertIn("--inspect", proc_drm.stdout)
            proc_cn = subprocess.run(
                [str(public_dir / "dn"), "cn", "--help"],
                capture_output=True, text=True, check=False, env=env,
            )
            self.assertEqual(proc_cn.returncode, 0, proc_cn.stderr)
            self.assertIn("Cinemana", proc_cn.stdout)

    def test_dn_help_lists_all_features_under_single_command(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            cfg = home / ".config" / "aria2"
            cfg.mkdir(parents=True)
            (cfg / "lang").write_text("en\n", encoding="utf-8")
            env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")}
            proc = subprocess.run(
                [str(REPO_ROOT / "bin/dn"), "--help"],
                capture_output=True, text=True, check=False, env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            for needle in ("Command: dn", "dn video", "dn audio", "dn file",
                           "dn site", "dn drm", "dn udemy", "dn cn", "dn sr",
                           "dn update", "dn lang", "dn spotify", "dn config site",
                           "dn get"):
                self.assertIn(needle, proc.stdout)

    def test_dn_drm_forwards_options_to_helper(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            public_dir = root / "public"
            libexec = root / "libexec"
            home = root / "home"
            public_dir.mkdir()
            libexec.mkdir()
            home.mkdir()
            cfg = home / ".config" / "aria2"
            cfg.mkdir(parents=True)
            (cfg / "lang").write_text("en\n", encoding="utf-8")
            shutil.copy2(REPO_ROOT / "bin/dn", public_dir / "dn")
            stub = libexec / "dn-drm"
            stub.write_text("#!/usr/bin/env bash\nprintf 'ARGS:%s\\n' \"$*\"\n", encoding="utf-8")
            stub.chmod(0o755)
            env = {
                **os.environ,
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(home / ".config"),
                "DN_LIBEXEC_DIR": str(libexec),
            }
            proc = subprocess.run(
                [str(public_dir / "dn"), "drm", "--inspect", "https://example.invalid/watch"],
                capture_output=True, text=True, check=False, env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("ARGS:--inspect https://example.invalid/watch", proc.stdout)

    def test_dn_drm_plain_url_runs_session_and_passes_format(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            public_dir = root / "public"
            libexec = root / "libexec"
            home = root / "home"
            public_dir.mkdir()
            libexec.mkdir()
            home.mkdir()
            cfg = home / ".config" / "aria2"
            cfg.mkdir(parents=True)
            (cfg / "lang").write_text("en\n", encoding="utf-8")
            shutil.copy2(REPO_ROOT / "bin/dn", public_dir / "dn")
            stub = libexec / "dn-drm"
            stub.write_text("#!/usr/bin/env bash\nprintf 'ARGS:%s\\n' \"$*\"\n", encoding="utf-8")
            stub.chmod(0o755)
            env = {
                **os.environ,
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(home / ".config"),
                "DN_LIBEXEC_DIR": str(libexec),
            }
            proc = subprocess.run(
                [str(public_dir / "dn"), "drm", "https://example.invalid/watch", "720"],
                capture_output=True, text=True, check=False, env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("--format 720", proc.stdout)
            self.assertIn("https://example.invalid/watch", proc.stdout)
            sessions = [p for p in (cfg / "sessions").iterdir() if p.is_dir()]
            self.assertEqual(sessions, [])


class _TestMediaHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        return

    def do_HEAD(self):
        self._serve(head=True)

    def do_GET(self):
        self._serve(head=False)

    def _send(self, code, body=b"", headers=None, head=False):
        self.send_response(code)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head and body:
            try:
                self.wfile.write(body)
            except OSError:
                pass

    def _serve(self, head=False):
        srv = self.server
        srv.requests.append((self.command, self.path, self.headers.get("Range")))
        if self.path == "/old":
            self._send(403, b"", head=head)
            return
        data = srv.data
        mode = srv.mode
        ctype = srv.content_type
        if mode == "html":
            self._send(200, b"<html><body>blocked</body></html>", {"Content-Type": "text/html"}, head=head)
            return
        rng = self.headers.get("Range")
        if mode == "ignore_range":
            rng = None
        if mode == "truncate_once" and rng is None and getattr(srv, "truncated", 0) == 0:
            srv.truncated = 1
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if not head:
                try:
                    self.wfile.write(data[: max(1, len(data) // 2)])
                    self.wfile.flush()
                except OSError:
                    pass
                self.close_connection = True
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            return
        if not rng:
            self._send(200, data, {"Content-Type": ctype, "Accept-Ranges": "bytes"}, head=head)
            return
        spec = rng[6:].strip() if rng.startswith("bytes=") else ""
        spec = spec.split(",")[0].strip()
        start = 0
        end = None
        valid = False
        if spec.endswith("-"):
            prefix = spec[:-1]
            if prefix.isdigit():
                start = int(prefix)
                valid = True
        elif "-" in spec:
            a, b = spec.split("-", 1)
            if a.isdigit() and (b.isdigit() or b == ""):
                start = int(a)
                end = int(b) if b.isdigit() else None
                valid = True
        if not valid:
            self._send(200, data, {"Content-Type": ctype}, head=head)
            return
        if mode == "bad_range_once" and getattr(srv, "bad_range", 0) == 0 and start < len(data):
            srv.bad_range = 1
            shifted = start + 1
            stop = len(data) if end is None else min(len(data), end + 1)
            body = data[shifted:stop]
            self._send(206, body, {
                "Content-Type": ctype,
                "Content-Range": f"bytes {shifted}-{len(data) - 1}/{len(data)}",
            }, head=head)
            return
        if start >= len(data):
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{len(data)}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        stop = len(data) if end is None else min(len(data), end + 1)
        body = data[start:stop]
        self._send(206, body, {
            "Content-Type": ctype,
            "Content-Range": f"bytes {start}-{stop - 1}/{len(data)}",
            "Accept-Ranges": "bytes",
        }, head=head)


class TestDnProxyHelper(unittest.TestCase):
    def _start_server(self, data, content_type="text/plain"):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _TestMediaHandler)
        srv.data = data
        srv.mode = "normal"
        srv.content_type = content_type
        srv.requests = []
        srv.truncated = 0
        srv.bad_range = 0
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def _fake_tools(self, root: Path, curl_ok: bool, ytdlp_ok: bool):
        bindir = root / "bin"
        bindir.mkdir(parents=True, exist_ok=True)
        curl = bindir / "curl"
        curl.write_text(
            "#!/usr/bin/env bash\n"
            "proxy=''\n"
            "while [[ $# -gt 0 ]]; do\n"
            "  if [[ \"$1\" == \"--proxy\" ]]; then proxy=\"$2\"; shift 2; continue; fi\n"
            "  shift\n"
            "done\n"
            + ("if [[ -n \"$proxy\" ]]; then printf '200'; exit 0; fi\nexit 7\n" if curl_ok else "exit 7\n"),
            encoding="utf-8",
        )
        curl.chmod(0o755)
        ytdlp = bindir / "yt-dlp"
        ytdlp.write_text(
            "#!/usr/bin/env bash\n"
            "proxy=''\n"
            "while [[ $# -gt 0 ]]; do\n"
            "  if [[ \"$1\" == \"--proxy\" ]]; then proxy=\"$2\"; shift 2; continue; fi\n"
            "  shift\n"
            "done\n"
            + ("if [[ -z \"$proxy\" ]]; then exit 1; fi\nprintf 'abc123\\n'\nexit 0\n" if ytdlp_ok else "exit 1\n"),
            encoding="utf-8",
        )
        ytdlp.chmod(0o755)
        return bindir

    def _run_helper(self, env, *args, timeout=30):
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "bin/dn-proxy"), *args],
            capture_output=True, text=True, check=False, env=env, timeout=timeout,
        )

    def test_parse_candidates_filters_and_normalizes(self):
        parsed = dn_proxy.parse_candidates(
            "1.2.3.4:8080\nsocks5://5.6.7.8:1080\nhttp://user:pass@9.9.9.9:3128\n"
            "127.0.0.1:8000\n10.0.0.1:8000\nnot-a-proxy\n",
            "http",
        )
        self.assertEqual(parsed, ["http://1.2.3.4:8080", "socks5h://5.6.7.8:1080", "http://9.9.9.9:3128"])

    def test_helper_discovers_validates_and_caches_proxy(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            base = self._start_server(b"1.2.3.4:8080\n5.6.7.8:3128\n")
            bindir = self._fake_tools(root, curl_ok=True, ytdlp_ok=True)
            cache = root / "cache.json"
            env = {
                **os.environ,
                "PATH": str(bindir) + os.pathsep + os.environ.get("PATH", ""),
                "DN_PROXY_SOURCES": f"http {base}/http.txt",
                "DN_PROXY_CACHE": str(cache),
            }
            proc = self._run_helper(
                env, "find", "--url", "https://www.pornhub.com/view_video.php?viewkey=abc",
                "--cache-file", str(cache),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            selected = proc.stdout.strip()
            self.assertIn(selected, {"http://1.2.3.4:8080", "http://5.6.7.8:3128"})
            payload = json.loads(cache.read_text(encoding="utf-8"))
            self.assertEqual(payload["entries"]["pornhub.com"]["proxy"], selected)

            env_cached = {
                **env,
                "DN_PROXY_SOURCES": "http http://127.0.0.1:1/unreachable",
            }
            proc2 = self._run_helper(
                env_cached, "find", "--url", "https://www.pornhub.com/view_video.php?viewkey=abc",
                "--cache-file", str(cache),
            )
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            self.assertEqual(proc2.stdout.strip(), selected)

    def test_helper_returns_failure_when_nothing_works(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            base = self._start_server(b"1.2.3.4:8080\n")
            bindir = self._fake_tools(root, curl_ok=False, ytdlp_ok=False)
            env = {
                **os.environ,
                "PATH": str(bindir) + os.pathsep + os.environ.get("PATH", ""),
                "DN_PROXY_SOURCES": f"http {base}/http.txt",
                "DN_PROXY_CACHE": str(root / "cache.json"),
            }
            proc = self._run_helper(
                env, "find", "--url", "https://www.pornhub.com/view_video.php?viewkey=abc",
                "--no-cache", "--max-candidates", "1",
            )
            self.assertEqual(proc.returncode, 1, proc.stderr)
            self.assertEqual(proc.stdout.strip(), "")


class TestDnBashCommands(unittest.TestCase):
    def _start_server(self, data, content_type="application/octet-stream"):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _TestMediaHandler)
        srv.data = data
        srv.mode = "normal"
        srv.content_type = content_type
        srv.requests = []
        srv.truncated = 0
        srv.bad_range = 0
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def _env_home(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        home = Path(td.name)
        cfg = home / ".config" / "aria2"
        cfg.mkdir(parents=True)
        (cfg / "lang").write_text("en\n", encoding="utf-8")
        env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")}
        return home, env

    def _run(self, env, *args, timeout=120):
        return subprocess.run(
            [str(REPO_ROOT / "bin/dn"), *args],
            capture_output=True, text=True, check=False, env=env,
            stdin=subprocess.DEVNULL, timeout=timeout,
        )

    def test_config_site_profile_roundtrip_and_validation(self):
        home, env = self._env_home()
        proc = self._run(env, "config", "site", "set", "Example.COM", "out_dir", "~/Media", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["domain"], "example.com")
        self.assertEqual(payload["key"], "out_dir")
        self.assertTrue(payload["value"].endswith("/Media"))
        sites_file = home / ".config" / "aria2" / "sites.json"
        self.assertTrue(sites_file.exists())
        self.assertEqual(sites_file.stat().st_mode & 0o777, 0o600)
        proc = self._run(env, "config", "site", "set", "example.com", "format", "720", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        proc = self._run(env, "config", "site", "set", "example.com", "cookies_from_browser", "firefox", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        proc = self._run(env, "config", "site", "show", "example.com", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        shown = json.loads(proc.stdout)
        self.assertEqual(shown["domain"], "example.com")
        self.assertTrue(shown["values"]["out_dir"].endswith("/Media"))
        self.assertEqual(shown["values"]["format"], "720")
        proc = self._run(env, "config", "site", "set", "example.com", "bogus_key", "x", "--json")
        self.assertEqual(proc.returncode, 2, proc.stderr + proc.stdout)
        proc = self._run(env, "config", "site", "list", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("example.com", json.loads(proc.stdout)["sites"])

    def test_site_profile_applied_to_get_and_cli_overrides(self):
        home, env = self._env_home()
        self._install_stub_ytdlp(home)
        for key, value in (("out_dir", "~/ProfOut"), ("format", "bv*[height<=720]+ba/b"),
                           ("audio_format", "m4a"), ("cookies_from_browser", "firefox")):
            proc = self._run(env, "config", "site", "set", "example.com", key, value)
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        url = "https://example.com/watch"
        proc = self._run(env, "get", url, "--mode", "audio", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual((home / "ProfOut" / "stub.m4a").read_text(encoding="utf-8"), "audio")
        args = (home / "ytdlp_args.log").read_text(encoding="utf-8").splitlines()
        self.assertIn("--cookies-from-browser", args)
        self.assertIn("firefox", args)
        self.assertIn("--audio-format", args)
        self.assertIn("m4a", args)
        (home / "ytdlp_args.log").write_text("", encoding="utf-8")
        override_out = home / "OverrideOut"
        proc = self._run(env, "get", url, "--mode", "video", "--format", "best",
                         "--out", str(override_out), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertEqual((override_out / "stub.mp4").read_text(encoding="utf-8"), "video")
        self.assertFalse((home / "ProfOut" / "stub.mp4").exists())
        args = (home / "ytdlp_args.log").read_text(encoding="utf-8").splitlines()
        self.assertIn("best", args)
        self.assertNotIn("bv*[height<=720]+ba/b", args)

    def _install_stub_zotify(self, home):
        path = home / ".local" / "share" / "dn-cli" / "zotify-venv" / "bin" / "zotify"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "#!/usr/bin/env bash\n"
            "printf '%s\\n' \"$*\" >> \"$HOME/zotify_args.log\"\n"
            "if [[ \"${1:-}\" == \"--version\" ]]; then echo 'Zotify 0.22.3'; exit 0; fi\n"
            "root='.'; args=(\"$@\")\n"
            "for ((i=0; i<${#args[@]}; i++)); do case \"${args[$i]}\" in -rp) root=\"${args[$((i+1))]}\" ;; esac; done\n"
            "mkdir -p \"$root\"; printf 'direct' > \"$root/Stub Artist - Stub Song.mp3\"\n",
            encoding="utf-8",
        )
        path.chmod(0o755)
        return path

    def test_spotify_direct_backend_is_default_for_links(self):
        home, env = self._env_home()
        self._install_stub_zotify(home)
        out = home / "spot-direct"
        (out / "thunderbird.tmp").mkdir(parents=True)
        url = "https://open.spotify.com/track/0JP9xo3adEtGSdUEISiszL?si=abc123"
        proc = self._run(env, "spotify", url, "--audio-format", "m4a",
                         "-q", "320", "--proxy", "http://127.0.0.1:8888",
                         "-o", str(out))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertEqual((out / "Stub Artist - Stub Song.mp3").read_text(encoding="utf-8"), "direct")
        self.assertTrue((out / "thunderbird.tmp").is_dir())
        self.assertEqual(list(out.glob(".dn-zotify.*")), [])
        log = (home / "zotify_args.log").read_text(encoding="utf-8")
        self.assertIn("-rp " + str(out) + "/.dn-zotify.", log)
        for needle in ("--disable-song-archive True", "--disable-directory-archives True",
                       "--output {artist} - {song_name}",
                       "--codec aac", "-q very_high", "--retry-attempts 3",
                       "-- https://open.spotify.com/track/0JP9xo3adEtGSdUEISiszL"):
            self.assertIn(needle, log)
        self.assertFalse((home / "ytdlp_args.log").exists())

        proc_video = self._run(env, "spotify", "--source", "spotify", url, "--video")
        self.assertEqual(proc_video.returncode, 2, proc_video.stderr + proc_video.stdout)
        self.assertIn("audio-only", proc_video.stderr)

        proc_query = self._run(env, "spotify", "--source", "spotify", "some song")
        self.assertEqual(proc_query.returncode, 2, proc_query.stderr + proc_query.stdout)
        self.assertIn("needs a track/album/playlist URL", proc_query.stderr)

    def test_spotify_login_url_is_printed_cleanly(self):
        home, env = self._env_home()
        path = home / ".local" / "share" / "dn-cli" / "zotify-venv" / "bin" / "zotify"
        path.parent.mkdir(parents=True, exist_ok=True)
        url = ("https://accounts.spotify.com/authorize?response_type=code"
               "&client_id=abcdef&redirect_uri=http://127.0.0.1:4381/login"
               "&code_challenge=xyz123&code_challenge_method=S256"
               "&scope=streaming+playlist-read-private+user-read-email")
        path.write_text(
            "#!/usr/bin/env bash\n"
            "printf '\\033[Fspinner\\nClick on the following link to login:\\n%s\\n' '" + url + "'\n"
            "root='.'; args=(\"$@\")\n"
            "for ((i=0; i<${#args[@]}; i++)); do case \"${args[$i]}\" in -rp) root=\"${args[$((i+1))]}\" ;; esac; done\n"
            "mkdir -p \"$root\"; printf 'ok' > \"$root/ok.mp3\"\n"
            "exit 0\n",
            encoding="utf-8",
        )
        path.chmod(0o755)
        env["DN_ZOTIFY_OPEN_BROWSER"] = "0"
        proc = self._run(env, "spotify", "https://open.spotify.com/track/abc123",
                         "-o", str(home / "out"))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn(url, proc.stdout)

    def test_spotify_direct_empty_result_fails_with_account_hint(self):
        home, env = self._env_home()
        path = home / ".local" / "share" / "dn-cli" / "zotify-venv" / "bin" / "zotify"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "#!/usr/bin/env bash\n"
            "if [[ \"${1:-}\" == \"--version\" ]]; then echo 'Zotify 0.22.3'; exit 0; fi\n"
            "echo 'FAILED TO FETCH AUDIO KEY'\n"
            "exit 0\n",
            encoding="utf-8",
        )
        path.chmod(0o755)
        out = home / "spot-empty"
        proc = self._run(env, "spotify", "https://open.spotify.com/track/abc123",
                         "-o", str(out))
        self.assertEqual(proc.returncode, 1, proc.stderr + proc.stdout)
        self.assertTrue("لم يتم تنزيل أي ملف" in proc.stderr or "no file was downloaded" in proc.stderr)
        self.assertIn("Spotify Premium", proc.stderr)
        self.assertEqual(list(out.glob(".dn-zotify.*")), [])

    def test_spotify_direct_failure_auto_falls_back_to_youtube(self):
        home, env = self._env_home()
        bin_dir = home / ".local" / "bin"
        bin_dir.mkdir(parents=True)
        env["PATH"] = str(bin_dir) + os.pathsep + env["PATH"]
        zpath = home / ".local" / "share" / "dn-cli" / "zotify-venv" / "bin" / "zotify"
        zpath.parent.mkdir(parents=True, exist_ok=True)
        zpath.write_text(
            "#!/usr/bin/env bash\n"
            "if [[ \"${1:-}\" == \"--version\" ]]; then echo 'Zotify 0.22.3'; exit 0; fi\n"
            "exit 0\n",
            encoding="utf-8",
        )
        zpath.chmod(0o755)
        curl = bin_dir / "curl"
        curl.write_text(
            "#!/usr/bin/env bash\n"
            "out=''\n"
            "args=(\"$@\")\n"
            "for ((i=0; i<${#args[@]}; i++)); do\n"
            "  case \"${args[$i]}\" in -o) out=\"${args[$((i+1))]}\" ;; esac\n"
            "done\n"
            "cat > \"$out\" <<'HTML'\n"
            "<html><script id=\"__NEXT_DATA__\" type=\"application/json\">"
            "{\"props\":{\"pageProps\":{\"state\":{\"data\":{\"entity\":"
            "{\"type\":\"track\",\"name\":\"Stub Song\",\"artists\":[{\"name\":\"Stub Artist\"}]}}}}}}"
            "</script></html>\n"
            "HTML\n",
            encoding="utf-8",
        )
        curl.chmod(0o755)
        self._install_stub_ytdlp(home)
        out = home / "fallback-out"
        proc = self._run(env, "spotify", "https://open.spotify.com/track/abc123",
                         "-o", str(out))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertEqual((out / "stub.mp3").read_text(encoding="utf-8"), "audio")
        self.assertIn("falling back to the YouTube path", proc.stderr)
        ylog = (home / "ytdlp_args.log").read_text(encoding="utf-8")
        self.assertIn("ytsearch1:Stub Artist - Stub Song", ylog)

    def test_spotify_direct_missing_backend_message_and_install_flag(self):
        home, env = self._env_home()
        proc = self._run(env, "spotify", "--source", "spotify",
                         "https://open.spotify.com/track/abc123", "-o", str(home / "out"))
        self.assertEqual(proc.returncode, 127, proc.stderr + proc.stdout)
        self.assertIn("dn spotify --install-backend", proc.stderr)
        self.assertIn("spotify_direct", self._run(env, "doctor", "--no-network", "--json").stdout)
        self._install_stub_ytdlp(home)
        listing = self._run(env, "spotify", "--direct", "--list",
                            "Rick Astley - Never Gonna Give You Up")
        self.assertEqual(listing.returncode, 0, listing.stderr + listing.stdout)
        self.assertIn("1. Rick Astley - Never Gonna Give You Up", listing.stdout)
        self.assertFalse((home / "zotify_args.log").exists())

    def test_spotify_direct_source_youtube_keeps_matching_path(self):
        home, env = self._env_home()
        self._install_stub_zotify(home)
        self._install_stub_ytdlp(home)
        out = home / "yt-out"
        proc = self._run(env, "spotify", "--source", "youtube",
                         "Rick Astley - Never Gonna Give You Up",
                         "--video", "-q", "720", "-o", str(out))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertEqual((out / "stub.mp4").read_text(encoding="utf-8"), "video")
        self.assertFalse((home / "zotify_args.log").exists())

    def test_spotify_command_video_audio_and_list(self):
        home, env = self._env_home()
        self._install_stub_ytdlp(home)
        out = home / "spot-out"
        proc = self._run(env, "spotify", "Rick Astley - Never Gonna Give You Up",
                         "--video", "-q", "1080", "-o", str(out))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertEqual((out / "stub.mp4").read_text(encoding="utf-8"), "video")
        args = (home / "ytdlp_args.log").read_text(encoding="utf-8").splitlines()
        self.assertIn("bv*[height<=1080]+ba/b[height<=1080]/b", args)
        self.assertIn("ytsearch1:Rick Astley - Never Gonna Give You Up", args)
        self.assertIn("--download-archive", args)
        (home / "ytdlp_args.log").write_text("", encoding="utf-8")
        out_a = home / "spot-audio"
        proc = self._run(env, "spotify", "Rick Astley - Never Gonna Give You Up",
                         "--audio", "--audio-format", "mp3", "-o", str(out_a))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertEqual((out_a / "stub.mp3").read_text(encoding="utf-8"), "audio")
        args = (home / "ytdlp_args.log").read_text(encoding="utf-8").splitlines()
        self.assertIn("-x", args)
        self.assertIn("mp3", args)
        proc = self._run(env, "spotify", "Rick Astley - Never Gonna Give You Up", "--list")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("1. Rick Astley - Never Gonna Give You Up", proc.stdout)

    def test_get_merged_into_dn_and_spotify_dry_run(self):
        home, env = self._env_home()
        self._install_stub_ytdlp(home)
        out = home / "merged-out"
        url = "https://example.com/watch"
        for argv in ((url, "--mode", "video", "--out", str(out), "--json"),
                     ("--mode", "video", "--out", str(out), "--json", url)):
            with self.subTest(argv=argv):
                proc = self._run(env, *argv)
                self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
                payload = json.loads(proc.stdout)
                self.assertEqual(payload["status"], "ok")
        proc = self._run(env, "get", "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT",
                         "--dry-run", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["mode"], "spotify")
        self.assertEqual(payload["kind"], "spotify")
        self.assertEqual(payload["status"], "planned")

    def test_empty_folder_url_removes_session(self):
        base = self._start_server(b"<html><body>no files</body></html>", "text/html")
        home, env = self._env_home()
        proc = self._run(env, "--fresh", base + "/empty/")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("empty session removed", proc.stdout)
        self.assertEqual(list((home / ".config/aria2/sessions").iterdir()), [])
        self.assertFalse((home / ".config/aria2/latest_session").exists())

    def test_file_downloads_multiple_types(self):
        if not (shutil.which("aria2c") or shutil.which("curl") or shutil.which("wget")):
            self.skipTest("no downloader available")
        base_txt = self._start_server(b"hello-dn\n", "text/plain")
        base_pdf = self._start_server(b"%PDF-1.4 fake\n", "application/pdf")
        home, env = self._env_home()
        out = home / "files"
        proc = self._run(env, "file", base_txt + "/hello.txt", base_pdf + "/doc.pdf", "-o", str(out))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertEqual((out / "hello.txt").read_bytes(), b"hello-dn\n")
        self.assertEqual((out / "doc.pdf").read_bytes(), b"%PDF-1.4 fake\n")

    def test_file_partial_failure_returns_one(self):
        if not (shutil.which("aria2c") or shutil.which("curl") or shutil.which("wget")):
            self.skipTest("no downloader available")
        base = self._start_server(b"ok-data", "text/plain")
        home, env = self._env_home()
        out = home / "files"
        proc = self._run(env, "file", base + "/ok.txt", base + "/old", "-o", str(out))
        self.assertEqual(proc.returncode, 1, proc.stderr + proc.stdout)
        self.assertEqual((out / "ok.txt").read_bytes(), b"ok-data")

    def test_video_and_audio_commands(self):
        ytdlp = shutil.which("yt-dlp")
        if not ytdlp:
            home_ytdlp = Path.home() / ".local" / "bin" / "yt-dlp"
            if home_ytdlp.is_file() and os.access(home_ytdlp, os.X_OK):
                ytdlp = str(home_ytdlp)
        ffmpeg = shutil.which("ffmpeg")
        if not ytdlp:
            self.skipTest("yt-dlp not available")
        if not ffmpeg:
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as td:
            mp4 = Path(td) / "sample.mp4"
            gen = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                 "-f", "lavfi", "-i", "color=c=blue:s=160x120:d=1",
                 "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-movflags", "+faststart", str(mp4)],
                capture_output=True, text=True, check=False,
            )
            if gen.returncode != 0 or not mp4.exists():
                self.skipTest("ffmpeg could not create test mp4")
            data = mp4.read_bytes()
        base = self._start_server(data, "video/mp4")
        home, env = self._env_home()
        env["PATH"] = os.path.dirname(ytdlp) + os.pathsep + env.get("PATH", "")
        url = base + "/sample.mp4"
        proc = self._run(env, "video", url, timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        downloads = home / "Downloads"
        mp4s = list(downloads.glob("*.mp4"))
        self.assertTrue(mp4s, proc.stderr + proc.stdout)
        self.assertGreater(mp4s[0].stat().st_size, 0)
        self.assertEqual([p for p in (home / ".config/aria2/sessions").iterdir() if p.is_dir()], [])
        proc2 = self._run(env, "audio", url, timeout=180)
        self.assertEqual(proc2.returncode, 0, proc2.stderr + proc2.stdout)
        mp3s = list(downloads.glob("*.mp3"))
        self.assertTrue(mp3s, proc2.stderr + proc2.stdout)
        self.assertGreater(mp3s[0].stat().st_size, 0)

    def test_site_mirror_command(self):
        if not shutil.which("wget"):
            self.skipTest("wget not available")
        base = self._start_server(b"<html><head><title>t</title></head><body>hello</body></html>", "text/html")
        home, env = self._env_home()
        proc = self._run(env, "site", base + "/", timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        files = list((home / "Downloads").rglob("index.html"))
        self.assertTrue(files, proc.stderr + proc.stdout)

    def test_default_url_direct_download(self):
        if not (shutil.which("aria2c") or shutil.which("curl") or shutil.which("wget")):
            self.skipTest("no downloader available")
        base = self._start_server(b"direct-data", "text/plain")
        home, env = self._env_home()
        proc = self._run(env, base + "/direct.txt", timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertEqual((home / "Downloads" / "direct.txt").read_bytes(), b"direct-data")

    def test_raw_url_auto_proxy_for_blocked_site(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            public = root / "public"
            libexec = root / "libexec"
            home = root / "home"
            public.mkdir()
            libexec.mkdir()
            home.mkdir()
            cfg = home / ".config" / "aria2"
            cfg.mkdir(parents=True)
            (cfg / "lang").write_text("en\n", encoding="utf-8")
            shutil.copy2(REPO_ROOT / "bin/dn", public / "dn")
            proxy_log = root / "proxy.log"
            ytdlp_log = root / "ytdlp.log"
            proxy_stub = public / "dn-proxy"
            proxy_stub.write_text(
                "#!/usr/bin/env bash\n"
                "printf '%s\\n' \"$*\" >> \"$PROXY_LOG\"\n"
                "printf 'http://127.0.0.1:18999\\n'\n",
                encoding="utf-8",
            )
            proxy_stub.chmod(0o755)
            ytdlp_dir = home / ".local" / "bin"
            ytdlp_dir.mkdir(parents=True)
            ytdlp_stub = ytdlp_dir / "yt-dlp"
            ytdlp_stub.write_text(
                "#!/usr/bin/env bash\n"
                "printf '%s\\n' \"$*\" >> \"$YTDLP_LOG\"\n"
                "out=''\n"
                "while [[ $# -gt 0 ]]; do\n"
                "  if [[ \"$1\" == \"-P\" ]]; then out=\"$2\"; shift 2; continue; fi\n"
                "  shift\n"
                "done\n"
                "[[ -n \"$out\" ]] || exit 1\n"
                "printf 'stub-video\\n' > \"$out/stub-video.mp4\"\n",
                encoding="utf-8",
            )
            ytdlp_stub.chmod(0o755)
            env = {
                **os.environ,
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(home / ".config"),
                "DN_LIBEXEC_DIR": str(libexec),
                "PROXY_LOG": str(proxy_log),
                "YTDLP_LOG": str(ytdlp_log),
            }
            out = root / "out"
            proc = subprocess.run(
                [str(public / "dn"), "https://www.pornhub.com/view_video.php?viewkey=abc123", "-o", str(out)],
                capture_output=True, text=True, check=False, env=env,
                stdin=subprocess.DEVNULL, timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertIn("find --url", proxy_log.read_text(encoding="utf-8"))
            ytdlp_args = ytdlp_log.read_text(encoding="utf-8")
            self.assertIn("--proxy http://127.0.0.1:18999", ytdlp_args)
            self.assertTrue((out / "stub-video.mp4").exists())

    def test_fresh_interactive_uses_auto_proxy_for_format_and_download(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            public = root / "public"
            libexec = root / "libexec"
            home = root / "home"
            public.mkdir()
            libexec.mkdir()
            home.mkdir()
            cfg = home / ".config" / "aria2"
            cfg.mkdir(parents=True)
            (cfg / "lang").write_text("en\n", encoding="utf-8")
            shutil.copy2(REPO_ROOT / "bin/dn", public / "dn")
            proxy_log = root / "proxy.log"
            ytdlp_log = root / "ytdlp.log"
            proxy_stub = public / "dn-proxy"
            proxy_stub.write_text(
                "#!/usr/bin/env bash\n"
                "printf '%s\\n' \"$*\" >> \"$PROXY_LOG\"\n"
                "printf 'http://127.0.0.1:18999\\n'\n",
                encoding="utf-8",
            )
            proxy_stub.chmod(0o755)
            ytdlp_dir = home / ".local" / "bin"
            ytdlp_dir.mkdir(parents=True)
            ytdlp_stub = ytdlp_dir / "yt-dlp"
            ytdlp_stub.write_text(
                "#!/usr/bin/env bash\n"
                "printf '%s\\n' \"$*\" >> \"$YTDLP_LOG\"\n"
                "case \" $* \" in\n"
                "  *\" --allow-unplayable-formats \"*) exit 1 ;;\n"
                "  *\" -F \"*) printf '720p mp4 1280x720\\n'; exit 0 ;;\n"
                "esac\n"
                "out=''\n"
                "while [[ $# -gt 0 ]]; do\n"
                "  if [[ \"$1\" == \"-P\" ]]; then out=\"$2\"; shift 2; continue; fi\n"
                "  shift\n"
                "done\n"
                "[[ -n \"$out\" ]] || exit 1\n"
                "printf 'stub-video\\n' > \"$out/fresh-video.mp4\"\n",
                encoding="utf-8",
            )
            ytdlp_stub.chmod(0o755)
            env = {
                **os.environ,
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(home / ".config"),
                "DN_LIBEXEC_DIR": str(libexec),
                "PROXY_LOG": str(proxy_log),
                "YTDLP_LOG": str(ytdlp_log),
            }
            proc = subprocess.run(
                [str(public / "dn"), "--fresh", "https://www.pornhub.com/view_video.php?viewkey=abc123"],
                capture_output=True, text=True, check=False, env=env,
                input="1\n\n", timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertIn("find --url", proxy_log.read_text(encoding="utf-8"))
            args_log = ytdlp_log.read_text(encoding="utf-8")
            self.assertIn("--proxy http://127.0.0.1:18999", args_log)
            self.assertIn("-F", args_log)
            self.assertTrue((home / "Downloads" / "fresh-video.mp4").exists())

    def test_get_json_seen_and_dry_run(self):
        if not (shutil.which("aria2c") or shutil.which("curl") or shutil.which("wget")):
            self.skipTest("no downloader available")
        base = self._start_server(b"get-data\n", "text/plain")
        home, env = self._env_home()
        out = home / "out"
        seen = home / "seen.txt"
        proc = self._run(env, "get", base + "/a.txt", "-o", str(out), "--seen", str(seen), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["mode"], "file")
        self.assertEqual(Path(payload["path"]), out / "a.txt")
        self.assertEqual((out / "a.txt").read_bytes(), b"get-data\n")
        self.assertEqual(seen.read_text(encoding="utf-8").splitlines(), [base + "/a.txt"])

        proc2 = self._run(env, "get", base + "/a.txt", "-o", str(out), "--seen", str(seen), "--json")
        self.assertEqual(proc2.returncode, 0, proc2.stderr + proc2.stdout)
        payload2 = json.loads(proc2.stdout)
        self.assertEqual(payload2["status"], "skipped")
        self.assertEqual(seen.read_text(encoding="utf-8").splitlines(), [base + "/a.txt"])

        proc3 = self._run(env, "get", base + "/future.txt", "--mode", "video", "--dry-run", "--json")
        self.assertEqual(proc3.returncode, 0, proc3.stderr + proc3.stdout)
        payload3 = json.loads(proc3.stdout)
        self.assertEqual(payload3["status"], "planned")
        self.assertEqual(payload3["mode"], "video")
        self.assertIsNone(payload3["path"])

    def test_auto_detect_modes_dry_run(self):
        home, env = self._env_home()
        cases = [
            ("https://example.com/watch/123", "web", "web"),
            ("https://www.pornhub.com/view_video.php?viewkey=abc", "video", "yt"),
            ("https://thisvid.com/videos/example-slug/", "video", "yt"),
            ("https://cinemana.shabakaty.com/video/ar/3146822", "cn", "cn"),
            ("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT", "spotify", "spotify"),
            ("https://example.com/report.pdf", "file", "direct"),
        ]
        for url, mode, kind in cases:
            with self.subTest(url=url):
                proc = self._run(env, "get", url, "--dry-run", "--json")
                self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
                payload = json.loads(proc.stdout)
                self.assertEqual(payload["mode"], mode)
                self.assertEqual(payload["kind"], kind)
                self.assertEqual(payload["status"], "planned")

    def test_get_failure_json_and_exit_code(self):
        if not (shutil.which("aria2c") or shutil.which("curl") or shutil.which("wget")):
            self.skipTest("no downloader available")
        base = self._start_server(b"ok", "text/plain")
        home, env = self._env_home()
        proc = self._run(
            env, "get", base + "/old", "-o", str(home / "out"),
            "--retries", "0", "--json", timeout=60,
        )
        self.assertEqual(proc.returncode, 1, proc.stderr + proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "failed")
        self.assertEqual(payload["exit_code"], 1)

    def test_batch_input_dedupe_report_and_failure(self):
        if not (shutil.which("aria2c") or shutil.which("curl") or shutil.which("wget")):
            self.skipTest("no downloader available")
        base = self._start_server(b"batch-data\n", "text/plain")
        home, env = self._env_home()
        out = home / "batch-out"
        report = home / "report.json"
        list_file = home / "urls.tsv"
        list_file.write_text(
            "# comment line\n"
            "\n"
            f"{base}/a.txt\tfile\n"
            f"{base}/a.txt\tfile\n"
            f"{base}/old\n",
            encoding="utf-8",
        )
        proc = self._run(
            env, "batch", "-i", str(list_file), "-o", str(out),
            "--retries", "0", "--json", "--report", str(report),
            timeout=90,
        )
        self.assertEqual(proc.returncode, 1, proc.stderr + proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["total"], 2)
        self.assertEqual(payload["processed"], 2)
        self.assertEqual(payload["ok"], 1)
        self.assertEqual(payload["failed"], 1)
        self.assertEqual([r["status"] for r in payload["results"]], ["ok", "failed"])
        self.assertEqual((out / "a.txt").read_bytes(), b"batch-data\n")
        self.assertEqual(json.loads(report.read_text(encoding="utf-8")), payload)

    def test_info_http_json_and_error(self):
        base = self._start_server(b"0123456789", "text/plain")
        home, env = self._env_home()
        proc = self._run(env, "info", base + "/data.bin", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], 200)
        self.assertEqual(payload["content_length"], 10)
        self.assertEqual(payload["content_type"], "text/plain")
        self.assertEqual(payload["filename"], "data.bin")

        proc_human = self._run(env, "info", base + "/data.bin")
        self.assertEqual(proc_human.returncode, 0, proc_human.stderr + proc_human.stdout)
        self.assertIn("Status: 200", proc_human.stdout)
        self.assertIn("Content-Length: 10", proc_human.stdout)

        proc_err = self._run(env, "info", base + "/old", "--json")
        self.assertEqual(proc_err.returncode, 1, proc_err.stderr + proc_err.stdout)
        err_payload = json.loads(proc_err.stdout)
        self.assertIn("error", err_payload)

    def test_config_roundtrip_and_validation(self):
        home, env = self._env_home()
        proc = self._run(env, "config", "set", "out_dir", "~/Videos")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertEqual(proc.stdout.strip(), f"out_dir={home / 'Videos'}")
        cfg_file = home / ".config/aria2/dn.conf"
        self.assertTrue(cfg_file.exists())
        self.assertEqual(stat.S_IMODE(cfg_file.stat().st_mode), 0o600)

        proc_get = self._run(env, "config", "get", "out_dir")
        self.assertEqual(proc_get.returncode, 0, proc_get.stderr + proc_get.stdout)
        self.assertEqual(proc_get.stdout.strip(), str(home / "Videos"))

        proc_retries = self._run(env, "config", "set", "retries", "5")
        self.assertEqual(proc_retries.returncode, 0, proc_retries.stderr + proc_retries.stdout)
        proc_bool = self._run(env, "config", "set", "playlist", "true")
        self.assertEqual(proc_bool.returncode, 0, proc_bool.stderr + proc_bool.stdout)
        proc_json = self._run(env, "config", "get", "retries", "--json")
        self.assertEqual(proc_json.returncode, 0, proc_json.stderr + proc_json.stdout)
        self.assertEqual(json.loads(proc_json.stdout)["value"], "5")
        self.assertEqual(self._run(env, "config", "get", "playlist").stdout.strip(), "1")

        proc_show = self._run(env, "config", "show", "--json")
        self.assertEqual(proc_show.returncode, 0, proc_show.stderr + proc_show.stdout)
        show_payload = json.loads(proc_show.stdout)
        self.assertEqual(show_payload["values"]["out_dir"], str(home / "Videos"))
        self.assertEqual(show_payload["values"]["retries"], "5")

        self.assertEqual(self._run(env, "config", "unset", "retries").returncode, 0)
        self.assertEqual(self._run(env, "config", "get", "retries").stdout.strip(), "3")
        self.assertEqual(self._run(env, "config", "path").stdout.strip(), str(cfg_file))
        self.assertIn("out_dir", self._run(env, "config", "keys").stdout.splitlines())
        self.assertEqual(self._run(env, "config", "set", "retries", "abc").returncode, 2)
        self.assertEqual(self._run(env, "config", "set", "bogus", "1").returncode, 2)

    def test_doctor_no_network_json(self):
        home, env = self._env_home()
        proc = self._run(env, "doctor", "--no-network", "--json")
        self.assertIn(proc.returncode, (0, 1), proc.stderr + proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["network"]["status"], "skipped")
        self.assertTrue(payload["checks"]["out_dir"]["status"] == "ok")
        self.assertIn("bash", payload["checks"])
        self.assertIn("config_file", payload)
        self.assertFalse(payload["config_exists"])
        self.assertTrue((home / ".config/aria2").is_dir())

    def _install_stub_ytdlp(self, home):
        path = home / ".local" / "bin" / "yt-dlp"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "#!/usr/bin/env bash\n"
            "printf '%s\\n' \"$@\" >> \"$HOME/ytdlp_args.log\"\n"
            "if [[ \" $* \" == *\" --dump-single-json \"* ]]; then\n"
            "  printf '%s\\n' '{\"title\":\"Stub Video\",\"id\":\"abc123\",\"uploader\":\"Tester\",\"duration\":65,\"webpage_url\":\"https://example.invalid/watch\",\"extractor_key\":\"Stub\"}'\n"
            "  exit 0\n"
            "fi\n"
            "outdir='.'\n"
            "fmt='mp3'\n"
            "args=(\"$@\")\n"
            "for ((i=0; i<${#args[@]}; i++)); do\n"
            "  case \"${args[$i]}\" in\n"
            "    -P) outdir=\"${args[$((i+1))]}\" ;;\n"
            "    --audio-format) fmt=\"${args[$((i+1))]}\" ;;\n"
            "  esac\n"
            "done\n"
            "mkdir -p \"$outdir\"\n"
            "if [[ \" $* \" == *\" -x \"* ]]; then\n"
            "  printf 'audio' > \"$outdir/stub.$fmt\"\n"
            "else\n"
            "  printf 'video' > \"$outdir/stub.mp4\"\n"
            "fi\n"
            "exit 0\n",
            encoding="utf-8",
        )
        path.chmod(0o755)
        return path

    def test_media_and_info_with_ytdlp_stub(self):
        home, env = self._env_home()
        self._install_stub_ytdlp(home)
        out = home / "media-out"
        url = "https://www.youtube.com/watch?v=abc123"

        proc = self._run(
            env, "get", url, "--mode", "video", "--format", "720",
            "--out", str(out), "--subs", "--sub-langs", "en", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual((out / "stub.mp4").read_text(encoding="utf-8"), "video")
        args = (home / "ytdlp_args.log").read_text(encoding="utf-8").splitlines()
        self.assertIn("-f", args)
        self.assertIn("720", args)
        self.assertIn("--write-subs", args)
        self.assertIn("--embed-subs", args)
        self.assertIn("--sub-langs", args)
        self.assertIn("--no-playlist", args)
        self.assertIn("--merge-output-format", args)

        out_audio = home / "audio-out"
        proc_a = self._run(
            env, "audio", url, "--audio-format", "m4a", "--out", str(out_audio),
            "--proxy", "http://127.0.0.1:1", "--json",
        )
        self.assertEqual(proc_a.returncode, 0, proc_a.stderr + proc_a.stdout)
        payload_a = json.loads(proc_a.stdout)
        self.assertEqual(payload_a["mode"], "audio")
        self.assertEqual((out_audio / "stub.m4a").read_text(encoding="utf-8"), "audio")
        args_audio = (home / "ytdlp_args.log").read_text(encoding="utf-8").splitlines()
        self.assertIn("--audio-format", args_audio)
        self.assertIn("m4a", args_audio)
        self.assertIn("--proxy", args_audio)
        self.assertIn("http://127.0.0.1:1", args_audio)

        proc_info = self._run(env, "info", url, "--json")
        self.assertEqual(proc_info.returncode, 0, proc_info.stderr + proc_info.stdout)
        info_payload = json.loads(proc_info.stdout)
        self.assertEqual(info_payload["title"], "Stub Video")
        self.assertEqual(info_payload["id"], "abc123")
        all_args = (home / "ytdlp_args.log").read_text(encoding="utf-8").splitlines()
        self.assertIn("--dump-single-json", all_args)
        self.assertIn("--skip-download", all_args)

        out_v = home / "video-out"
        proc_v = self._run(env, "video", url, "480", "-o", str(out_v), "--json")
        self.assertEqual(proc_v.returncode, 0, proc_v.stderr + proc_v.stdout)
        self.assertEqual(json.loads(proc_v.stdout)["status"], "ok")
        self.assertEqual((out_v / "stub.mp4").read_text(encoding="utf-8"), "video")

    def test_file_input_and_dry_run(self):
        if not (shutil.which("aria2c") or shutil.which("curl") or shutil.which("wget")):
            self.skipTest("no downloader available")
        base = self._start_server(b"from-file\n", "text/plain")
        home, env = self._env_home()
        out = home / "file-out"
        list_file = home / "files.txt"
        list_file.write_text(f"# list\n{base}/x.txt\n", encoding="utf-8")
        proc_dry = self._run(env, "file", "-i", str(list_file), "-o", str(out), "-n")
        self.assertEqual(proc_dry.returncode, 0, proc_dry.stderr + proc_dry.stdout)
        self.assertIn("Dry run complete", proc_dry.stdout)
        self.assertFalse((out / "x.txt").exists())
        proc = self._run(env, "file", "-i", str(list_file), "-o", str(out))
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertEqual((out / "x.txt").read_bytes(), b"from-file\n")


class TestDnCn(unittest.TestCase):
    def setUp(self):
        dn_cn._STOP.clear()

    def tearDown(self):
        dn_cn._STOP.clear()

    def _start_server(self, data, mode="normal", content_type="video/mp4"):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _TestMediaHandler)
        srv.data = data
        srv.mode = mode
        srv.content_type = content_type
        srv.requests = []
        srv.truncated = 0
        srv.bad_range = 0
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv, f"http://127.0.0.1:{srv.server_address[1]}/file"

    def test_search_encoding_and_parse(self):
        encoded = dn_cn.encode_search_keyword(" Hotaru  no Yomeiri ")
        self.assertNotIn("=", encoded)
        self.assertEqual(encoded, "SG90YXJ1IG5vIFlvbWVpcmk")
        raw = [
            {"nb": 3146822, "ar_title": "Hotaru", "en_title": "Firefly", "kind": 2, "year": 2026, "stars": "6.9"},
            {"nb": "not-a-number", "ar_title": "bad"},
            {"nb": 42, "en_title": "Movie", "kind": 1},
        ]
        with mock.patch.object(dn_cn, "api_json", return_value=raw) as mocked:
            results = dn_cn.search_by_name(" Hotaru  no Yomeiri ", page=1)
        path = mocked.call_args[0][0]
        self.assertIn(f"video_title_search/{encoded}/", path)
        self.assertIn("pageNumber/1", path)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["id"], "3146822")
        self.assertEqual(results[0]["title"], "Hotaru")
        self.assertEqual(results[0]["kind_label"], "مسلسل")
        self.assertEqual(results[1]["title"], "Movie")
        self.assertEqual(results[1]["kind_label"], "فيلم")
        with mock.patch.object(dn_cn, "api_json", return_value={"data": [{"nb": 7, "ar_title": "x"}]}):
            got = dn_cn.search_by_name("x")
        self.assertEqual([it["id"] for it in got], ["7"])
        self.assertEqual(dn_cn.search_by_name("   "), [])

    def test_smart_search_anilist_fallback_and_disable(self):
        weak = [{"nb": 111, "en_title": "Something Else", "kind": 2}]
        strong = [{"nb": 279789, "en_title": "Demon Slayer: Kimetsu no Yaiba", "kind": 2}]
        encoded_romaji = dn_cn.encode_search_keyword("Kimetsu no Yaiba")

        def fake_api(path, *a, **kw):
            if encoded_romaji in path:
                return strong
            return weak

        with mock.patch.object(dn_cn, "api_json", side_effect=fake_api), \
             mock.patch.object(dn_cn, "_anilist_title_variants", return_value=["Demon Slayer", "Kimetsu no Yaiba"]) as anilist:
            results = dn_cn.search_by_name("قاتل الشياطين", smart=True)
            self.assertTrue(anilist.called)
            self.assertTrue(results)
            self.assertEqual(results[0]["id"], "279789")
        with mock.patch.object(dn_cn, "api_json", return_value=weak), \
             mock.patch.object(dn_cn, "_anilist_title_variants", return_value=["Demon Slayer"]) as anilist:
            results = dn_cn.search_by_name("قاتل الشياطين", smart=False)
            self.assertFalse(anilist.called)
            self.assertEqual(results[0]["id"], "111")
        self.assertTrue(dn_cn.parse_args(["Demon Slayer", "smart"])["smart"])
        self.assertTrue(dn_cn.parse_args(["Demon Slayer"])["smart"])
        self.assertFalse(dn_cn.parse_args(["Demon Slayer", "--no-smart"])["smart"])

    def test_parse_args_modes(self):
        opts = dn_cn.parse_args(["Hotaru", "no", "Yomeiri"])
        self.assertEqual(opts["target"], "Hotaru no Yomeiri")
        opts = dn_cn.parse_args([
            "Hotaru no Yomeiri", "--pick", "2", "-q", "720p",
            "-e", "1", "-", "3", "-o", "/tmp/x",
        ])
        self.assertEqual(opts["pick"], 2)
        self.assertEqual(opts["quality"], "720p")
        self.assertEqual(opts["episodes"], "1-3")
        self.assertEqual(opts["out"], "/tmp/x")
        self.assertIs(dn_cn.parse_args(["--resume"])["resume"], True)
        self.assertEqual(dn_cn.parse_args(["--resume", "cn-abc"])["resume"], "cn-abc")
        self.assertEqual(dn_cn.parse_args(["--resume=latest"])["resume"], "latest")
        opts = dn_cn.parse_args(["3146822", "1080p", "3"])
        self.assertEqual(opts["target"], "3146822")
        self.assertEqual(opts["quality"], "1080p")
        self.assertEqual(opts["count"], 3)
        opts = dn_cn.parse_args(["--sessions", "--json"])
        self.assertTrue(opts["sessions"])
        self.assertTrue(opts["json"])
        opts = dn_cn.parse_args(["Hotaru", "--episodes", "1-3,5", "--yes"])
        self.assertEqual(opts["episodes"], "1-3,5")
        self.assertTrue(opts["yes"])
        self.assertEqual(dn_cn._join_episode_parts(["1", "-", "5"]), "1-5")
        self.assertEqual(dn_cn._join_episode_parts(["2,4", "6-9"]), "2,4,6-9")
        with self.assertRaises(ValueError):
            dn_cn.parse_args(["--pick", "0", "x"])
        with self.assertRaises(ValueError):
            dn_cn.parse_args(["--nope", "x"])

    def test_selection_and_quality(self):
        self.assertEqual(dn_cn.parse_episode_numbers("1-3,7", 10), {1, 2, 3, 7})
        self.assertEqual(dn_cn.parse_episode_numbers("first:2", 10), {1, 2})
        self.assertEqual(dn_cn.parse_episode_numbers("last:2", 10), {9, 10})
        self.assertEqual(dn_cn.parse_episode_numbers("-3", 10), {1, 2, 3})
        self.assertEqual(len(dn_cn.parse_episode_numbers("all", 10)), 10)
        eps = [{"_episode": i, "_index": i - 1, "nb": str(i)} for i in range(1, 11)]
        self.assertEqual([e["_episode"] for e in dn_cn.select_episodes(eps, "2-4", None, None)], [2, 3, 4])
        self.assertEqual([e["_episode"] for e in dn_cn.select_episodes(eps, None, 8, None)], [8, 9, 10])
        self.assertEqual([e["_episode"] for e in dn_cn.select_episodes(eps, "all", None, 2)], [1, 2])
        self.assertEqual(dn_cn.select_episodes(eps, "99", None, None), [])

        qualities = [
            {"resolution": 1080, "url": "https://x/1080.mp4", "container": "mp4", "size": 0, "name": "1080p"},
            {"resolution": 720, "url": "https://x/720.mp4", "container": "mp4", "size": 0, "name": "720p"},
            {"resolution": 480, "url": "https://x/480.mp4", "container": "mp4", "size": 0, "name": "480p"},
        ]
        self.assertEqual(dn_cn.pick_quality(qualities, "best")["resolution"], 1080)
        self.assertEqual(dn_cn.pick_quality(qualities, "worst")["resolution"], 480)
        self.assertEqual(dn_cn.pick_quality(qualities, "900")["resolution"], 720)
        self.assertEqual(dn_cn.pick_quality(qualities, "2000p")["resolution"], 1080)
        self.assertEqual(dn_cn.pick_quality(qualities, "240")["resolution"], 480)
        self.assertEqual(dn_cn.normalize_quality_token("1080"), "1080p")
        self.assertEqual(dn_cn.normalize_quality_token("أفضل"), "best")
        self.assertEqual(dn_cn.sanitize_name(' a/b:c*d?e"f<g>h|i '), "a b c d e f g h i")
        self.assertEqual(dn_cn.fmt_size(0), "?")
        self.assertEqual(dn_cn.guess_ext("https://x/a.webm", ""), "webm")
        self.assertEqual(dn_cn.guess_ext("https://x/a", "mp4"), "mp4")

    def test_atomic_session_roundtrip_and_lookup(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sdir = root / "sessions"
            target = root / "out"
            target.mkdir()
            s1 = {
                "id": "cn-111-best-aaaaaaaa", "version": 2, "title": "One",
                "video_id": "111", "requested_quality": "best",
                "output_dir": str(target), "status": "stopped",
                "episodes": [{"id": "111", "episode": 1, "ok": None, "status": "pending"}],
                "subs_list": [], "created": "2026-01-01T00:00:00+00:00",
                "updated": "2026-01-01T00:00:00+00:00",
            }
            s2 = {
                "id": "cn-222-1080p-bbbbbbbb", "version": 2, "title": "Two",
                "video_id": "222", "requested_quality": "1080",
                "output_dir": str(target), "status": "complete",
                "episodes": [{"id": "222", "episode": 1, "ok": True, "status": "downloaded"}],
                "subs_list": [], "created": "2026-01-02T00:00:00+00:00",
                "updated": "2026-01-02T00:00:00+00:00",
            }
            path = sdir / f"{s1['id']}.json"
            dn_cn.atomic_write_json(path, s1)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(list(sdir.glob("*.tmp.*")), [])
            dn_cn.save_session(s2, sdir)
            loaded = dn_cn.load_session(path)
            self.assertEqual(loaded["id"], s1["id"])
            self.assertEqual(loaded["status"], "stopped")
            self.assertEqual(dn_cn.find_session_path("cn-1", sdir).name, f"{s1['id']}.json")
            self.assertEqual(dn_cn.find_session_path("latest", sdir).name, f"{s2['id']}.json")
            self.assertEqual(len(dn_cn.list_sessions(sdir)), 2)
            found = dn_cn.find_session_for("111", "best", target, sdir)
            self.assertIsNotNone(found)
            self.assertEqual(found["id"], s1["id"])
            self.assertIsNone(dn_cn.find_session_for("111", "1080", target, sdir))
            self.assertIsNone(dn_cn.find_session_for("111", "best", root / "other", sdir))
            bad = sdir / "broken.json"
            bad.write_text("{not json", encoding="utf-8")
            self.assertIsNone(dn_cn.load_session(bad))

    def test_session_lock(self):
        with tempfile.TemporaryDirectory() as td:
            first = dn_cn.SessionLock("cn-lock", td, timeout=0.2)
            first.acquire()
            second = dn_cn.SessionLock("cn-lock", td, timeout=0.2)
            with self.assertRaises(RuntimeError):
                second.acquire()
            first.release()
            second.acquire()
            second.release()

    def test_download_happy_and_skip(self):
        data = bytes(range(256)) * 200
        srv, url = self._start_server(data)
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "a.mp4"
            ok, size, status = dn_cn.download_file(url, dest, "", "T1", expected_size=len(data), quiet=True)
            self.assertTrue(ok)
            self.assertEqual(size, len(data))
            self.assertEqual(status, "downloaded")
            self.assertEqual(dest.read_bytes(), data)
            self.assertFalse(Path(str(dest) + ".part").exists())
            before = len(srv.requests)
            ok, size, status = dn_cn.download_file(url, dest, "", "T1", expected_size=len(data), quiet=True)
            self.assertTrue(ok)
            self.assertEqual(status, "skipped")
            self.assertEqual(len(srv.requests), before)

    def test_download_resume_from_part_and_416(self):
        data = bytes(range(256)) * 400
        srv, url = self._start_server(data)
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "a.mp4"
            part = Path(str(dest) + ".part")
            part.write_bytes(data[:1000])
            ok, size, status = dn_cn.download_file(url, dest, "", "T2", expected_size=len(data), quiet=True)
            self.assertTrue(ok)
            self.assertEqual(status, "downloaded")
            self.assertEqual(dest.read_bytes(), data)
            self.assertTrue(any(r[2] == "bytes=1000-" for r in srv.requests))
            # 416 with complete .part finalizes without re-downloading.
            dest2 = Path(td) / "b.mp4"
            part2 = Path(str(dest2) + ".part")
            part2.write_bytes(data)
            ok, size, status = dn_cn.download_file(url, dest2, "", "T2b", expected_size=len(data), quiet=True)
            self.assertTrue(ok)
            self.assertEqual(status, "skipped")
            self.assertEqual(dest2.read_bytes(), data)
            self.assertFalse(part2.exists())

    def test_download_ignores_server_that_drops_range(self):
        data = bytes(range(256)) * 400
        srv, url = self._start_server(data, mode="ignore_range")
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "a.mp4"
            Path(str(dest) + ".part").write_bytes(data[:1200])
            ok, size, status = dn_cn.download_file(url, dest, "", "T3", expected_size=len(data), quiet=True)
            self.assertTrue(ok)
            self.assertEqual(size, len(data))
            self.assertEqual(dest.read_bytes(), data)

    def test_download_restarts_on_bad_content_range(self):
        data = bytes(range(256)) * 400
        srv, url = self._start_server(data, mode="bad_range_once")
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "a.mp4"
            Path(str(dest) + ".part").write_bytes(data[:1000])
            ok, size, status = dn_cn.download_file(url, dest, "", "T4", expected_size=len(data), quiet=True)
            self.assertTrue(ok, status)
            self.assertEqual(dest.read_bytes(), data)
            self.assertGreaterEqual(len(srv.requests), 2)

    def test_download_truncated_final_resumes(self):
        data = bytes(range(256)) * 400
        srv, url = self._start_server(data)
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "a.mp4"
            dest.write_bytes(data[:1000])
            ok, size, status = dn_cn.download_file(url, dest, "", "T5", expected_size=len(data), quiet=True)
            self.assertTrue(ok)
            self.assertEqual(status, "downloaded")
            self.assertEqual(dest.read_bytes(), data)
            self.assertTrue(any(r[2] == "bytes=1000-" for r in srv.requests))

    def test_download_incomplete_response_retries(self):
        data = bytes(range(256)) * 3000
        srv, url = self._start_server(data, mode="truncate_once")
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "a.mp4"
            ok, size, status = dn_cn.download_file(url, dest, "", "T6", expected_size=len(data), quiet=True)
            self.assertTrue(ok, status)
            self.assertEqual(size, len(data))
            self.assertEqual(dest.read_bytes(), data)
            self.assertGreaterEqual(len(srv.requests), 2)

    def test_download_rejects_html(self):
        srv, url = self._start_server(b"<html>x</html>", mode="html", content_type="text/html")
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "a.mp4"
            ok, size, status = dn_cn.download_file(url, dest, "", "T7", expected_size=100, quiet=True)
            self.assertFalse(ok)
            self.assertIn("content-type", status)
            self.assertFalse(dest.exists())

    def test_download_refreshes_url_on_403(self):
        data = b"x" * 5000
        srv, good_url = self._start_server(data)
        old_url = good_url.replace("/file", "/old")
        seen = []

        def refresh(current):
            seen.append(current)
            return good_url

        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "a.mp4"
            ok, size, status = dn_cn.download_file(
                old_url, dest, "", "T8", expected_size=len(data), refresh_url=refresh, quiet=True
            )
            self.assertTrue(ok, status)
            self.assertEqual(dest.read_bytes(), data)
            self.assertEqual(len(seen), 1)
            self.assertEqual(srv.requests[0][1], "/old")
            self.assertEqual(srv.requests[1][1], "/file")

    def test_download_stop_event_and_remote_size(self):
        data = b"y" * 4096
        srv, url = self._start_server(data)
        self.assertEqual(dn_cn.remote_size(url, ""), len(data))
        dn_cn._STOP.set()
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "a.mp4"
            ok, size, status = dn_cn.download_file(url, dest, "", "T9", expected_size=len(data), quiet=True)
            self.assertFalse(ok)
            self.assertEqual(status, "stopped")
            self.assertFalse(dest.exists())

    def test_download_text_allowed_only_for_subtitles(self):
        data = b"1\n00:00:01,000 --> 00:00:02,000\nhello\n"
        srv, url = self._start_server(data, content_type="text/plain")
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "a.srt"
            ok, _size, status = dn_cn.download_file(url, dest, "", "S1", expected_size=len(data), quiet=True)
            self.assertFalse(ok)
            self.assertIn("content-type", status)
            ok, size, status = dn_cn.download_file(
                url, dest, "", "S1", expected_size=len(data), quiet=True, allow_text=True
            )
            self.assertTrue(ok, status)
            self.assertEqual(size, len(data))
            self.assertEqual(dest.read_bytes(), data)

    def test_dn_cn_no_tempfile_mktemp(self):
        src = (REPO_ROOT / "bin/dn-cn").read_text(encoding="utf-8")
        self.assertNotIn("tempfile.mktemp", src)
        self.assertIn("base64.urlsafe_b64encode", src)
        self.assertIn("SessionLock", src)


if __name__ == "__main__":
    unittest.main()
