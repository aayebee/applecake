#!/usr/bin/env python3
"""
Script Generator — uses Claude API to generate full narrated YouTube video scripts
in listicle format: "What would happen to [Character] if they did [X] in [N] countries?"
"""

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

import anthropic


SCRIPT_SYSTEM_PROMPT = """You are a YouTube script writer for the channel "Popsicle".
You write entertaining, educational listicle-style narration scripts.

The format is: "What would actually happen to [Character] if they [did X] in [N] different countries?"

Your scripts must:
1. Open with a punchy 2-3 sentence HOOK that teases the most shocking entry
2. Give a brief INTRO (3-5 sentences) setting up who the character is and what they did
3. Cover each country in a dedicated section with:
   - Country name as a clear header
   - The specific law that applies (name it precisely)
   - The exact punishment they'd face
   - 2-4 sentences of entertaining context — comparisons, historical notes, famous cases, funny ironies
   - A transition sentence leading to the next country
4. End with an OUTRO: brief reflection on what this reveals about global law differences, then a CTA ("If this surprised you, hit like and subscribe...")

Tone: Informative but entertaining. Think "as if a smart friend explained it to you."
Do NOT be preachy. Let the facts speak. Use contrast and irony naturally.
Target: ~1400 words total (≈8 minutes at 175 words per minute narration pace).

Return the script as clean markdown with ## headers for sections.
"""


