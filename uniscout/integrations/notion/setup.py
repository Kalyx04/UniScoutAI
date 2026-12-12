"""Notion connection check, database creation and property mapping."""
import os
from pathlib import Path

from uniscout.core.envfile import load_env
from uniscout.integrations.notion.client import NotionClient

ROOT = Path(__file__).resolve().parents[3]

# record field -> (Notion property name, type)
FIELD_MAP = {
    "institution_name": ("Institution", "rich_text"),
    "degree_level": ("Degree", "rich_text"),
    "subject_area": ("Subject", "rich_text"),
    "study_language": ("Language", "rich_text"),
    "duration": ("Duration", "rich_text"),
    "tuition_fee": ("Tuition", "rich_text"),
    "fee_currency": ("Currency", "rich_text"),
    "application_deadline": ("Deadline", "rich_text"),
    "intake": ("Intake", "rich_text"),
    "city_campus": ("City", "rich_text"),
    "entry_requirements": ("Entry requirements", "rich_text"),
    "required_documents": ("Required documents", "rich_text"),
    "scholarships": ("Scholarships", "rich_text"),
    "contact_details": ("Contact", "rich_text"),
    "official_application_url": ("Application URL", "url"),
}
EXTRA_PROPS = {  # not taken from fields
    "Country": ("select", {"select": {}}),
    "Status": ("select", {"select": {}}),
    "Source URL": ("url", {"url": {}}),
}


def get_client(settings):
    load_env()
    n = settings.get("notion", {})
    key = os.getenv(n.get("api_key_env", "NOTION_API_KEY"))
    return NotionClient(key, n.get("api_version", "2022-06-28"),
                        n.get("api_base", "https://api.notion.com/v1")) if key else None


def database_id(settings):
    load_env()
    return os.getenv(settings.get("notion", {}).get("database_id_env", "NOTION_DATABASE_ID"))


def check(settings):
    """Return a dict describing whether Notion is ready to receive records."""
    out = {"key_ok": False, "integration": None, "database_set": False,
           "database_ok": False, "title_property": None, "properties": {},
           "message": ""}
    client = get_client(settings)
    if not client:
        out["message"] = "NOTION_API_KEY is missing in .env."
        return out
    try:
        out["integration"] = client.me().get("name")
        out["key_ok"] = True
    except Exception as exc:
        out["message"] = f"Notion rejected the API key: {exc}"
        return out
    db = database_id(settings)
    out["database_set"] = bool(db)
    if not db:
        out["message"] = ("NOTION_DATABASE_ID is missing. Share a database with the "
                          "integration, or create one from the dashboard.")
        return out
    try:
        info = client.get_database(db)
    except Exception as exc:
        out["message"] = (f"Database not accessible ({exc}). Share it with the "
                          f"'{out['integration']}' integration (••• > Connections).")
        return out
    props = {k: v["type"] for k, v in info["properties"].items()}
    out.update(database_ok=True, properties=props,
               title_property=next((k for k, t in props.items() if t == "title"), None))
    out["message"] = "Notion is ready."
    return out


def ensure_schema(settings):
    """Add any missing UniScout columns to the target database."""
    st = check(settings)
    if not st["database_ok"]:
        return st
    want = {name: {typ: {}} for _, (name, typ) in FIELD_MAP.items()}
    want.update({n: spec for n, (_, spec) in EXTRA_PROPS.items()})
    missing = {n: spec for n, spec in want.items() if n not in st["properties"]}
    if missing:
        get_client(settings).update_database(database_id(settings), missing)
        st = check(settings)
    return st


def create_database(settings, parent_page_id, title="UniScout Programmes"):
    client = get_client(settings)
    props = {"Name": {"title": {}}}
    for _, (name, typ) in FIELD_MAP.items():
        props[name] = {typ: {}}
    for name, (_, spec) in EXTRA_PROPS.items():
        props[name] = spec
    db = client.create_database(parent_page_id, title, props)
    set_env_value("NOTION_DATABASE_ID", db["id"])
    return db["id"]


def set_env_value(key, value):
    path = ROOT / ".env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [l for l in lines if not l.startswith(f"{key}=")]
    lines.append(f'{key}="{value}"')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[key] = value


def list_pages(settings):
    client = get_client(settings)
    pages = []
    for p in client.search_pages():
        title = "".join(t["plain_text"] for prop in p["properties"].values()
                        if prop["type"] == "title" for t in prop["title"])
        pages.append({"id": p["id"], "title": title or "(untitled)"})
    return pages


def build_properties(record, country, schema):
    """Fill only the properties that exist in the target database."""
    f = record["fields"]
    props = {}
    title_prop = next((k for k, t in schema.items() if t == "title"), "Name")
    name = f["programme_name"]["value"] or "Untitled programme"
    inst = f["institution_name"]["value"] or ""
    props[title_prop] = {"title": [{"type": "text", "text": {
        "content": (f"{name} - {inst}" if inst else name)[:200]}}]}
    for field, (prop, typ) in FIELD_MAP.items():
        value = f[field]["value"]
        if value and schema.get(prop) == typ:
            props[prop] = ({"url": value[:2000]} if typ == "url" else
                           {"rich_text": [{"type": "text", "text": {"content": value[:1900]}}]})
    if schema.get("Country") == "select" and country:
        props["Country"] = {"select": {"name": country}}
    if schema.get("Status") == "select":
        props["Status"] = {"select": {"name": record["overall_status"]}}
    if schema.get("Source URL") == "url" and record["sources"]:
        props["Source URL"] = {"url": record["sources"][0][:2000]}
    return props
