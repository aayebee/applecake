#!/usr/bin/env python3
"""
Laws Builder — seeds and optionally enriches the laws database from laws_seed.json.
Uses Claude API to expand stub entries with additional context when requested.
"""

import json
import sqlite3
from pathlib import Path
from typing import Optional

import anthropic


ENRICH_SYSTEM_PROMPT = """You are a legal researcher specializing in comparative international law.
Given a law stub entry, expand it with accurate, factual information including:
- The precise law name and legal code citation
- The exact punishment range (minimum and maximum)
- Any notable enforcement nuances or famous cases
- Whether the law is actively enforced or largely symbolic

Return ONLY valid JSON with these fields:
{
  "law_name": "precise law name with citation",
  "punishment": "detailed punishment description",
  "notes": "2-3 sentences of enforcement context and notable nuances",
  "source_url": "most reliable source URL"
}
"""


class LawsBuilder:
    def __init__(self, config_path: str = "config.json", db_path: str = "data/applecake.db"):
        with open(config_path) as f:
            self.config = json.load(f)
        self.db_path = db_path

    def _conn(self) -> sqlite3.Connection:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self.db_path)

    def seed_from_json(self, seed_path: str = "data/laws_seed.json") -> int:
        """Load laws from the seed file into the DB. Returns count of laws added."""
        with open(seed_path) as f:
            data = json.load(f)

        # Build country code → name map
        country_map = {c["code"]: c["name"] for c in data.get("countries", [])}
        laws = data.get("laws", [])

        added = 0
        with self._conn() as conn:
            for law in laws:
                country_code = law["country_code"]
                country_name = country_map.get(country_code, country_code)

                # Check if already exists
                existing = conn.execute(
                    "SELECT id FROM laws WHERE country_code=? AND offense_category=? AND law_name=?",
                    (country_code, law["offense_category"], law["law_name"])
                ).fetchone()

                if not existing:
                    conn.execute("""
                        INSERT INTO laws (country, country_code, offense_category, law_name, punishment, notes, source_url)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (
                        country_name,
                        country_code,
                        law["offense_category"],
                        law["law_name"],
                        law["punishment"],
                        law.get("notes", ""),
                        law.get("source_url", "")
                    ))
                    added += 1

        print(f"✓ Seeded {added} law entries from {seed_path}")
        return added

    def enrich_with_claude(self, country_code: Optional[str] = None,
                           offense_category: Optional[str] = None) -> int:
        """Use Claude API to enrich sparse law entries with more detail."""
        api_key = self.config.get("claude_api_key", "")
        if not api_key or api_key == "YOUR_CLAUDE_API_KEY_HERE":
            raise ValueError("Set 'claude_api_key' in config.json before enriching.")

        client = anthropic.Anthropic(api_key=api_key)
        model = self.config.get("claude_model", "claude-sonnet-4-6")

        query = "SELECT id, country, country_code, offense_category, law_name, punishment, notes FROM laws WHERE 1=1"
        params: list = []
        if country_code:
            query += " AND country_code=?"
            params.append(country_code)
        if offense_category:
            query += " AND offense_category=?"
            params.append(offense_category)

        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()

        enriched = 0
        for row in rows:
            law_id, country, cc, category, name, punishment, notes = row

            prompt = f"""Country: {country} ({cc})
Offense Category: {category}
Current Law Name: {name}
Current Punishment: {punishment}
Current Notes: {notes}

Please enrich this entry with accurate, detailed information."""

            try:
                response = client.messages.create(
                    model=model,
                    max_tokens=512,
                    system=[
                        {
                            "type": "text",
                            "text": ENRICH_SYSTEM_PROMPT,
                            "cache_control": {"type": "ephemeral"}
                        }
                    ],
                    messages=[{"role": "user", "content": prompt}]
                )
                raw = response.content[0].text.strip()
                if raw.startswith("```"):
                    raw = raw.split("```")[1]
                    if raw.startswith("json"):
                        raw = raw[4:]
                enriched_data = json.loads(raw)

                with self._conn() as conn:
                    conn.execute("""
                        UPDATE laws SET law_name=?, punishment=?, notes=?, source_url=?
                        WHERE id=?
                    """, (
                        enriched_data.get("law_name", name),
                        enriched_data.get("punishment", punishment),
                        enriched_data.get("notes", notes),
                        enriched_data.get("source_url", ""),
                        law_id
                    ))
                enriched += 1
                print(f"  ✓ Enriched: {country} / {category}")

            except (json.JSONDecodeError, anthropic.APIError) as e:
                print(f"  ✗ Failed to enrich {country}/{category}: {e}")

        print(f"\n✓ Enriched {enriched} law entries")
        return enriched

    def add_law(self, country_code: str, country_name: str, offense_category: str,
                law_name: str, punishment: str, notes: str = "", source_url: str = "") -> int:
        """Manually add or update a single law entry."""
        with self._conn() as conn:
            existing = conn.execute(
                "SELECT id FROM laws WHERE country_code=? AND offense_category=?",
                (country_code, offense_category)
            ).fetchone()

            if existing:
                conn.execute("""
                    UPDATE laws SET law_name=?, punishment=?, notes=?, source_url=?
                    WHERE country_code=? AND offense_category=?
                """, (law_name, punishment, notes, source_url, country_code, offense_category))
                return existing[0]
            else:
                cursor = conn.execute("""
                    INSERT INTO laws (country, country_code, offense_category, law_name, punishment, notes, source_url)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (country_name, country_code, offense_category, law_name, punishment, notes, source_url))
                return cursor.lastrowid

    def get_laws_for(self, offense_category: str,
                     country_codes: Optional[list[str]] = None) -> list[dict]:
        """Retrieve all laws for a given offense category, optionally filtered by countries."""
        query = "SELECT country, country_code, offense_category, law_name, punishment, notes, source_url FROM laws WHERE offense_category=?"
        params: list = [offense_category]

        if country_codes:
            placeholders = ",".join("?" * len(country_codes))
            query += f" AND country_code IN ({placeholders})"
            params.extend(country_codes)

        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()

        return [
            {
                "country": r[0], "country_code": r[1], "offense_category": r[2],
                "law_name": r[3], "punishment": r[4], "notes": r[5], "source_url": r[6]
            }
            for r in rows
        ]

    def get_coverage_report(self) -> dict:
        """Show how many laws exist per country per category."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT country_code, offense_category, COUNT(*) FROM laws GROUP BY country_code, offense_category"
            ).fetchall()

        report: dict = {}
        for cc, cat, count in rows:
            if cc not in report:
                report[cc] = {}
            report[cc][cat] = count
        return report
