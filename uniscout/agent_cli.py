"""Separate CLI entry point for agentic services; legacy uniscout.cli is untouched."""
import argparse
import os
import yaml
from uniscout.core.agentic_db import connect_agentic
from uniscout.llm.ollama_client import OllamaClient
from uniscout.browser.obscura_client import ObscuraClient
from uniscout.services.agentic_service import AgenticResearchService


def load_settings():
    with open("config/agentic.yaml", encoding="utf-8") as f:
        settings = yaml.safe_load(f) or {}
    env_url = os.getenv("OBSCURA_CDP_URL")
    if env_url:
        settings.setdefault("browser", {})["cdp_url"] = env_url
    return settings


def doctor(_):
    cfg = load_settings()
    llm = cfg.get("llm", {})
    model = OllamaClient(llm.get("base_url"), llm.get("model"),
                         int(llm.get("timeout_seconds", 180)))
    print("Nemotron / Ollama:", model.health())
    browser = cfg.get("browser", {})
    print("Obscura CDP:", browser.get("cdp_url"))
    print("Notion configured:", bool(os.getenv("NOTION_API_KEY") and os.getenv("NOTION_DATABASE_ID")))
    con = connect_agentic()
    print("Agentic database tables: ready")
    con.close()


def research(args):
    settings = load_settings()
    service = AgenticResearchService(settings)
    result = service.research_page(args.url, args.country, args.instructions)
    print(yaml.safe_dump(result, sort_keys=False, allow_unicode=True))


def main():
    parser = argparse.ArgumentParser(prog="uniscout-agent")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init").set_defaults(func=lambda _: (
        connect_agentic().close(), print("Agentic tables created; legacy data preserved.")
    ))
    sub.add_parser("doctor").set_defaults(func=doctor)
    r = sub.add_parser("research-page")
    r.add_argument("--url", required=True)
    r.add_argument("--country", default=None)
    r.add_argument("--instructions", default="Extract Master's programme details for Fall 2027.")
    r.set_defaults(func=research)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()