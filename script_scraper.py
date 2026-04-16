#!/usr/bin/env python3
"""
Script Scraper — fetches TV show scripts from Springfield! Springfield.
"""

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Optional

import requests
from bs4 import BeautifulSoup


class ScriptScraper:
    def __init__(self, config_path: str = "config.json", db_path: str = "data/applecake.db"):
        with open(config_path) as f:
            self.config = json.load(f)

        self.delay = self.config["scrape"].get("delay_seconds", 2)
        self.db_path = db_path
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (compatible; research-bot/1.0)"
        })
        self._init_db()

    def _init_db(self):
        with self._conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS shows (
                    id TEXT PRIMARY KEY,
                    name TEXT,
                    start_year INTEGER,
                    scrape_url TEXT,
                    script_url_prefix TEXT
                );
                CREATE TABLE IF NOT EXISTS episodes (
                    id TEXT PRIMARY KEY,
                    show_id TEXT,
                    season INTEGER,
                    episode INTEGER,
                    title TEXT,
                    script_text TEXT,
                    scraped_at DATETIME DEFAULT (datetime('now'))
                );
                CREATE TABLE IF NOT EXISTS violations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    episode_id TEXT,
                    character TEXT,
                    action_summary TEXT,
                    offense_category TEXT,
                    severity INTEGER,
                    analyzed_at DATETIME DEFAULT (datetime('now'))
                );
                CREATE TABLE IF NOT EXISTS laws (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    country TEXT,
                    country_code TEXT,
                    offense_category TEXT,
                    law_name TEXT,
                    punishment TEXT,
                    notes TEXT,
                    source_url TEXT
                );
                CREATE TABLE IF NOT EXISTS video_scripts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    violation_id INTEGER,
                    countries TEXT,
                    script_markdown TEXT,
                    word_count INTEGER,
                    generated_at DATETIME DEFAULT (datetime('now'))
                );
            """)

        # Seed shows from shows.json
        shows_path = Path("data/shows.json")
        if shows_path.exists():
            with open(shows_path) as f:
                shows = json.load(f)
            with self._conn() as conn:
                for show in shows:
                    conn.execute("""
                        INSERT OR IGNORE INTO shows (id, name, start_year, scrape_url, script_url_prefix)
                        VALUES (?, ?, ?, ?, ?)
                    """, (show["id"], show["name"], show["start_year"],
                          show["scrape_url"], show["script_url_prefix"]))

    def _conn(self) -> sqlite3.Connection:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self.db_path)

    def _get(self, url: str) -> Optional[BeautifulSoup]:
        try:
            resp = self.session.get(url, timeout=15)
            resp.raise_for_status()
            return BeautifulSoup(resp.text, "html.parser")
        except Exception as e:
            print(f"  ✗ Fetch failed {url}: {e}")
            return None

    def _episode_id(self, show_id: str, season: int, episode: int) -> str:
        return f"{show_id}_s{season:02d}e{episode:02d}"

    def _is_scraped(self, episode_id: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM episodes WHERE id = ? AND script_text IS NOT NULL", (episode_id,)
            ).fetchone()
        return row is not None

    def list_episodes(self, show_id: str) -> list[dict]:
        """Return all episode stubs from the show's episode list page."""
        with self._conn() as conn:
            row = conn.execute("SELECT scrape_url FROM shows WHERE id = ?", (show_id,)).fetchone()
        if not row:
            print(f"  ✗ Show '{show_id}' not found in DB")
            return []

        soup = self._get(row[0])
        if not soup:
            return []

        episodes = []
        for link in soup.select("a[href*='view_episode_scripts']"):
            href = link.get("href", "")
            # Extract season/episode from URL like ?tv-show=south-park&episode=s01e01
            match = re.search(r"episode=s(\d+)e(\d+)", href)
            if match:
                s, e = int(match.group(1)), int(match.group(2))
                episodes.append({
                    "show_id": show_id,
                    "season": s,
                    "episode": e,
                    "title": link.get_text(strip=True),
                    "episode_id": self._episode_id(show_id, s, e),
                    "slug": f"s{s:02d}e{e:02d}"
                })
        return episodes

    def scrape_episode(self, show_id: str, season: int, episode: int) -> Optional[str]:
        """Scrape a single episode's script. Returns script text or None."""
        ep_id = self._episode_id(show_id, season, episode)

        if self._is_scraped(ep_id):
            print(f"  → {ep_id} already scraped, skipping")
            return None

        with self._conn() as conn:
            row = conn.execute(
                "SELECT script_url_prefix FROM shows WHERE id = ?", (show_id,)
            ).fetchone()
        if not row:
            return None

        url = f"{row[0]}s{season:02d}e{episode:02d}"
        soup = self._get(url)
        if not soup:
            return None

        # Springfield! Springfield wraps scripts in <div class="scrolling-script-container">
        container = soup.find("div", class_="scrolling-script-container")
        if not container:
            # Fallback: look for the main text block
            container = soup.find("div", class_=re.compile(r"script", re.I))

        if not container:
            print(f"  ✗ No script container found for {ep_id}")
            return None

        script_text = container.get_text(separator="\n").strip()
        title_tag = soup.find("h3") or soup.find("h2") or soup.find("title")
        title = title_tag.get_text(strip=True) if title_tag else f"S{season:02d}E{episode:02d}"

        with self._conn() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO episodes (id, show_id, season, episode, title, script_text)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (ep_id, show_id, season, episode, title, script_text))

        print(f"  ✓ {ep_id} — {title} ({len(script_text):,} chars)")
        return script_text

    def scrape_season(self, show_id: str, season: int, max_episodes: int = 50) -> int:
        """Scrape all episodes of a season. Returns count of newly scraped episodes."""
        print(f"\n[Scraping] {show_id} Season {season}")
        count = 0
        for ep_num in range(1, max_episodes + 1):
            result = self.scrape_episode(show_id, season, ep_num)
            if result is None and ep_num > 3:
                # A few consecutive misses likely means season ended
                with self._conn() as conn:
                    found = conn.execute(
                        "SELECT COUNT(*) FROM episodes WHERE show_id=? AND season=? AND episode>=?",
                        (show_id, season, ep_num - 2)
                    ).fetchone()[0]
                if found == 0:
                    break
            elif result:
                count += 1
            time.sleep(self.delay)
        return count

    def scrape_show(self, show_id: str, seasons: Optional[list[int]] = None) -> int:
        """Scrape all (or specified) seasons. Returns total episodes scraped."""
        episodes = self.list_episodes(show_id)
        if not episodes:
            print(f"  ✗ Could not list episodes for {show_id}")
            return 0

        available_seasons = sorted(set(e["season"] for e in episodes))
        if seasons:
            available_seasons = [s for s in available_seasons if s in seasons]

        total = 0
        for season in available_seasons:
            total += self.scrape_season(show_id, season)

        print(f"\n✓ Total scraped: {total} episodes")
        return total

    def get_episode(self, episode_id: str) -> Optional[dict]:
        """Retrieve a scraped episode from DB."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id, show_id, season, episode, title, script_text FROM episodes WHERE id = ?",
                (episode_id,)
            ).fetchone()
        if not row:
            return None
        return {
            "id": row[0], "show_id": row[1], "season": row[2],
            "episode": row[3], "title": row[4], "script_text": row[5]
        }

    def list_scraped(self, show_id: Optional[str] = None) -> list[dict]:
        """List all scraped episodes."""
        with self._conn() as conn:
            if show_id:
                rows = conn.execute(
                    "SELECT id, show_id, season, episode, title FROM episodes WHERE show_id=? AND script_text IS NOT NULL ORDER BY season, episode",
                    (show_id,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, show_id, season, episode, title FROM episodes WHERE script_text IS NOT NULL ORDER BY show_id, season, episode"
                ).fetchall()
        return [{"id": r[0], "show_id": r[1], "season": r[2], "episode": r[3], "title": r[4]} for r in rows]
