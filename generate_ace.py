#!/usr/bin/env python3
"""Generate and recover ACE Music tasks from the repository's song markdown."""

import argparse
import json
import math
import os
import re
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import requests

from generate import download_file, load_env, parse_song_md, store_generation

ROOT = Path(__file__).resolve().parent
MODELS = ("acemusic1.0", "acemusic1.1-preview")
FORMATS = ("mp3", "wav", "flac")
ENTRY_RE = re.compile(
    r"^- \*\*(?P<date>[^\n]+?)\*\* \(AceMusic, model `(?P<model>[^`]+)`, "
    r"batch `(?P<batch>[^`]+)`, clip (?P<clip>\d+), task `(?P<task>[^`]+)`, "
    r"formats `(?P<formats>[^`]+)`\):(?:\n  - [^\n]*)*", re.MULTILINE
)


def make_payload(song, model, duration, formats, instrumental):
    caption = song["tags"].strip()
    if not caption:
        raise ValueError("Style Prompt must not be empty")
    if song["bpm"] and not re.search(rf"\b{song['bpm']}\s*bpm\b", caption, re.I):
        caption += f", {song['bpm']} BPM"
    # The parser extracts exclusions from the style itself; keep them there unchanged.
    lyrics = song["prompt"].strip()
    if len(caption) > 2000:
        raise ValueError(f"ACE caption is {len(caption)} characters; maximum is 2000")
    if len(lyrics) > 5000:
        raise ValueError(f"ACE lyrics are {len(lyrics)} characters; maximum is 5000")
    params = {"model": model, "caption": caption, "lyrics": lyrics,
              "instrumental": instrumental, "formats": formats}
    if duration is not None:
        params["duration_sec"] = duration
    return {"capability": "song_generate", "params": params}


def error_info(response):
    try:
        body = response.json()
        error = body.get("error", {}) if isinstance(body, dict) else {}
        return error if isinstance(error, dict) else {}
    except ValueError:
        return {}


def retry_delay(error, default):
    after = error.get("retry_after_sec")
    if isinstance(after, (int, float)) and not isinstance(after, bool) and math.isfinite(after) and after >= 0:
        return after
    return default


def submit_task(session, base, headers, payload, key):
    """Retry only the same submission with its original idempotency key."""
    print(f"Idempotency-Key: {key}", flush=True)
    for attempt in range(5):
        delay = min(5 * 2 ** attempt, 60)
        try:
            response = session.post(f"{base}/v1/tasks", headers={**headers, "Idempotency-Key": key},
                                    json=payload, timeout=120)
        except requests.RequestException:
            pass  # The outcome is unknown: only the same key and body are safe.
        else:
            if response.status_code == 202:
                return response.json()
            error = error_info(response)
            if error.get("retryable") is not True and not (not error and response.status_code >= 500):
                raise RuntimeError(f"Submission HTTP {response.status_code}: {error.get('message', 'request rejected')}")
            delay = retry_delay(error, delay)
        if attempt < 4 and delay <= 300:
            time.sleep(delay)
        else:
            break
    raise RuntimeError(f"Submission outcome unresolved. Preserve key {key} and identical payload; "
                       "retry within 24 hours or inspect recent tasks. Do not use a new key.")


def poll_task(session, base, headers, task_id, timeout):
    deadline = time.monotonic() + timeout
    delay = 0
    backoff = 5
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= delay:
            raise TimeoutError(f"Polling timed out for {task_id}; resume with --status --task-id {task_id}")
        if delay:
            time.sleep(delay)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"Polling timed out for {task_id}; resume with --status --task-id {task_id}")
        try:
            response = session.get(f"{base}/v1/tasks/{quote(task_id, safe='')}", headers=headers,
                                   timeout=min(30, remaining))
        except requests.RequestException:
            delay, backoff = backoff, min(backoff * 2, 60)
            continue
        if response.status_code == 429 or response.status_code >= 500:
            error = error_info(response)
            if error.get("retryable") is False:
                raise RuntimeError(f"Status HTTP {response.status_code}: {error.get('message', 'not retryable')}")
            delay, backoff = retry_delay(error, backoff), min(backoff * 2, 60)
            continue
        if not response.ok:
            error = error_info(response)
            raise RuntimeError(f"Status HTTP {response.status_code}: {error.get('message', 'request rejected')}")
        task = response.json()
        status = task["status"]
        print(f"  {task_id}: {status}", flush=True)
        if status in ("succeeded", "failed"):
            return task
        if status not in ("queued", "running", "streaming"):
            raise RuntimeError(f"Unexpected task status: {status}")
        delay, backoff = 5, 5


def download_song(session, task, slug, clip, formats):
    songs = task.get("result", {}).get("songs", [])
    if not songs:
        raise RuntimeError("Succeeded task returned no songs")
    song = songs[0]
    files = []
    for fmt in formats:
        url = song.get("audio_url" if fmt == "mp3" else f"{fmt}_url")
        if not url:
            raise RuntimeError(f"Succeeded task has no {fmt} download URL")
        target = ROOT / "downloads" / f"{slug}-ace-clip{clip}-{task['task_id'][:8]}.{fmt}"
        # Do not send API credentials to signed download URLs or their redirects.
        download_file(session, url, target)
        files.append(target)
        print(f"  Saved: {target}")
    return files


