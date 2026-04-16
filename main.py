#!/usr/bin/env python3
"""
Popsicle — YouTube Script Generator CLI
Usage: python main.py <command> [options]
"""

import argparse
import json
import sys
from pathlib import Path


def cmd_scrape(args):
    from script_scraper import ScriptScraper
    scraper = ScriptScraper()
    seasons = None
    if args.seasons:
        seasons = _parse_range(args.seasons)
    if args.episode:
        scraper.scrape_episode(args.show, args.season or 1, args.episode)
    elif args.season:
        scraper.scrape_season(args.show, args.season)
    else:
        scraper.scrape_show(args.show, seasons)


def cmd_analyze(args):
    from violation_analyzer import ViolationAnalyzer
    analyzer = ViolationAnalyzer()
    if args.episode:
        analyzer.analyze_episode(args.episode, force=args.force)
    else:
        analyzer.analyze_all_unprocessed(show_id=args.show)


def cmd_build_laws(args):
    from laws_builder import LawsBuilder
    builder = LawsBuilder()
    builder.seed_from_json()
    if args.enrich:
        builder.enrich_with_claude(
            country_code=args.country,
            offense_category=args.category
        )


def cmd_generate(args):
    from script_generator import ScriptGenerator
    gen = ScriptGenerator()
    countries = args.countries.split(",") if args.countries else None
    result = gen.generate(args.violation, country_codes=countries)
    if result:
        print(f"\n✓ Script generated: {result['filepath']}")
        print(f"  Character: {result['character']}")
        print(f"  Action:    {result['action_summary']}")
        print(f"  Words:     {result['word_count']}")


def cmd_wiki(args):
    from wiki_builder import WikiBuilder
    builder = WikiBuilder()
    builder.build_all()


def cmd_list(args):
    if args.resource == "violations":
        _list_violations(args)
    elif args.resource == "scripts":
        _list_scripts(args)
    elif args.resource == "episodes":
        _list_episodes(args)
    elif args.resource == "laws":
        _list_laws(args)
    else:
        print(f"Unknown resource: {args.resource}")
        print("Available: violations, scripts, episodes, laws")


def _list_violations(args):
    from violation_analyzer import ViolationAnalyzer
    analyzer = ViolationAnalyzer.__new__(ViolationAnalyzer)
    analyzer.db_path = "data/applecake.db"
    violations = analyzer.list_violations(
        show_id=getattr(args, "show", None),
        offense_category=getattr(args, "category", None)
    )
    if not violations:
        print("No violations found. Run: python main.py analyze --show south_park")
        return
    print(f"\n{'ID':>4}  {'Character':<15} {'Severity':>8}  {'Category':<20}  {'Episode':<30}  Action")
    print("-" * 110)
    for v in violations:
        stars = "★" * v["severity"] + "☆" * (5 - v["severity"])
        ep = (v["episode_title"] or "")[:28]
        action = v["action_summary"][:50]
        print(f"{v['id']:>4}  {v['character']:<15} {stars:>8}  {v['offense_category']:<20}  {ep:<30}  {action}")


def _list_scripts(args):
    from script_generator import ScriptGenerator
    gen = ScriptGenerator.__new__(ScriptGenerator)
    gen.db_path = "data/applecake.db"
    scripts = gen.list_scripts()
    if not scripts:
        print("No scripts yet. Run: python main.py generate --violation <ID>")
        return
    print(f"\n{'ID':>4}  {'Character':<15} {'Words':>5}  {'Generated':<12}  Action")
    print("-" * 90)
    for s in scripts:
        action = s["action_summary"][:55]
        gen_at = (s["generated_at"] or "")[:10]
        print(f"{s['id']:>4}  {s['character']:<15} {s['word_count']:>5}  {gen_at:<12}  {action}")


