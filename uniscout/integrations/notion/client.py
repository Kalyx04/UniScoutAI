"""Minimal Notion API client."""
import time

import requests


class NotionClient:
    def __init__(self, api_key, api_version="2022-06-28",
                 api_base="https://api.notion.com/v1"):
        self.api_base = api_base.rstrip("/")
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Notion-Version": api_version,
            "Content-Type": "application/json",
        }

    def _req(self, method, path, **kw):
        for attempt in range(5):
            r = requests.request(method, f"{self.api_base}{path}", headers=self.headers,
                                 timeout=30, **kw)
            if r.status_code != 429 or attempt == 4:  # 429 = rate limited
                break
            time.sleep(float(r.headers.get("Retry-After", 2)))
        r.raise_for_status()
        return r.json()

    def me(self):
        return self._req("GET", "/users/me")

    def get_database(self, database_id):
        return self._req("GET", f"/databases/{database_id}")

    def search_pages(self, limit=50):
        return self._req("POST", "/search", json={
            "filter": {"property": "object", "value": "page"}, "page_size": limit,
        })["results"]

    def create_database(self, parent_page_id, title, properties):
        return self._req("POST", "/databases", json={
            "parent": {"type": "page_id", "page_id": parent_page_id},
            "title": [{"type": "text", "text": {"content": title}}],
            "properties": properties,
        })

    def create_page(self, database_id, properties, children=None):
        return self._req("POST", "/pages", json={
            "parent": {"database_id": database_id}, "properties": properties,
            **({"children": children} if children else {}),
        })

    def query_database(self, database_id, cursor=None):
        body = {"page_size": 100, **({"start_cursor": cursor} if cursor else {})}
        return self._req("POST", f"/databases/{database_id}/query", json=body)

    def update_page(self, page_id, properties):
        return self._req("PATCH", f"/pages/{page_id}", json={"properties": properties})

    def update_database(self, database_id, properties):
        return self._req("PATCH", f"/databases/{database_id}", json={"properties": properties})

    def archive_page(self, page_id):
        return self._req("PATCH", f"/pages/{page_id}", json={"archived": True})
