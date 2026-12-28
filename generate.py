#!/usr/bin/env python3
"""Generate songs from repository markdown through the official MCP servers."""

import argparse
import asyncio
import json
import os
import re
import sys
import time
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
SERVERS = {"suno": "https://api.suno.com/mcp", "ace": "https://acemusic.ai/mcp"}
CALLBACK_PORT = 8765


def load_env():
    """Load the REST generator's optional project environment file."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        env_path = ROOT / ".env"
        if env_path.exists():
            for line in env_path.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    os.environ.setdefault(key.strip(), value.strip())
    else:
        load_dotenv(ROOT / ".env")


def parse_song_md(filepath):
    content = Path(filepath).read_text(encoding="utf-8")
    title = re.search(r"^#\s+(.+)$", content, re.M)
    style = re.search(r"## Style Prompt\s*\n+```\n(.*?)\n```", content, re.S)
    lyrics = re.search(r"## Lyrics\s*\n+```\n(.*?)\n```", content, re.S)
    tags = style.group(1).strip() if style else ""
    bpm = re.search(r"\*\*BPM\*\*\s*\|\s*(\d+)", content)
    return {"title": title.group(1).strip() if title else Path(filepath).stem,
            "tags": tags, "prompt": lyrics.group(1).strip() if lyrics else "",
            "negative_tags": ", ".join(p.strip() for p in re.findall(r"\bno\s+([^,\n]+)", tags, re.I)),
            "bpm": int(bpm.group(1)) if bpm else None}


class OAuthStorage:
    def __init__(self, provider):
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "suno-generate"
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(base, 0o700)
        self.path = base / f"{provider}.json"

    def read(self):
        return json.loads(self.path.read_text()) if self.path.exists() else {}

    def save(self, key, value):
        data = self.read()
        data[key] = value.model_dump(mode="json")
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as output:
            json.dump(data, output)

    async def get_tokens(self):
        from mcp.shared.auth import OAuthToken
        data = self.read().get("tokens")
        return OAuthToken.model_validate(data) if data else None

    async def set_tokens(self, tokens):
        self.save("tokens", tokens)

    async def get_client_info(self):
        from mcp.shared.auth import OAuthClientInformationFull
        data = self.read().get("client")
        return OAuthClientInformationFull.model_validate(data) if data else None

    async def set_client_info(self, client_info):
        self.save("client", client_info)


class Login:
    def __init__(self):
        self.server = None
        self.result = asyncio.get_running_loop().create_future()

    async def redirect(self, url):
        async def handler(reader, writer):
            request = await reader.readline()
            try:
                target = request.decode("ascii").split()[1]
                query = parse_qs(urlsplit(target).query)
                code = query.get("code", [None])[0]
                if code and not self.result.done():
                    self.result.set_result((code, query.get("state", [None])[0]))
                    message = b"Sign-in received. You may close this window."
                else:
                    message = b"Sign-in did not return an authorization code."
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: " + str(len(message)).encode() + b"\r\nConnection: close\r\n\r\n" + message)
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()
        self.server = await asyncio.start_server(handler, "127.0.0.1", CALLBACK_PORT)
        print(f"Open this authorization URL: {url}", flush=True)
        webbrowser.open(url)

    async def callback(self):
        return await asyncio.wait_for(self.result, 300)

    async def close(self):
        if self.server:
            self.server.close()
            await self.server.wait_closed()


class MCPToolRejected(RuntimeError):
    """The MCP server explicitly rejected a tool call."""


def tool_result(result):
    if result.isError:
        text = " ".join(getattr(c, "text", "") for c in result.content).strip()
        if not text and result.structuredContent is not None:
            text = json.dumps(result.structuredContent, ensure_ascii=False)
        raise MCPToolRejected("MCP tool rejected request: " + (text or "no reason provided"))
    if result.structuredContent is not None:
        return result.structuredContent
    for block in result.content:
        text = getattr(block, "text", "")
        try:
            return json.loads(text)
        except (ValueError, TypeError):
            match = re.search(r"```json\s*(.*?)\s*```", text, re.S)
            if match:
                return json.loads(match.group(1))
    raise RuntimeError("MCP tool returned no structured JSON result")


def ace_arguments(song, model):
    args = {"style": song["tags"], "title": song["title"], "lyrics": song["prompt"]}
    if model:
        args["model"] = model
    return args


def suno_arguments(song, model, key):
    args = {"style": song["tags"], "title": song["title"], "lyrics": song["prompt"],
            "idempotency_key": key}
    if song["negative_tags"]:
        args["negative_style"] = song["negative_tags"]
    if model:
        args["model"] = model
    return args


def entries(filepath):
    content = Path(filepath).read_text(encoding="utf-8")
    section = re.search(r"^## Generations\s*$([\s\S]*?)(?=^## |\Z)", content, re.M)
    if not section:
        return []
    return [s for s in re.split(r"(?=^- \*\*)", section.group(1), flags=re.M) if s.strip()]


def recorded_ids(filepath, provider):
    newest_date = datetime.min
    newest_ids = []
    for entry in entries(filepath):
        if provider == "ace":
            ids = re.findall(r"`(so_[A-Za-z0-9_-]+)`", entry)
        else:
            ids = re.findall(r"suno\.com/song/([0-9a-fA-F-]{36})", entry)
        if not ids:
            continue
        match = re.match(r"- \*\*(\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?)\*\*", entry)
        try:
            date = datetime.fromisoformat(match.group(1)) if match else datetime.min
        except ValueError:
            date = datetime.min
        if not newest_ids or date > newest_date:
            newest_date = date
            newest_ids = list(dict.fromkeys(ids))
    return newest_ids


def store_generation(filepath, entry, find_existing=None):
    path = Path(filepath)
    content = path.read_text(encoding="utf-8")
    section = re.search(r"^## Generations\s*$", content, re.M)
    if section:
        end = re.search(r"^## ", content[section.end():], re.M)
        section_end = section.end() + end.start() if end else len(content)
        old = find_existing(content, section.end(), section_end) if find_existing else None
        if old:
            content = content[:old.start()] + entry + content[old.end():]
        else:
            content = content[:section.end()] + "\n\n" + entry + content[section.end():]
    else:
        content = content.rstrip() + "\n\n## Generations\n\n" + entry + "\n"
    path.write_text(content, encoding="utf-8")


def download_file(session, url, target):
    target.parent.mkdir(exist_ok=True)
    with session.get(url, stream=True, timeout=300) as response:
        response.raise_for_status()
        with target.open("wb") as output:
            for chunk in response.iter_content(chunk_size=65536):
                if chunk:
                    output.write(chunk)


def record_songs(filepath, songs, provider="ace"):
    lines = [f"- **{datetime.now():%Y-%m-%d %H:%M}** ({provider} MCP):"]
    for index, song in enumerate(songs, 1):
        if provider == "suno":
            line = f"  - [Clip {index}](https://suno.com/song/{song['id']})"
        else:
            line = f"  - Clip {index}: `{song['id']}`"
            if song.get("song_page"):
                line += f" | [Listen]({song['song_page']})"
        lines.append(line)
    store_generation(filepath, "\n".join(lines))


def add_song_links(filepath, songs, downloaded):
    path = Path(filepath)
    content = path.read_text(encoding="utf-8")
    for song in songs:
        markers = (f"`{song['id']}`", f"suno.com/song/{song['id']})")
        line = next((line for line in content.splitlines() if any(marker in line for marker in markers)), None)
        if not line:
            continue
        updated = line
        if song.get("song_page") and "[Listen](" not in line:
            updated += f" | [Listen]({song['song_page']})"
        if song["id"] in downloaded and ".mp3](" not in line:
            local = downloaded[song["id"]]
            updated += f" | [{local.name}]({os.path.relpath(local, path.parent)})"
        content = content.replace(line, updated, 1)
    path.write_text(content, encoding="utf-8")


async def call(session, name, args):
    return tool_result(await session.call_tool(name, args))


async def submit_song(session, provider, payload):
    if provider == "suno" and "negative_style" in payload:
        usage = await call(session, "account-usage", {})
        if "controls.advanced" not in usage.get("features", []):
            payload = {key: value for key, value in payload.items() if key != "negative_style"}
            print("Advanced controls are unavailable; sending exclusions in the style only.", flush=True)

    tool = "audio-create" if provider == "suno" else "create_song"
    try:
        return await call(session, tool, payload)
    except MCPToolRejected:
        raise
    except Exception as exc:
        key = f" (idempotency key {payload['idempotency_key']})" if provider == "suno" else ""
        raise RuntimeError(f"Submission outcome is unknown{key}. Do not retry blindly; inspect your {provider} library.") from exc


def songs_from(result):
    if isinstance(result, list):
        return result
    songs = result.get("songs", [])
    return songs if isinstance(songs, list) else []


async def suno_status(session, ids, timeout, poll):
    deadline = time.monotonic() + timeout
    while True:
        songs = []
        for clip_id in ids:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Polling timed out; resume with --status")
            song = await asyncio.wait_for(call(session, "audio-retrieve", {"id": clip_id}), remaining)
            songs.append(song)
            print(f"  {clip_id}: {song.get('status', 'unknown')}", flush=True)
        if not poll or all(s.get("status") in ("complete", "error", "failed") for s in songs):
            return songs
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Polling timed out; resume with --status")
        await asyncio.sleep(min(10, remaining))


async def suno_download(session, songs, filepath):
    import requests
    downloaded = {}
    with requests.Session() as client:
        for index, song in enumerate(songs, 1):
            if song.get("status") != "complete":
                continue
            result = await call(session, "audio-download", {"id": song["id"], "format": "mp3"})
            if result.get("requires_credit"):
                print(f"  {song['id']}: download requires a credit; not spending it")
                continue
            url = result.get("download_url") or result.get("url")
            if not url:
                print(f"  {song['id']}: no download URL returned")
                continue
            target = ROOT / "downloads" / f"{Path(filepath).stem}-clip{index}-{song['id'][:8]}.mp3"
            download_file(client, url, target)
            downloaded[song["id"]] = target
            print(f"  Saved: {target}")
    return downloaded


async def ace_status(session, ids, timeout, poll):
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Polling timed out; resume with --status")
        result = await asyncio.wait_for(call(session, "get_song", {"ids": ids}), remaining)
        songs = songs_from(result)
        if {s.get("id") for s in songs} != set(ids):
            raise RuntimeError("ACE Music did not return all recorded song IDs")
        for song in songs:
            print(f"  {song.get('id')}: {song.get('status', 'unknown')}", flush=True)
        if not poll or all(s.get("status") in ("ready", "failed") for s in songs):
            return songs
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Polling timed out; resume with --status")
        await asyncio.sleep(min(25, remaining))


async def ace_download(session, songs, filepath, timeout):
    import requests
    downloaded = {}
    deadline = time.monotonic() + timeout
    with requests.Session() as client:
        for index, song in enumerate(songs, 1):
            if song.get("status") != "ready":
                continue
            while True:
                result = await call(session, "download_song", {"id": song["id"], "format": "mp3"})
                url = result.get("download_url") or result.get("url")
                if url:
                    target = ROOT / "downloads" / f"{Path(filepath).stem}-ace-clip{index}-{song['id'][:11]}.mp3"
                    download_file(client, url, target)
                    downloaded[song["id"]] = target
                    print(f"  Saved: {target}")
                    break
                if result.get("status") != "preparing":
                    raise RuntimeError(f"ACE Music did not provide an MP3 download: {result}")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Download preparation timed out; resume with --status")
                await asyncio.sleep(min(5, remaining))
    return downloaded


async def run_online(args):
    try:
        import httpx
        from mcp import ClientSession
        from mcp.client.auth import OAuthClientProvider
        from mcp.client.streamable_http import streamable_http_client
        from mcp.shared.auth import OAuthClientMetadata
    except ImportError as exc:
        raise RuntimeError("Install the MCP SDK: python -m pip install -r requirements.txt") from exc
    login = Login()
    metadata = OAuthClientMetadata(redirect_uris=[f"http://127.0.0.1:{CALLBACK_PORT}/callback"],
                                   client_name="suno-generate", token_endpoint_auth_method="none")
    auth = OAuthClientProvider(SERVERS[args.provider], metadata, OAuthStorage(args.provider),
                               login.redirect, login.callback, timeout=300)
    try:
        async with httpx.AsyncClient(auth=auth, follow_redirects=True, timeout=300) as client:
            async with streamable_http_client(SERVERS[args.provider], http_client=client) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    if args.list_tools:
                        result = await session.list_tools()
                        for tool in result.tools:
                            print(f"{tool.name}\n{json.dumps(tool.inputSchema, indent=2)}")
                        return
                    if args.provider == "suno":
                        if args.status:
                            ids = recorded_ids(args.song_file, "suno")
                            if not ids:
                                raise RuntimeError("No Suno clip links found in ## Generations")
                        else:
                            key = str(uuid.uuid4())
                            payload = suno_arguments(parse_song_md(args.song_file), args.model, key)
                            result = await submit_song(session, "suno", payload)
                            ids = result.get("clip_ids", [])
                            if not ids:
                                raise RuntimeError(f"Submission returned no clip IDs (idempotency key {key}); inspect your Suno library before retrying")
                            record_songs(args.song_file, [{"id": clip_id} for clip_id in ids], "suno")
                            print(f"Recorded clip IDs: {', '.join(ids)}")
                            if args.no_poll:
                                return
                        songs = await suno_status(session, ids, args.poll_timeout, not args.status)
                        downloaded = {} if args.no_download else await suno_download(session, songs, args.song_file)
                        add_song_links(args.song_file, songs, downloaded)
                        return
                    if args.status:
                        ids = recorded_ids(args.song_file, "ace")
                        if not ids:
                            raise RuntimeError("No ACE MCP song IDs found in ## Generations; REST task IDs and old Suno links cannot be queried through ACE MCP")
                    else:
                        payload = ace_arguments(parse_song_md(args.song_file), args.model)
                        result = await submit_song(session, "ace", payload)
                        songs = songs_from(result)
                        if not songs or not all(song.get("id") for song in songs):
                            raise RuntimeError("Submission returned no song IDs; inspect recent songs in ACE Music before retrying")
                        record_songs(args.song_file, songs)
                        ids = [song["id"] for song in songs]
                        print(f"Recorded song IDs: {', '.join(ids)}")
                        if args.no_poll:
                            return
                    songs = await ace_status(session, ids, args.poll_timeout, not args.status)
                    add_song_links(args.song_file, songs, {})
                    downloaded = {} if args.no_download else await ace_download(session, songs, args.song_file, args.poll_timeout)
                    if downloaded:
                        add_song_links(args.song_file, songs, downloaded)
    finally:
        await login.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("song_file", nargs="?", help="Song markdown file")
    parser.add_argument("--provider", choices=SERVERS, default="suno", help="MCP provider (default: suno)")
    parser.add_argument("--list-tools", action="store_true", help="List provider tools and input schemas")
    parser.add_argument("--dry-run", action="store_true", help="Show generation arguments without network access")
    parser.add_argument("--status", action="store_true", help="Check the newest recorded generation")
    parser.add_argument("--no-poll", action="store_true", help="Record IDs without waiting for completion")
    parser.add_argument("--no-download", action="store_true", help="Do not download completed MP3s")
    parser.add_argument("--poll-timeout", type=float, default=600, help="Polling timeout in seconds (default: 600)")
    parser.add_argument("--version", "--model", dest="model", help="Provider model label (default: account setting)")
    args = parser.parse_args()
    if args.poll_timeout <= 0:
        parser.error("--poll-timeout must be positive")
    if not args.list_tools and not args.song_file:
        parser.error("song_file is required unless using --list-tools")
    if args.dry_run:
        if args.list_tools or args.status:
            parser.error("--dry-run requires a song and cannot be combined with --list-tools or --status")
        song = parse_song_md(args.song_file)
        if args.provider == "ace":
            print(json.dumps({"tool": "create_song", "arguments": ace_arguments(song, args.model)}, indent=2, ensure_ascii=False))
        else:
            print(json.dumps({"tool": "audio-create", "arguments": suno_arguments(song, args.model, "<new idempotency key>")}, indent=2, ensure_ascii=False))
        return
    asyncio.run(run_online(args))


def error_messages(exc):
    children = getattr(exc, "exceptions", None)
    if children is None:
        yield str(exc) or type(exc).__name__
    else:
        for child in children:
            yield from error_messages(child)
    if exc.__cause__ is not None:
        yield from error_messages(exc.__cause__)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if not isinstance(exc, (OSError, ValueError, RuntimeError, TimeoutError)) and not hasattr(exc, "exceptions"):
            raise
        for message in dict.fromkeys(error_messages(exc)):
            print(f"Error: {message}", file=sys.stderr)
        sys.exit(1)
