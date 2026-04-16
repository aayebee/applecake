#!/usr/bin/env python3
"""
Violation Analyzer — uses Claude API to identify legally/socially violating
actions that characters commit in scraped TV show scripts.
"""

import json
import sqlite3
from pathlib import Path
from typing import Optional

import anthropic


SYSTEM_PROMPT = """You are a legal and cultural analyst specializing in media studies.
Your job is to analyze TV show scripts and identify specific actions taken by characters
that would constitute legal violations or serious social offenses if performed by a real person
in the real world.

Focus on actions that vary significantly in legal treatment across different countries — e.g.:
- Hate speech / mocking disabled or minority groups
- Blasphemy or religious mockery
- Public indecency or nudity
- Defamation or false accusations
- Physical assault or threats
- Drug use or possession
- Public disorder or disturbance
- Animal abuse

For each violation, classify it into one of these exact offense categories:
hate_speech | blasphemy | public_indecency | defamation | assault | obscenity | drug_use | public_disorder

Rate severity 1 (minor) to 5 (extreme).

Return ONLY valid JSON — an array of objects with these exact fields:
[
  {
    "character": "character name",
    "action_summary": "concise description of what they did (1-2 sentences)",
    "offense_category": "one of the categories above",
    "severity": 1-5,
    "episode_context": "brief note on the episode context"
  }
]

If no clear violations exist, return an empty array [].
"""


class ViolationAnalyzer:
    def __init__(self, config_path: str = "config.json", db_path: str = "data/applecake.db"):
        with open(config_path) as f:
            self.config = json.load(f)

        api_key = self.config.get("claude_api_key", "")
        if not api_key or api_key == "YOUR_CLAUDE_API_KEY_HERE":
            raise ValueError("Set 'claude_api_key' in config.json before running the analyzer.")

        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = self.config.get("claude_model", "claude-sonnet-4-6")
        self.db_path = db_path

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _already_analyzed(self, episode_id: str) -> bool:
        with self._conn() as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM violations WHERE episode_id = ?", (episode_id,)
            ).fetchone()[0]
        return count > 0

    def analyze_episode(self, episode_id: str, force: bool = False) -> list[dict]:
        """Analyze a single episode for violations. Returns list of violation dicts."""
        if not force and self._already_analyzed(episode_id):
            print(f"  → {episode_id} already analyzed, skipping")
            return []

        with self._conn() as conn:
            row = conn.execute(
                "SELECT title, script_text, show_id FROM episodes WHERE id = ?", (episode_id,)
            ).fetchone()

        if not row:
            print(f"  ✗ Episode {episode_id} not found in DB")
            return []

        title, script_text, show_id = row
        if not script_text:
            print(f"  ✗ No script text for {episode_id}")
            return []

        # Truncate very long scripts to ~8000 words to stay within token limits
        words = script_text.split()
        if len(words) > 8000:
            script_text = " ".join(words[:8000]) + "\n[...script truncated...]"

        print(f"  → Analyzing {episode_id}: {title}")

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=2048,
                system=[
                    {
                        "type": "text",
                        "text": SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"}
                    }
                ],
                messages=[
                    {
                        "role": "user",
                        "content": f"Show: {show_id}\nEpisode: {title}\n\n--- SCRIPT ---\n{script_text}"
                    }
                ]
            )

            raw = response.content[0].text.strip()
            # Strip markdown code fences if present
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            violations = json.loads(raw)

        except json.JSONDecodeError as e:
            print(f"  ✗ JSON parse error for {episode_id}: {e}")
            return []
        except anthropic.APIError as e:
            print(f"  ✗ Claude API error for {episode_id}: {e}")
            return []

        # Save to DB
        saved = []
        with self._conn() as conn:
            for v in violations:
                conn.execute("""
                    INSERT INTO violations (episode_id, character, action_summary, offense_category, severity)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    episode_id,
                    v.get("character", "Unknown"),
                    v.get("action_summary", ""),
                    v.get("offense_category", "public_disorder"),
                    v.get("severity", 1)
                ))
                saved.append(v)

        print(f"  ✓ Found {len(saved)} violation(s) in {episode_id}")
        return saved

    def analyze_all_unprocessed(self, show_id: Optional[str] = None) -> int:
        """Analyze all episodes that haven't been analyzed yet."""
        with self._conn() as conn:
            if show_id:
                rows = conn.execute(
                    "SELECT id FROM episodes WHERE show_id=? AND script_text IS NOT NULL",
                    (show_id,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id FROM episodes WHERE script_text IS NOT NULL"
                ).fetchall()

        episode_ids = [r[0] for r in rows]
        analyzed = 0

        for ep_id in episode_ids:
            results = self.analyze_episode(ep_id)
            if results:
                analyzed += 1

        print(f"\n✓ Analyzed {analyzed} new episodes")
        return analyzed

    def list_violations(self, show_id: Optional[str] = None, offense_category: Optional[str] = None) -> list[dict]:
        """List all violations from the DB."""
        query = """
            SELECT v.id, v.episode_id, e.show_id, v.character, v.action_summary,
                   v.offense_category, v.severity, e.title
            FROM violations v
            JOIN episodes e ON v.episode_id = e.id
            WHERE 1=1
        """
        params: list = []

        if show_id:
            query += " AND e.show_id = ?"
            params.append(show_id)
        if offense_category:
            query += " AND v.offense_category = ?"
            params.append(offense_category)

        query += " ORDER BY v.severity DESC, v.id"

        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()

        return [
            {
                "id": r[0], "episode_id": r[1], "show_id": r[2], "character": r[3],
                "action_summary": r[4], "offense_category": r[5], "severity": r[6],
                "episode_title": r[7]
            }
            for r in rows
        ]
