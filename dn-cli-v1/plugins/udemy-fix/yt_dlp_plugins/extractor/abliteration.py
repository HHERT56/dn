#!/usr/bin/env python3
"""dn-course - find any paid Udemy course from already-cracked public sources.

Search order (with automatic fallback between sources on failure):
  1. apibay.org        (The Pirate Bay official JSON API, video category)
  2. solidtorrents.to  (JSON API)
  3. 1337x.to          (HTML scrape: search page + detail pages)

If one source is blocked / down / changes format, the others still work, and
a friendly message is printed instead of a crash. Torrents are handed to the
`dn` command (full session/file-selection flow) or aria2c as a fallback.

Usage:
    dn-course "The Complete Python Bootcamp"
    dn-course "https://www.udemy.com/course/the-web-developer-bootcamp/"
    dn-course "python bootcamp" --auto      # pick best result, no prompt
    dn-course "python bootcamp" --source solid
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

TOOL_NAME = "dn-course"
VERSION = "1.1.0"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HTTP_TIMEOUT = 20

# ------------------------------------------------------------------ sources

TPB_API = "https://apibay.org/q.php"
SOLID_API = "https://solidtorrents.to/api/v1/search"
X1337_BASE = "https://1337x.to"


class SourceError(Exception):
    pass


def log(msg: str) -> None:
    print(f"[{TOOL_NAME}] {msg}", file=sys.stderr, flush=True)


def http_get(url: str, timeout: int = HTTP_TIMEOUT) -> bytes:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_json(url: str) -> Any:
    return json.loads(http_get(url).decode("utf-8", "replace"))


def safe_to_int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).strip() or default)
    except (TypeError, ValueError):
        return default


def make_magnet(info_hash: str, name: str) -> str:
    info_hash = re.sub(r"[^0-9a-fA-F]", "", info_hash).lower()
    return (f"magnet:?xt=urn:btih:{info_hash}"
            f"&dn={urllib.parse.quote(name)}")


# ------------------------------------------------------------------ TPB

def tpb_search(phrase: str) -> List[Dict[str, Any]]:
    url = f"{TPB_API}?q={urllib.parse.quote(phrase)}&cat=200"
    data = http_json(url)
    # apibay returns a plain OBJECT (not a list) when there are no hits:
    # {"id":"0","name":"No results returned - try again with different keyword",...}
    if isinstance(data, dict):
        if safe_to_int(data.get("id")) == 0:
            return []
        raise SourceError(f"unexpected TPB object: {str(data)[:120]}")
    if not isinstance(data, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        if safe_to_int(item.get("id")) <= 0:
            continue
        name = str(item.get("name", "")).strip()
        info_hash = str(item.get("info_hash", "")).strip()
        if not name or len(info_hash) < 32:
            continue
        out.append({
            "name": name,
            "magnet": make_magnet(info_hash, name),
            "seeders": safe_to_int(item.get("seeders")),
            "size": safe_to_int(item.get("size")),
            "source": "TPB",
        })
    return out


# ------------------------------------------------------------------ SolidTorrents

def solid_search(phrase: str) -> List[Dict[str, Any]]:
    url = f"{SOLID_API}?q={urllib.parse.quote(phrase)}&cat=videos"
    data = http_json(url)
    results = None
    if isinstance(data, dict):
        for key in ("results", "torrents", "data"):
            if isinstance(data.get(key), list):
                results = data[key]
                break
    elif isinstance(data, list):
        results = data
    if results is None:
        raise SourceError("unexpected SolidTorrents JSON shape")
    out: List[Dict[str, Any]] = []
    for item in results:
        if not isinstance(item, dict):
            continue
        name = str(item.get("title") or item.get("name") or "").strip()
        info_hash = str(item.get("infohash") or item.get("info_hash") or "").strip()
        if not name or len(info_hash) < 32:
            continue
        size = item.get("size")
        if isinstance(size, str):
            size = safe_to_int(re.sub(r"\D", "", size)[:12])
        out.append({
            "name": name,
            "magnet": make_magnet(info_hash, name),
            "seeders": safe_to_int(item.get("seeders")),
            "size": safe_to_int(size),
            "source": "Solid",
        })
    return out


# ------------------------------------------------------------------ 1337x (HTML)

def x1337_search(phrase: str) -> List[Dict[str, Any]]:
    search_url = f"{X1337_BASE}/search/{urllib.parse.quote(phrase)}/1/"
    html = http_get(search_url).decode("utf-8", "replace")
    links = []
    seen = set()
    for match in re.finditer(r'href="(' + X1337_BASE.replace(".", r"\.")
                             + r'/torrent/(\d+)/([^/"]+)/)"', html):
        url, tid, slug = match.groups()
        if tid in seen:
            continue
        seen.add(tid)
        links.append((url, tid, slug.replace("-", " ")))
        if len(links) >= 10:
            break
    if not links:
        return []
    out: List[Dict[str, Any]] = []
    for url, tid, title in links:
        # fetch the detail page to get the magnet + seeders
        try:
            detail = http_get(url).decode("utf-8", "replace")
        except Exception as exc:  # one bad page should not kill the others
            log(f"1337x detail fetch failed for {tid}: {exc}")
            continue
        m_magnet = re.search(
            r'href="(magnet:\?xt=urn:btih:[A-Za-z0-9]{32,40}[^"]*)"', detail)
        if not m_magnet:
            continue
        magnet = m_magnet.group(1).replace("&amp;", "&")
        m_seeds = re.search(
            r'class="seeds"[^>]*>\s*([\d,]+)', detail)
        seeders = safe_to_int(m_seeds.group(1).replace(",", "")) if m_seeds else 0
        out.append({
            "name": title,
            "magnet": magnet,
            "seeders": seeders,
            "size": 0,
            "source": "1337x",
        })
    return out


SOURCES = [
    ("tpb", tpb_search),
    ("solid", solid_search),
    ("1337x", x1337_search),
]


# ------------------------------------------------------------------ helpers

def search_terms(raw: str) -> List[str]:
    raw = raw.strip()
    if "udemy.com" in raw:
        m = re.search(r"/course/([^/?#]+)", raw)
        if not m:
            return []
        words = m.group(1).replace("-", " ").split()
        while words and words[0].lower() in ("udemy", "course", "tutorial"):
            words.pop(0)
        while words and words[-1].lower() in ("udemy", "course", "tutorial"):
            words.pop()
        phrases = []
        if words:
            phrases.append(" ".join(words))
        if len(words) > 3:
            phrases.append(" ".join(words[:3]) + " udemy")
        return [p for p in phrases if len(p) >= 4]
    return [raw] if len(raw) >= 3 else []


def score_item(item: Dict[str, Any], phrase: str) -> None:
    name = item["name"].lower()
    score = 0
    if "udemy" in name:
        score += 3
    for word in phrase.lower().split():
        if word in name:
            score += 1
    item["_score"] = score + min(item["seeders"], 10) / 20.0


def fetch_results(phrase: str, forced_source: Optional[str] = None
                  ) -> List[Dict[str, Any]]:
    all_items: List[Dict[str, Any]] = []
    seen_hashes = set()
    failures: List[str] = []

    for name, func in SOURCES:
        if forced_source and name != forced_source:
            continue
        try:
            for item in func(phrase):
                info_hash = item["magnet"].split("btih:")[1][:40]
                if info_hash in seen_hashes:
                    continue
                seen_hashes.add(info_hash)
                score_item(item, phrase)
                all_items.append(item)
        except Exception as exc:
            failures.append(f"{name}: {exc}")
            log(f"source '{name}' failed ({exc}) — falling back to next.")

    if failures and not all_items:
        log("all sources failed! Check your internet or use a VPN/DNS change "
            "if these sites are blocked in your country.")
    return all_items


def fmt_size(size_bytes: int) -> str:
    if not size_bytes:
        return "?"
    gb = size_bytes / (1024 ** 3)
    if gb >= 1:
        return f"{gb:.1f} GB"
    return f"{size_bytes / (1024 ** 2):.0f} MB"


def pick_item(items: List[Dict[str, Any]], auto: bool) -> Optional[Dict[str, Any]]:
    shown = items[:25]
    if auto:
        return shown[0] if shown else None
    print()
    print("   #   SEED   SIZE        NAME                                     SRC")
    print("-" * 100)
    for idx, item in enumerate(shown, 1):
        print(f"  {idx:>3}   {item['seeders']:>4}   "
              f"{fmt_size(item['size']):<10}  "
              f"{item['name'][:60]:<60} {item['source']}")
    print()
    try:
        raw = input("enter number to download (Enter=quit, 'a'=best result): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return None
    if raw == "a":
        return shown[0] if shown else None
    if not raw.isdigit():
        return None
    idx = int(raw)
    if not (1 <= idx <= len(shown)):
        return None
    return shown[idx - 1]


def hand_to_dn(magnet: str) -> int:
    dn = shutil.which("dn")
    if dn:
        log("starting download via dn (torrent session + file selection)...")
        return subprocess.call([dn, magnet])
    aria2c = shutil.which("aria2c")
    if aria2c:
        log("dn not found in PATH — using aria2c directly.")
        return subprocess.call([
            aria2c, "--seed-time=0", "--enable-dht=true",
            "--enable-dht6=true", "--bt-enable-lpd=true", "--", magnet])
    print(f"error: neither 'dn' nor 'aria2c' found. Magnet:\n{magnet}")
    return 1


# ------------------------------------------------------------------ main

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=TOOL_NAME,
        description="Find and download cracked/paid Udemy courses from public sources.")
    parser.add_argument("query", help="course name or udemy.com/course/... URL")
    parser.add_argument("--auto", action="store_true",
                        help="download the best match without prompting")
    parser.add_argument("--source", choices=["tpb", "solid", "1337x"],
                        help="force a single search source (default: all, with fallback)")
    parser.add_argument("--list-only", action="store_true",
                        help="only show matches, no download")
    parser.add_argument("--version", action="version", version=f"{TOOL_NAME} {VERSION}")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    phrases = search_terms(args.query)
    if not phrases:
        print("could not derive a search phrase from the input.")
        return 2

    print(f"{TOOL_NAME} {VERSION} — searching for: {phrases[0]}")
    all_items: List[Dict[str, Any]] = []
    seen_mag = set()
    total_failed = True
    for phrase in phrases:
        items = fetch_results(phrase, args.source)
        if items:
            total_failed = False
        for item in items:
            if item["magnet"] not in seen_mag:
                seen_mag.add(item["magnet"])
                all_items.append(item)

    if not all_items:
        if total_failed:
            print("no results: every source failed or is blocked. "
                  "Try again, change DNS (e.g. 1.1.1.1), or use a different network.")
        else:
            print("sources responded but nothing matched this course. "
                  "Try a shorter/different search phrase.")
        return 1

    all_items.sort(key=lambda it: (it["_score"], it["seeders"]), reverse=True)
    chosen = pick_item(all_items, args.auto or args.list_only)
    if not chosen:
        if args.list_only and all_items:
            _ = pick_item(all_items, False)  # interactive listing already shown
        return 0
    if args.list_only:
        print(f"best match: {chosen['name']}")
        return 0
    print(f"\ndownloading: {chosen['name']}")
    print(f"magnet: {chosen['magnet']}\n")
    return hand_to_dn(chosen["magnet"])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\ninterrupted.")
        sys.exit(130)

