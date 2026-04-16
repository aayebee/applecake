#!/usr/bin/env python3
"""
Wiki Builder — auto-generates GitHub wiki markdown pages from the database.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path


class WikiBuilder:
    def __init__(self, config_path: str = "config.json", db_path: str = "data/applecake.db"):
        with open(config_path) as f:
            self.config = json.load(f)
        self.db_path = db_path
        self.wiki_dir = Path(self.config.get("wiki", {}).get("wiki_dir", "./wiki"))
        self.wiki_dir.mkdir(parents=True, exist_ok=True)

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _write(self, filename: str, content: str):
        path = self.wiki_dir / filename
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"  ✓ {path}")

    def build_all(self):
        """Generate all wiki pages."""
        print("\n[Wiki Builder] Generating pages...")
        self.build_home()
        self.build_laws_page()
        self.build_scripts_index()
        self.build_video_ideas()
        self.build_shows_index()
        print("✓ Wiki pages generated\n")

    def build_home(self):
        now = datetime.utcnow().strftime("%Y-%m-%d")
        content = f"""# Popsicle — YouTube Script Generator Wiki

Welcome to the Popsicle project wiki. This system generates educational listicle YouTube scripts
answering: **"What would actually happen to [TV character] if they [did something] in [N] countries?"**

## Quick Navigation

| Page | Description |
|------|-------------|
| [Laws by Country](Laws-By-Country) | Full database of laws per country per offense type |
| [Shows & Scripts Index](Shows-Index) | All scraped episodes and violation counts |
| [Video Ideas](Video-Ideas) | Auto-ranked list of best script candidates |
| [Generated Scripts](Generated-Scripts) | Index of all generated video scripts |

## Pipeline Overview

```
1. python main.py scrape --show south_park --seasons 1-5
   ↓ Downloads episode scripts from Springfield! Springfield

2. python main.py analyze --show south_park
   ↓ Claude AI identifies character violations in each script

3. python main.py build-laws
   ↓ Seeds/updates the laws database from data/laws_seed.json

4. python main.py generate --violation <ID> --countries US,DE,RU,SG,SA,JP,CN,BR,IN,UK
   ↓ Claude AI writes a full ~1400-word narrated YouTube script

5. python main.py wiki
   ↓ Rebuilds all wiki pages from current DB state
```

## Adding a New Show

1. Add entry to `data/shows.json`
2. Run `python main.py scrape --show <show_id>`
3. Run `python main.py analyze --show <show_id>`
4. Pick violations with `python main.py list violations --show <show_id>`
5. Generate scripts with `python main.py generate --violation <ID>`