def generations(filepath):
    content = Path(filepath).read_text(encoding="utf-8")
    section = re.search(r"^## Generations\s*$([\s\S]*?)(?=^## |\Z)", content, re.M)
    return [match.groupdict() for match in ENTRY_RE.finditer(section.group(1))] if section else []


def record_task(filepath, record, files=()):
    path = Path(filepath)
    entry = (f"- **{record['date']}** (AceMusic, model `{record['model']}`, "
             f"batch `{record['batch']}`, clip {record['clip']}, task `{record['task']}`, "
             f"formats `{record['formats']}`):")
    for file in files:
        relative = os.path.relpath(file, path.parent)
        entry += f"\n  - [{file.name}]({relative})"
    def find_existing(content, start, end):
        return next((m for m in ENTRY_RE.finditer(content, start, end)
                     if m.group('task') == record['task']), None)
    store_generation(filepath, entry, find_existing)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("song_file")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-poll", action="store_true")
    parser.add_argument("--no-download", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--task-id", help="Resume a particular task (with --status)")
    parser.add_argument("--idempotency-key", help="Recover one interrupted submission with its original key and payload")
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--duration", type=float)
    parser.add_argument("--formats", default=None, help="Comma-separated mp3,wav,flac")
    parser.add_argument("--instrumental", action="store_true")
    parser.add_argument("--poll-timeout", type=float, default=600)
    args = parser.parse_args()
    if args.count < 1 or args.poll_timeout <= 0 or not math.isfinite(args.poll_timeout):
        parser.error("--count and --poll-timeout must be positive")
    if args.duration is not None and not 30 <= args.duration <= 360:
        parser.error("--duration must be between 30 and 360 seconds")
    if args.idempotency_key and (args.status or args.count != 1):
        parser.error("--idempotency-key requires a single new submission")
    if args.idempotency_key and (len(args.idempotency_key) > 255 or
                                 any(not 33 <= ord(c) <= 126 for c in args.idempotency_key)):
        parser.error("--idempotency-key must be 1–255 printable ASCII characters without spaces")
    if args.task_id and not args.status:
        parser.error("--task-id requires --status")
    if args.task_id and not re.fullmatch(r"t_[0-9a-f]{32}", args.task_id):
        parser.error("--task-id must be t_ followed by 32 lowercase hexadecimal characters")
    formats = list(dict.fromkeys(part.strip().lower() for part in (args.formats or "mp3").split(",")))
    if any(fmt not in FORMATS for fmt in formats):
        parser.error("--formats must contain only mp3,wav,flac")
    if "mp3" not in formats:
        formats.insert(0, "mp3")  # The API always produces MP3.

    if not args.dry_run:
        load_env()
    model = args.model or os.environ.get("ACE_MODEL") or MODELS[0]
    if model not in MODELS:
        parser.error("ACE_MODEL must be acemusic1.0 or acemusic1.1-preview")
    payload = None
    if not args.status or args.dry_run:
        payload = make_payload(parse_song_md(args.song_file), model, args.duration, formats, args.instrumental)
    if args.dry_run:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        print(f"Tasks: {args.count}")
        return
    key = os.environ.get("ACEMUSIC_API_KEY") or os.environ.get("ACE_API_KEY")
    if not key:
        raise ValueError("Set ACEMUSIC_API_KEY in the environment or .env")
    headers = {"Authorization": f"Bearer {key}"}
    base = (os.environ.get("ACE_API_BASE_URL") or "https://api.acemusic.ai").rstrip("/")
    session = requests.Session()
    slug = Path(args.song_file).stem
    records = generations(args.song_file)
    if args.status:
        if args.task_id:
            records = [r for r in records if r['task'] == args.task_id] or [{
                "task": args.task_id, "model": "unknown", "batch": str(uuid.uuid4()),
                "clip": "1", "formats": ",".join(formats),
                "date": datetime.now().strftime("%Y-%m-%d %H:%M")}]
        elif records:
            batch = records[0]["batch"]
            records = [r for r in records if r["batch"] == batch]
            records.sort(key=lambda r: int(r["clip"]))
        else:
            raise ValueError("No AceMusic task IDs in Generations; use --status --task-id ID")
    else:
        records = []
        batch = str(uuid.uuid4())
        for clip in range(1, args.count + 1):
            task = submit_task(session, base, headers, payload, args.idempotency_key or str(uuid.uuid4()))
            task_id = task["task_id"]
            print(f"Task {clip}: {task_id}", flush=True)
            record = {"date": datetime.now().strftime("%Y-%m-%d %H:%M"), "model": model,
                      "batch": batch, "clip": str(clip), "task": task_id,
                      "formats": ",".join(formats)}
            record_task(args.song_file, record)
            records.append(record)
            # Respect even a one-task concurrency cap while polling multiple versions.
            if not args.no_poll:
                process_task(session, base, headers, args, slug, record)
        return
    for record in records:
        process_task(session, base, headers, args, slug, record)


def process_task(session, base, headers, args, slug, record):
    task = poll_task(session, base, headers, record["task"], args.poll_timeout)
    if task["status"] == "failed":
        raise RuntimeError(f"Task {record['task']} failed: {json.dumps(task.get('error'), ensure_ascii=False)}; not resubmitted")
    if args.no_download:
        return
    formats = record["formats"].split(",") if args.formats is None else list(dict.fromkeys(["mp3"] + args.formats.lower().replace(" ", "").split(",")))
    files = download_song(session, task, slug, int(record["clip"]), formats)
    record_task(args.song_file, record, files)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, TimeoutError, OSError, requests.RequestException) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