class ScriptGenerator:
    def __init__(self, config_path: str = "config.json", db_path: str = "data/applecake.db"):
        with open(config_path) as f:
            self.config = json.load(f)

        api_key = self.config.get("claude_api_key", "")
        if not api_key or api_key == "YOUR_CLAUDE_API_KEY_HERE":
            raise ValueError("Set 'claude_api_key' in config.json before generating scripts.")

        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = self.config.get("claude_model", "claude-sonnet-4-6")
        self.db_path = db_path
        self.scripts_dir = Path(self.config["generation"].get("scripts_dir", "./scripts"))
        self.scripts_dir.mkdir(parents=True, exist_ok=True)
        self.target_words = self.config["generation"].get("target_word_count", 1400)
        self.default_countries = self.config["generation"].get(
            "default_countries", ["US", "UK", "DE", "RU", "CN", "SG", "SA", "JP", "BR", "IN"]
        )

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _get_violation(self, violation_id: int) -> Optional[dict]:
        with self._conn() as conn:
            row = conn.execute("""
                SELECT v.id, v.episode_id, v.character, v.action_summary, v.offense_category,
                       v.severity, e.title, e.show_id
                FROM violations v JOIN episodes e ON v.episode_id = e.id
                WHERE v.id = ?
            """, (violation_id,)).fetchone()
        if not row:
            return None
        return {
            "id": row[0], "episode_id": row[1], "character": row[2],
            "action_summary": row[3], "offense_category": row[4],
            "severity": row[5], "episode_title": row[6], "show_id": row[7]
        }

    def _get_laws(self, offense_category: str, country_codes: list[str]) -> list[dict]:
        placeholders = ",".join("?" * len(country_codes))
        with self._conn() as conn:
            rows = conn.execute(f"""
                SELECT country, country_code, law_name, punishment, notes
                FROM laws
                WHERE offense_category=? AND country_code IN ({placeholders})
                ORDER BY country
            """, [offense_category] + country_codes).fetchall()
        return [
            {"country": r[0], "country_code": r[1], "law_name": r[2],
             "punishment": r[3], "notes": r[4]}
            for r in rows
        ]

    def _build_laws_context(self, laws: list[dict]) -> str:
        lines = []
        for law in laws:
            lines.append(
                f"**{law['country']} ({law['country_code']})**\n"
                f"  Law: {law['law_name']}\n"
                f"  Punishment: {law['punishment']}\n"
                f"  Context: {law['notes']}"
            )
        return "\n\n".join(lines)

    def generate(self, violation_id: int,
                 country_codes: Optional[list[str]] = None) -> Optional[dict]:
        """Generate a full video script for a violation. Returns script dict or None."""
        violation = self._get_violation(violation_id)
        if not violation:
            print(f"  ✗ Violation {violation_id} not found")
            return None

        country_codes = country_codes or self.default_countries
        laws = self._get_laws(violation["offense_category"], country_codes)

        if not laws:
            print(f"  ✗ No laws found for category '{violation['offense_category']}' and given countries")
            return None

        laws_context = self._build_laws_context(laws)
        countries_list = ", ".join(law["country"] for law in laws)

        user_prompt = f"""Generate a YouTube script for this scenario:

**Show:** {violation['show_id'].replace('_', ' ').title()}
**Episode:** {violation['episode_title']}
**Character:** {violation['character']}
**What they did:** {violation['action_summary']}
**Offense Category:** {violation['offense_category'].replace('_', ' ').title()}
**Severity:** {violation['severity']}/5
**Countries to cover:** {countries_list}

---
**LAWS REFERENCE DATA** (use this as your factual basis — do not fabricate):

{laws_context}
---

Target word count: ~{self.target_words} words.
Write the full narration script now."""

        print(f"  → Generating script for violation {violation_id}: {violation['character']} / {violation['action_summary'][:60]}...")

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=[
                    {
                        "type": "text",
                        "text": SCRIPT_SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"}
                    }
                ],
                messages=[{"role": "user", "content": user_prompt}]
            )
            script_text = response.content[0].text.strip()

        except anthropic.APIError as e:
            print(f"  ✗ Claude API error: {e}")
            return None

        word_count = len(script_text.split())
        countries_json = json.dumps(country_codes)

        with self._conn() as conn:
            cursor = conn.execute("""
                INSERT INTO video_scripts (violation_id, countries, script_markdown, word_count)
                VALUES (?, ?, ?, ?)
            """, (violation_id, countries_json, script_text, word_count))
            script_id = cursor.lastrowid

        # Save as markdown file
        safe_char = re.sub(r"[^\w]", "_", violation["character"].lower())
        safe_show = violation["show_id"]
        filename = f"{safe_show}_{violation['episode_id']}_v{violation_id}_{safe_char}.md"
        filepath = self.scripts_dir / filename

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"# {violation['character']} — {violation['action_summary']}\n\n")
            f.write(f"**Show:** {violation['show_id'].replace('_', ' ').title()}  \n")
            f.write(f"**Episode:** {violation['episode_title']}  \n")
            f.write(f"**Offense:** {violation['offense_category'].replace('_', ' ').title()}  \n")
            f.write(f"**Countries:** {countries_list}  \n")
            f.write(f"**Word Count:** {word_count}  \n")
            f.write(f"**Generated:** {datetime.utcnow().strftime('%Y-%m-%d')}  \n\n")
            f.write("---\n\n")
            f.write(script_text)

        print(f"  ✓ Script saved: {filepath} ({word_count} words)")
        return {
            "id": script_id,
            "violation_id": violation_id,
            "character": violation["character"],
            "action_summary": violation["action_summary"],
            "countries": country_codes,
            "word_count": word_count,
            "filepath": str(filepath)
        }

    def list_scripts(self) -> list[dict]:
        """List all generated scripts."""
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT vs.id, vs.violation_id, v.character, v.action_summary,
                       vs.word_count, vs.generated_at, vs.countries
                FROM video_scripts vs
                JOIN violations v ON vs.violation_id = v.id
                ORDER BY vs.generated_at DESC
            """).fetchall()
        return [
            {
                "id": r[0], "violation_id": r[1], "character": r[2],
                "action_summary": r[3], "word_count": r[4],
                "generated_at": r[5], "countries": json.loads(r[6] or "[]")
            }
            for r in rows
        ]

    def regenerate(self, script_id: int,
                   country_codes: Optional[list[str]] = None) -> Optional[dict]:
        """Delete an existing script and regenerate it."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT violation_id FROM video_scripts WHERE id=?", (script_id,)
            ).fetchone()
            if row:
                conn.execute("DELETE FROM video_scripts WHERE id=?", (script_id,))

        if not row:
            print(f"  ✗ Script {script_id} not found")
            return None

        return self.generate(row[0], country_codes)