---
*Auto-generated {now}*
"""
        self._write("Home.md", content)

    def build_laws_page(self):
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT country, country_code, offense_category, law_name, punishment, notes, source_url FROM laws ORDER BY country, offense_category"
            ).fetchall()

        # Group by country
        countries: dict = {}
        for row in rows:
            country, cc, category, law_name, punishment, notes, source = row
            if country not in countries:
                countries[country] = []
            countries[country].append({
                "category": category, "law_name": law_name,
                "punishment": punishment, "notes": notes, "source": source
            })

        lines = ["# Laws by Country\n\n"]
        lines.append("This page documents how different countries treat common offense categories.\n\n")
        lines.append("**Offense Categories:** hate_speech | blasphemy | public_indecency | defamation | assault | obscenity | drug_use | public_disorder\n\n")
        lines.append("---\n\n")

        for country, laws in sorted(countries.items()):
            lines.append(f"## {country}\n\n")
            for law in sorted(laws, key=lambda x: x["category"]):
                lines.append(f"### {law['category'].replace('_', ' ').title()}\n\n")
                lines.append(f"**Law:** {law['law_name']}  \n")
                lines.append(f"**Punishment:** {law['punishment']}  \n")
                if law["notes"]:
                    lines.append(f"**Context:** {law['notes']}  \n")
                if law["source"]:
                    lines.append(f"**Source:** [{law['source']}]({law['source']})  \n")
                lines.append("\n")

        now = datetime.utcnow().strftime("%Y-%m-%d")
        lines.append(f"---\n*Auto-generated {now} — {len(rows)} law entries across {len(countries)} countries*\n")
        self._write("Laws-By-Country.md", "".join(lines))

    def build_scripts_index(self):
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT vs.id, v.character, v.action_summary, v.offense_category,
                       e.show_id, e.title, vs.word_count, vs.generated_at,
                       vs.countries
                FROM video_scripts vs
                JOIN violations v ON vs.violation_id = v.id
                JOIN episodes e ON v.episode_id = e.id
                ORDER BY vs.generated_at DESC
            """).fetchall()

        lines = ["# Generated Scripts\n\n"]

        if not rows:
            lines.append("*No scripts generated yet. Run `python main.py generate --violation <ID>` to create one.*\n")
        else:
            lines.append(f"**Total scripts:** {len(rows)}\n\n")
            lines.append("| # | Character | Action | Show | Episode | Words | Countries | Generated |\n")
            lines.append("|---|-----------|--------|------|---------|-------|-----------|----------|\n")
            for row in rows:
                sid, char, action, category, show, ep_title, words, gen_at, countries_json = row
                countries = json.loads(countries_json or "[]")
                short_action = action[:50] + "..." if len(action) > 50 else action
                short_ep = ep_title[:30] + "..." if ep_title and len(ep_title) > 30 else (ep_title or "")
                lines.append(
                    f"| {sid} | {char} | {short_action} | {show} | {short_ep} | "
                    f"{words} | {', '.join(countries)} | {gen_at[:10] if gen_at else ''} |\n"
                )

        now = datetime.utcnow().strftime("%Y-%m-%d")
        lines.append(f"\n---\n*Auto-generated {now}*\n")
        self._write("Generated-Scripts.md", "".join(lines))

    def build_video_ideas(self):
        """Rank violations by severity + uniqueness as video ideas."""
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT v.id, v.character, v.action_summary, v.offense_category,
                       v.severity, e.show_id, e.title,
                       (SELECT COUNT(*) FROM video_scripts vs WHERE vs.violation_id = v.id) as script_count
                FROM violations v
                JOIN episodes e ON v.episode_id = e.id
                ORDER BY v.severity DESC, script_count ASC, v.id
            """).fetchall()

        lines = ["# Video Ideas\n\n"]
        lines.append("Violations ranked by severity. Items with `scripts: 0` have not yet been turned into videos.\n\n")
        lines.append("To generate a script: `python main.py generate --violation <ID>`\n\n")

        if not rows:
            lines.append("*No violations analyzed yet. Run `python main.py analyze --show south_park` first.*\n")
        else:
            lines.append("| ID | Character | Action | Category | Severity | Show | Episode | Scripts |\n")
            lines.append("|----|-----------|--------|----------|----------|------|---------|--------|\n")
            for row in rows:
                vid, char, action, category, severity, show, ep_title, script_count = row
                short_action = action[:60] + "..." if len(action) > 60 else action
                short_ep = ep_title[:25] + "..." if ep_title and len(ep_title) > 25 else (ep_title or "")
                stars = "★" * severity + "☆" * (5 - severity)
                lines.append(
                    f"| {vid} | {char} | {short_action} | {category} | {stars} | "
                    f"{show} | {short_ep} | {script_count} |\n"
                )

        now = datetime.utcnow().strftime("%Y-%m-%d")
        lines.append(f"\n---\n*Auto-generated {now} — {len(rows)} total violation(s) identified*\n")
        self._write("Video-Ideas.md", "".join(lines))

    def build_shows_index(self):
        with self._conn() as conn:
            shows = conn.execute("SELECT id, name, start_year FROM shows").fetchall()
            episodes = conn.execute(
                "SELECT show_id, COUNT(*), SUM(CASE WHEN script_text IS NOT NULL THEN 1 ELSE 0 END) FROM episodes GROUP BY show_id"
            ).fetchall()
            violations = conn.execute(
                "SELECT e.show_id, COUNT(*) FROM violations v JOIN episodes e ON v.episode_id = e.id GROUP BY e.show_id"
            ).fetchall()

        ep_map = {r[0]: (r[1], r[2]) for r in episodes}
        viol_map = {r[0]: r[1] for r in violations}

        lines = ["# Shows & Scripts Index\n\n"]

        for show_id, show_name, start_year in shows:
            total_eps, scraped_eps = ep_map.get(show_id, (0, 0))
            total_viols = viol_map.get(show_id, 0)
            lines.append(f"## {show_name} ({start_year}–)\n\n")
            lines.append(f"- **Episodes scraped:** {scraped_eps} / {total_eps}\n")
            lines.append(f"- **Violations identified:** {total_viols}\n\n")

            if scraped_eps > 0:
                eps = conn.execute(
                    "SELECT id, season, episode, title FROM episodes WHERE show_id=? AND script_text IS NOT NULL ORDER BY season, episode",
                    (show_id,)
                ).fetchall()
                lines.append("| Episode ID | Season | Ep | Title |\n")
                lines.append("|------------|--------|----|-------|\n")
                for ep in eps:
                    lines.append(f"| {ep[0]} | {ep[1]} | {ep[2]} | {ep[3] or ''} |\n")
                lines.append("\n")

        now = datetime.utcnow().strftime("%Y-%m-%d")
        lines.append(f"---\n*Auto-generated {now}*\n")
        self._write("Shows-Index.md", "".join(lines))
