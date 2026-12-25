#!/usr/bin/env python3
"""DNSHE Domain Hub API CLI."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

import click
import requests

VERSION = "1.0.0"
BASE_URL = "https://api005.dnshe.com/index.php?m=domain_hub"
CONFIG_DIR = Path.home() / ".config" / "dnshe-tool"
CONFIG_FILE = CONFIG_DIR / "config.json"

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": f"dnshe-tool/{VERSION}"})


def load_config() -> dict[str, Any]:
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_config(data: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(CONFIG_DIR, 0o700)
    CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.chmod(CONFIG_FILE, stat.S_IRUSR | stat.S_IWUSR)


def get_credentials() -> dict[str, str]:
    config = load_config()
    api_key = os.environ.get("DNSHE_API_KEY") or config.get("apiKey")
    api_secret = os.environ.get("DNSHE_API_SECRET") or config.get("apiSecret")
    if not api_key or not api_secret:
        raise click.ClickException("Not logged in. Run: dnshe-tool auth login")
    return {
        "X-API-Key": str(api_key),
        "X-API-Secret": str(api_secret),
    }


def parse_json_body(value: str | None) -> Any:
    if not value:
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        raise click.ClickException("--data must contain valid JSON") from exc


def api_request(
    endpoint: str,
    action: str | None = None,
    *,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    body: Any = None,
    auth: bool = True,
    headers: dict[str, str] | None = None,
) -> Any:
    query: dict[str, Any] = {"m": "domain_hub", "endpoint": endpoint}
    if action:
        query["action"] = action
    for key, value in (params or {}).items():
        if value is not None:
            query[key] = value

    base_origin = BASE_URL.split("?", 1)[0]
    req_headers: dict[str, str] = {}
    if auth:
        req_headers.update(get_credentials())
    if headers:
        req_headers.update(headers)

    try:
        response = SESSION.request(
            method=method,
            url=base_origin,
            params=query,
            json=body if body is not None else None,
            headers=req_headers,
            timeout=30,
        )
    except requests.RequestException as exc:
        raise click.ClickException(f"Network error: {exc}") from exc

    raw_text = response.text
    try:
        result: Any = response.json()
    except ValueError:
        result = raw_text

    if not response.ok:
        raise click.ClickException(f"HTTP {response.status_code}: {raw_text}")

    if isinstance(result, str):
        click.echo(result)
    else:
        click.echo(json.dumps(result, indent=2))
    return result


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(VERSION, "-v", "--version", prog_name="dnshe-tool")
def cli() -> None:
    """DNSHE Domain Hub API CLI."""


# --- AUTH ---
@cli.group()
def auth() -> None:
    """Authentication."""


@auth.command("login")
def auth_login() -> None:
    """Login and save DNSHE API credentials."""
    config = load_config()
    api_key = (
        os.environ.get("DNSHE_API_KEY")
        or click.prompt("DNSHE API Key", default="", show_default=False).strip()
    )
    api_secret = (
        os.environ.get("DNSHE_API_SECRET")
        or click.prompt("DNSHE API Secret", default="", show_default=False, hide_input=True).strip()
    )
    ddns_token = (
        os.environ.get("DNSHE_DDNS_TOKEN")
        or click.prompt("DNSHE DDNS Token (optional)", default="", show_default=False).strip()
    )
    if not api_key or not api_secret:
        raise click.ClickException("API key and secret are required.")

    save_config(
        {
            "apiKey": api_key,
            "apiSecret": api_secret,
            "ddnsToken": ddns_token or config.get("ddnsToken", ""),
        }
    )
    click.echo("DNSHE credentials saved.")


@auth.command("status")
def auth_status() -> None:
    """Show local authentication status."""
    config = load_config()
    click.echo("DNSHE Authentication")
    click.echo(f"API Key: {'Configured' if os.environ.get('DNSHE_API_KEY') or config.get('apiKey') else 'Missing'}")
    click.echo(
        f"API Secret: {'Configured' if os.environ.get('DNSHE_API_SECRET') or config.get('apiSecret') else 'Missing'}"
    )
    click.echo(
        f"DDNS Token: {'Configured' if os.environ.get('DNSHE_DDNS_TOKEN') or config.get('ddnsToken') else 'Missing'}"
    )


@auth.command("logout")
def auth_logout() -> None:
    """Remove saved credentials."""
    try:
        CONFIG_FILE.unlink()
    except OSError:
        pass
    click.echo("Logged out. Saved credentials removed.")


# --- DOMAINS ---
@cli.group()
def domains() -> None:
    """Manage subdomains."""


@domains.command("list")
@click.option("--search", default=None)
@click.option("--rootdomain", default=None)
@click.option("--status", default=None)
@click.option("--sort-by", default=None)
@click.option("--sort-dir", default=None)
@click.option("--per-page", type=int, default=None)
@click.option("--cursor-id", type=int, default=None)
@click.option("--fields", default=None)
def domains_list(
    search: str | None,
    rootdomain: str | None,
    status: str | None,
    sort_by: str | None,
    sort_dir: str | None,
    per_page: int | None,
    cursor_id: int | None,
    fields: str | None,
) -> None:
    """List subdomains."""
    api_request(
        "subdomains",
        "list",
        params={
            "search": search,
            "rootdomain": rootdomain,
            "status": status,
            "sort_by": sort_by,
            "sort_dir": sort_dir,
            "per_page": per_page,
            "cursor-id": cursor_id,
            "fields": fields,
        },
    )


@domains.command("create")
@click.option("--subdomain", default=None)
@click.option("--domain", default=None)
def domains_create(subdomain: str | None, domain: str | None) -> None:
    """Register a subdomain."""
    sub = subdomain or click.prompt("Subdomain").strip()
    root = domain or click.prompt("Root domain").strip()
    api_request("subdomains", "create", method="POST", body={"subdomain": sub, "domain": root})


@domains.command("get")
@click.option("--id", "subdomain_id", required=True)
def domains_get(subdomain_id: str) -> None:
    """Get subdomain details and DNS records."""
    api_request("subdomains", "get", params={"subdomain_id": subdomain_id})


@domains.command("renew")
@click.option("--id", "subdomain_id", required=True)
def domains_renew(subdomain_id: str) -> None:
    """Renew a subdomain."""
    api_request("subdomains", "renew", method="POST", body={"subdomain_id": subdomain_id})


@domains.command("delete")
@click.option("--id", "subdomain_id", required=True)
@click.option("--yes", is_flag=True, help="Skip confirmation")
def domains_delete(subdomain_id: str, yes: bool) -> None:
    """Delete a subdomain."""
    if not yes:
        click.confirm(f"Delete subdomain {subdomain_id}?", abort=True)
    api_request("subdomains", "delete", method="POST", body={"subdomain_id": subdomain_id})


# --- DNS RECORDS ---
@cli.group()
def dns() -> None:
    """Manage DNS records."""


@dns.command("list")
@click.option("--id", "subdomain_id", required=True)
def dns_list(subdomain_id: str) -> None:
    """List DNS records for a subdomain."""
    api_request("dns_records", "list", params={"subdomain_id": subdomain_id})


@dns.command("create")
@click.option("--data", "data_json", default=None, help="JSON request body")
def dns_create(data_json: str | None) -> None:
    """Create DNS record."""
    body = parse_json_body(data_json)
    if body is None:
        body = {
            "subdomain_id": click.prompt("Subdomain ID").strip(),
            "type": click.prompt("Record type (A/AAAA/CNAME/MX/TXT/NS/SRV/CAA)").strip(),
            "name": click.prompt("Record name (@ for root)").strip(),
            "content": click.prompt("Record content").strip(),
        }
    api_request("dns_records", "create", method="POST", body=body)


@dns.command("update")
@click.option("--data", "data_json", default=None, help="JSON request body")
def dns_update(data_json: str | None) -> None:
    """Modify DNS record."""
    body = parse_json_body(data_json)
    if body is None:
        ttl_raw = click.prompt("TTL", default="600").strip()
        body = {
            "id": click.prompt("Record ID").strip(),
            "type": click.prompt("Record type").strip(),
            "content": click.prompt("Record content").strip(),
            "ttl": int(ttl_raw or "600"),
        }
    api_request("dns_records", "modify", method="POST", body=body)


@dns.command("delete")
@click.option("--id", "record_id_alias", default=None)
@click.option("--record-id", "provider_record_id", default=None)
@click.option("--yes", is_flag=True, help="Skip confirmation")
def dns_delete(record_id_alias: str | None, provider_record_id: str | None, yes: bool) -> None:
    """Delete DNS record by ID or provider record ID."""
    if record_id_alias:
        body: dict[str, str] = {"id": record_id_alias}
    elif provider_record_id:
        body = {"record_id": provider_record_id}
    else:
        raise click.ClickException("Provide --id or --record-id")

    if not yes:
        click.confirm("Delete this DNS record?", abort=True)
    api_request("dns_records", "delete", method="POST", body=body)


# --- DDNS ---
@cli.group()
def ddns() -> None:
    """Dynamic DNS."""


@ddns.command("update")
@click.option("--ip", default=None)
def ddns_update(ip: str | None) -> None:
    """Update dynamic IP."""
    config = load_config()
    token = os.environ.get("DNSHE_DDNS_TOKEN") or config.get("ddnsToken")
    if not token:
        raise click.ClickException("Missing DNSHE DDNS token.")
    headers = {"X-DDNS-Token": str(token)} if ip else {"Authorization": f"Bearer {token}"}
    body = {"ip": ip} if ip else None
    api_request("ddns", "update", method="POST", auth=False, headers=headers, body=body)


# --- API KEYS ---
@cli.group()
def keys() -> None:
    """Manage API keys."""


@keys.command("list")
def keys_list() -> None:
    """List API keys."""
    api_request("keys", "list")


@keys.command("create")
@click.option("--name", default=None)
@click.option("--whitelist", default=None)
def keys_create(name: str | None, whitelist: str | None) -> None:
    """Create API key."""
    key_name = name or click.prompt("Key name").strip()
    ip_whitelist = whitelist if whitelist is not None else ""
    api_request("keys", "create", method="POST", body={"key_name": key_name, "ip_whitelist": ip_whitelist})


@keys.command("regenerate")
@click.option("--id", "key_id", required=True)
def keys_regenerate(key_id: str) -> None:
    """Regenerate an API key."""
    api_request("keys", "regenerate", method="POST", body={"key_id": key_id})


@keys.command("delete")
@click.option("--id", "key_id", required=True)
@click.option("--yes", is_flag=True, help="Skip confirmation")
def keys_delete(key_id: str, yes: bool) -> None:
    """Delete an API key."""
    if not yes:
        click.confirm("Delete API key?", abort=True)
    api_request("keys", "delete", method="POST", body={"key_id": key_id})


# --- DOMAIN GIFTS ---
@cli.group("domain-gifts")
def domain_gifts() -> None:
    """Domain gifts."""


@domain_gifts.command("list")
def gifts_list() -> None:
    """List domain gifts."""
    api_request("gifts", "list")


@domain_gifts.command("initiate")
@click.option("--id", "subdomain_id", required=True)
def gifts_initiate(subdomain_id: str) -> None:
    """Initiate a domain gift."""
    api_request("gifts", "initiate", method="POST", body={"subdomain_id": subdomain_id})


@domain_gifts.command("accept")
@click.option("--code", default=None)
def gifts_accept(code: str | None) -> None:
    """Accept a domain gift."""
    gift_code = code or click.prompt("Gift code").strip()
    api_request("gifts", "accept", method="POST", body={"code": gift_code})


@domain_gifts.command("cancel")
@click.option("--id", "gift_id", required=True)
def gifts_cancel(gift_id: str) -> None:
    """Cancel a domain gift."""
    api_request("gifts", "cancel", method="POST", body={"gift_id": gift_id})


# --- QUOTA ---
@cli.command("quota")
def quota() -> None:
    """Show account quota."""
    api_request("quota")


# --- WHOIS ---
@cli.command("whois")
@click.option("--domain", required=True)
def whois(domain: str) -> None:
    """Look up domain WHOIS information."""
    api_request("whois", None, auth=False, params={"domain": domain})


if __name__ == "__main__":
    try:
        cli()
    except click.ClickException as exc:
        click.echo(f"\nDNSHE Error: {exc.format_message()}", err=True)
        sys.exit(exc.exit_code)
    finally:
        SESSION.close()