def _list_episodes(args):
    from script_scraper import ScriptScraper
    scraper = ScriptScraper.__new__(ScriptScraper)
    scraper.db_path = "data/applecake.db"
    episodes = scraper.list_scraped(show_id=getattr(args, "show", None))
    if not episodes:
        print("No episodes scraped yet. Run: python main.py scrape --show south_park")
        return
    print(f"\n{'Episode ID':<22}  {'S':>3}  {'E':>3}  Title")
    print("-" * 80)
    for ep in episodes:
        print(f"{ep['id']:<22}  {ep['season']:>3}  {ep['episode']:>3}  {ep['title'] or ''}")


def _list_laws(args):
    from laws_builder import LawsBuilder
    builder = LawsBuilder()
    report = builder.get_coverage_report()
    if not report:
        print("No laws in DB yet. Run: python main.py build-laws")
        return
    print(f"\n{'Country':>5}  {'hate_speech':>12}  {'blasphemy':>10}  {'public_indecency':>17}  {'defamation':>11}  {'assault':>8}  {'drug_use':>9}  {'public_disorder':>16}")
    print("-" * 115)
    for cc in sorted(report.keys()):
        cats = report[cc]
        def c(k): return str(cats.get(k, "-"))
        print(f"{cc:>5}  {c('hate_speech'):>12}  {c('blasphemy'):>10}  {c('public_indecency'):>17}  {c('defamation'):>11}  {c('assault'):>8}  {c('drug_use'):>9}  {c('public_disorder'):>16}")


def _parse_range(s: str) -> list[int]:
    """Parse '1-5' into [1,2,3,4,5] or '1,3,5' into [1,3,5]."""
    result = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            result.extend(range(int(a), int(b) + 1))
        else:
            result.append(int(part))
    return result


def main():
    parser = argparse.ArgumentParser(
        prog="popsicle",
        description="Popsicle YouTube Script Generator"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # scrape
    p_scrape = sub.add_parser("scrape", help="Scrape TV show scripts")
    p_scrape.add_argument("--show", default="south_park", help="Show ID (e.g. south_park)")
    p_scrape.add_argument("--seasons", help="Season range: '1-5' or '1,3,5'")
    p_scrape.add_argument("--season", type=int, help="Single season number")
    p_scrape.add_argument("--episode", type=int, help="Single episode number (requires --season)")

    # analyze
    p_analyze = sub.add_parser("analyze", help="Analyze scripts for violations using Claude AI")
    p_analyze.add_argument("--show", help="Filter by show ID")
    p_analyze.add_argument("--episode", help="Analyze a specific episode ID")
    p_analyze.add_argument("--force", action="store_true", help="Re-analyze already processed episodes")

    # build-laws
    p_laws = sub.add_parser("build-laws", help="Seed/update laws database")
    p_laws.add_argument("--enrich", action="store_true", help="Use Claude to enrich law entries")
    p_laws.add_argument("--country", help="Filter enrichment by country code (e.g. DE)")
    p_laws.add_argument("--category", help="Filter enrichment by offense category")

    # generate
    p_gen = sub.add_parser("generate", help="Generate a YouTube video script")
    p_gen.add_argument("--violation", type=int, required=True, help="Violation ID to script")
    p_gen.add_argument("--countries", help="Comma-separated country codes, e.g. US,DE,RU,SG")

    # wiki
    sub.add_parser("wiki", help="Rebuild all GitHub wiki pages")

    # list
    p_list = sub.add_parser("list", help="List database contents")
    p_list.add_argument("resource", choices=["violations", "scripts", "episodes", "laws"])
    p_list.add_argument("--show", help="Filter by show ID")
    p_list.add_argument("--category", help="Filter by offense category")

    args = parser.parse_args()

    dispatch = {
        "scrape": cmd_scrape,
        "analyze": cmd_analyze,
        "build-laws": cmd_build_laws,
        "generate": cmd_generate,
        "wiki": cmd_wiki,
        "list": cmd_list,
    }

    try:
        dispatch[args.command](args)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        sys.exit(0)
    except ValueError as e:
        print(f"\nConfiguration error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
