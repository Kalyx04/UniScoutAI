"""The "UniScout Universities" Notion database: one row per university."""
import os

from uniscout.core.envfile import load_env
from uniscout.integrations.notion import setup

ENV_KEY = "NOTION_UNIVERSITIES_DB_ID"
TITLE = "UniScout Universities"
SCHEMA = {
    "Name": {"title": {}},
    "Country": {"select": {}},
    "City": {"rich_text": {}},
    "Website": {"url": {}},
    "Study page": {"url": {}},
    "Result": {"select": {}},
    "Computing programmes": {"rich_text": {}},
    "English pages": {"checkbox": {}},
    "ROR ID": {"rich_text": {}},
}


def _text(value):
    return [{"type": "text", "text": {"content": (value or "")[:1900]}}]


class UniversityTable:
    """Create the database if needed, then add or update one row at a time."""

    def __init__(self, settings):
        load_env()
        self.client = setup.get_client(settings)
        if not self.client:
            raise RuntimeError("NOTION_API_KEY is missing in .env.")
        self.db_id = os.getenv(ENV_KEY) or self._create(settings)
        self.existing = self._existing()

    def _create(self, settings):
        # Put it on the same page as the programmes database.
        programmes = setup.database_id(settings)
        parent = self.client.get_database(programmes)["parent"] if programmes else {}
        if parent.get("type") != "page_id":
            raise RuntimeError(
                "Create the programmes database first (Notion tab), so the university "
                "database can be placed on the same page.")
        db_id = self.client.create_database(parent["page_id"], TITLE, SCHEMA)["id"]
        setup.set_env_value(ENV_KEY, db_id)
        return db_id

    def _existing(self):
        """ROR ID -> page id, so a re-run updates rows instead of repeating them."""
        out, cursor = {}, None
        while True:
            data = self.client.query_database(self.db_id, cursor)
            for page in data["results"]:
                cell = page["properties"].get("ROR ID", {}).get("rich_text", [])
                if cell:
                    out[cell[0]["plain_text"]] = page["id"]
            cursor = data.get("next_cursor")
            if not data.get("has_more"):
                return out

    def upsert(self, uni):
        programmes = uni.get("programmes", [])
        label = {"master": " (Master)", "bachelor": " (Bachelor)"}
        listing = "; ".join(p["name"] + label.get(p["level"], "") for p in programmes)
        props = {
            "Name": {"title": _text(uni["name"])},
            "Country": {"select": {"name": uni["country"]}},
            "City": {"rich_text": _text(uni.get("city"))},
            "Website": {"url": uni.get("website") or None},
            "Study page": {"url": (uni.get("study_url") or None)},
            "Result": {"select": {"name": uni["status"]}},
            "Computing programmes": {"rich_text": _text(listing)},
            "English pages": {"checkbox": bool(uni.get("english"))},
            "ROR ID": {"rich_text": _text(uni["ror_id"])},
        }
        page_id = self.existing.get(uni["ror_id"])
        if page_id:
            self.client.update_page(page_id, props)
            return page_id
        links = [{"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {
            "rich_text": [{"type": "text", "text": {
                "content": p["name"], "link": {"url": p["url"][:2000]}}}]}}
            for p in programmes]
        page_id = self.client.create_page(self.db_id, props, children=links)["id"]
        self.existing[uni["ror_id"]] = page_id
        return page_id
