"""Minimal Notion API client. Sync is disabled until credentials and database ID exist."""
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

    def create_page(self, database_id, properties):
        response = requests.post(
            f"{self.api_base}/pages",
            headers=self.headers,
            json={"parent": {"database_id": database_id}, "properties": properties},
            timeout=30,
        )
        response.raise_for_status()
        return response.json()
