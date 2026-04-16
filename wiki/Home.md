# Popsicle — YouTube Script Generator Wiki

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

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Add your Claude API key to config.json
# "claude_api_key": "sk-ant-..."

# Seed the laws database
python main.py build-laws

# Start scraping South Park
python main.py scrape --show south_park --seasons 1-3

# Analyze for violations
python main.py analyze --show south_park

# See what video ideas you have
python main.py list violations

# Generate a script
python main.py generate --violation 1

# Rebuild this wiki
python main.py wiki
```
