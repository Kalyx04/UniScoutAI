"""Minimal Notion API client."""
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
        r = requests.request(method, f"{self.api_base}{path}", headers=self.headers,
                             timeout=30, **kw)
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

    def update_database(self, database_id, properties):
        return self._req("PATCH", f"/databases/{database_id}", json={"properties": properties})

    def archive_page(self, page_id):
        return self._req("PATCH", f"/pages/{page_id}", json={"archived": True})
