# AGENTS.md - Suno Music Creation

## Project Overview

This repository is a workspace for creating songs with Suno AI. Songs are stored as markdown files in `docs/songs/` using kebab-case filenames (e.g., `beyond-the-silence-of-the-stars.md`). These files serve double duty: they're the source of truth for song definitions and also the pages for the VitePress documentation site. Use the `suno-music-creator` skill for professional workflows.

## Song Markdown Format

Every song file must follow this structure:

```markdown
# Song Title

## Details

| Parameter | Value |
|-----------|-------|
| **Genre** | Genre name |
| **BPM** | Number |
| **Mood** | Comma-separated mood descriptors |
| **Theme** | Theme description |
| **Vocals** | Vocal type and style |
| **Duration** | Target duration |
| **Key features** | Distinctive production elements |

## Style Prompt

\```
Genre, BPM, mood, key instruments, vocal type, production style, negative prompts
\```

## Lyrics

\```
[Section tags with meta-tags]
Lyric lines (6-12 syllables per line)
\```

## Generation Tips

- Bullet points with practical Suno generation advice
```

## Style Prompt Formula

```
[Genre], [BPM] BPM, [Mood], [Key instruments], [Vocal type], [Production style], no [exclusions]
```

Rules:
- Keep prompts focused: 1-2 genres + 1 mood + key instruments
- Use era references ("80s synths", "90s boom bap") for flavor
- Use negative prompting to exclude unwanted elements: "no guitars", "no orchestral"
- Specify exact BPM for tempo-critical tracks
- Never name specific artists (copyright risk)

## Lyrics Meta-Tags

### Structure Tags

`[Intro]`, `[Verse 1]`, `[Pre-Chorus]`, `[Chorus]`, `[Post-Chorus]`, `[Bridge]`, `[Break]`, `[Hook]`, `[Interlude]`, `[Outro]`, `[End]`, `[Fade Out]`

### Instrumental Tags

`[Instrumental]`, `[Guitar Solo]`, `[Piano Solo]`, `[Synth Solo]`, `[Drum Break]`, `[Drop]`, `[Build]`

### Energy & Mood

```
[Energy: Low], [Energy: Medium], [Energy: Rising], [Energy: High], [Energy: Maximum]
[Mood: Dark], [Mood: Uplifting], [Mood: Melancholic], [Mood: Aggressive], [Mood: Triumphant]
```

### Vocal Controls

```
[Vocal Style: Whisper], [Vocal Style: Soft], [Vocal Style: Power], [Vocal Style: Raspy]
[Vocal Style: Falsetto], [Vocal Style: Belt], [Vocal Style: Spoken Word], [Vocal Style: Rap]
[Vocal Effect: Reverb], [Vocal Effect: Delay], [Vocal Effect: Auto-tune]
[Vocal Effect: Vocoder], [Vocal Effect: Distortion]
```

### Instrumentation

```
[Instrument: Piano], [Instrument: Acoustic Guitar], [Instrument: Synth Pads]
[Instrument: 808 Bass], [Instrument: Strings (Legato)], [Instrument: Brass]
[Instrumental, N bars]
```

### Timing

```
[Slow], [Fast], [Half-time], [Double-time], [Breakdown], [Buildup, 8 bars]
```

### Performance Indicators

| Format | Effect |
|--------|--------|
| `UPPERCASE TEXT` | Shouted/emphasized |
| `(text in parentheses)` | Backing vocals/harmonies |
| `~word~` | Elongated note |
| `word-` | Cut off abruptly |
| Repeated lines | Sung in loop |

## Lyrics Guidelines

- Keep lines to 6-12 syllables for best vocal alignment
- Lines over 12 syllables cause vocal alignment issues
- Front-load important meta-tags in the first lines of lyrics
- Don't stack too many consecutive tags (confuses AI)
- Match mood tags to lyrical content
- Repeat chorus structure identically for cohesion

## Generation Best Practices

- Generate 3-4 versions per track, pick the best output
- Use `Remaster (Subtle)` after selecting best version for polish
- Use `Extend` with callbacks ("continue with same vibe") if track is too short
- Use `Cover` to change style or voice on a selected generation
- Use `Replace Section` in Studio (Premier) to regenerate specific parts
- Specify exact BPM in style prompt for tempo-critical tracks
- Use negative prompting: "no guitars", "no orchestral", etc.
- Never chain too many Extends without callbacks (causes drift)

## Song Creation Checklist

- [ ] BPM matches target (plus/minus 5 BPM acceptable)
- [ ] Vocals clear and expressive
- [ ] No audio artifacts
- [ ] Structure complete (intro, verses, chorus, outro)
- [ ] Energy level appropriate for purpose
- [ ] Lyrics audible and correct
- [ ] Musical motifs consistent throughout

## File Conventions

- **Location**: `docs/songs/`
- **Filenames**: kebab-case, derived from song title (e.g., `dubi-dubi-doo.md`)
- **Format**: Markdown with VitePress frontmatter, Details table, Style Prompt code block, Lyrics code block, Generation Tips list
- **Downloads**: Track audio files go in `downloads/` and `docs/public/audio/` (for VitePress)

## Suno MCP Server (omp)

The `suno` MCP server (`.omp/mcp.json`) is Suno's official remote server: `https://api.suno.com/mcp` (HTTP, OAuth sign-in, no API key). Generated songs use the account's Suno credits and save to the Suno library. Docs: https://suno.com/mcp

- Sign in: run `/mcp reload`, then `/mcp test suno`, and complete the browser sign-in. Use `/mcp reauth suno` to re-authenticate.
- Tools are whatever the server advertises; check the tool list before calling them.
- Still do the Post-Generation VitePress/site steps below after any generation.

## Generating Songs with AceMusic (generate_ace.py)

Requires Python 3.10+, `requests`, optional `python-dotenv`, and `ACEMUSIC_API_KEY` in the environment or project `.env` (see `.env.example`). `ACE_API_KEY` is a compatibility fallback. ACE API credits are separate from website subscription credits.

```bash
# Always review the payload before spending credits
python generate_ace.py docs/songs/my-song.md --dry-run
python generate_ace.py docs/songs/my-song.md --count 2 --model acemusic1.0 --formats mp3,wav
python generate_ace.py docs/songs/my-song.md --no-poll
python generate_ace.py docs/songs/my-song.md --status
python generate_ace.py docs/songs/my-song.md --status --task-id t_TASK_ID
```

The script maps Style Prompt to caption, adding the BPM as a soft hint; existing `no ...` exclusions remain soft hints. Lyrics and section tags are sent unchanged. Options include `--duration` (30–360 seconds), `--instrumental`, `--no-download`, and `--poll-timeout`. Each version is a separate paid task; task IDs and local downloads are recorded in `## Generations`. Resume interrupted tasks with `--status`. If a submission response is lost, retry within 24 hours with `--idempotency-key` set to the printed key and the identical song and options; don't create a new key. Download promptly: result links expire after seven days.

After generation, follow the Post-Generation VitePress Integration steps below: copy MP3s into `docs/public/audio/`, add Listen tabs, and update the catalog and sidebar. AceMusic has no Suno link; use a plain note such as “Generated with AceMusic (model acemusic1.0)” in the Listen tab instead.

The optional [ACE Music MCP](https://acemusic.ai/mcp/) is separate from the preferred REST API and uses browser OAuth, not `ACEMUSIC_API_KEY`; `.omp/mcp.json` configures its documented endpoint. Reload MCP and sign in when prompted. Its website-plan credits are separate from API credits.

## Generating Songs with generate.py

`generate.py` reads song markdown and connects directly to the official Suno or AceMusic MCP server. Suno is the default; the separate `generate_ace.py` REST client remains the preferred AceMusic API route.

### Setup

Install Python 3.10+ and the pinned MCP SDK and HTTP dependency:

```bash
python -m pip install -r requirements.txt
```

The first online use opens a browser and prints an authorization URL. Complete sign-in within five minutes; the callback listens on `127.0.0.1:8765`. Client registration and OAuth tokens are stored separately from omp under `${XDG_CONFIG_HOME:-~/.config}/suno-generate/`, with private directory and file permissions. Subsequent requests use the SDK's token refresh. No Suno cookie, Clerk session, or `.env` is needed for `generate.py`; the separate AceMusic REST client still uses `ACEMUSIC_API_KEY` (or `ACE_API_KEY`).

### Commands

```bash
# Review the exact provider arguments without network or sign-in
python generate.py docs/songs/my-song.md --dry-run
python generate.py docs/songs/my-song.md --provider ace --dry-run

# Inspect the live tool names and input schemas
python generate.py --provider suno --list-tools
python generate.py --provider ace --list-tools

# Generate, poll, and download (each call spends provider credits)
python generate.py docs/songs/my-song.md
python generate.py docs/songs/my-song.md --provider ace --model acemusic-v1.1
python generate.py docs/songs/my-song.md --model v6.1

# Save IDs immediately and resume later, or omit downloads
python generate.py docs/songs/my-song.md --no-poll
python generate.py docs/songs/my-song.md --provider ace --status
python generate.py docs/songs/my-song.md --status --no-download
python generate.py docs/songs/my-song.md --poll-timeout 300
```

`--version` is an alias for `--model`; omit it to use the provider's default. The style and lyrics are passed through as written, including section tags. For Suno, extracted exclusions are also sent as negative styles when the account has advanced controls; otherwise they remain in the style only. IDs are recorded in `## Generations` before polling so `--status` can resume; old Suno song links also work. Polling defaults to 600 seconds. Completed MP3s go in `downloads/`, subject to provider download permissions. Suno downloads that require an additional credit are not automatically confirmed. If a submission response is lost, inspect the provider library before attempting another generation; don't blindly retry and spend credits again.

After generation, review the generation links and listen to the clips before following the site integration steps below.

### Post-Generation: VitePress Integration

After a successful generation, complete these steps to make the song playable on the site:

1. **Copy MP3s to public audio directory**:
   - Copy the downloaded file with its filename intact to `docs/public/audio/`; it contains the clip number and an ID prefix for traceability.
   - Suno: `cp downloads/my-song-clip1-a1b2c3d4.mp3 docs/public/audio/`
   - AceMusic MCP: `cp downloads/my-song-ace-clip1-so_12345678.mp3 docs/public/audio/`

2. **Add audio player section to the song markdown** (after the Details table, before Style Prompt):
   - Use `vitepress-plugin-tabs` (`:::tabs` / `== Tab Name` syntax) to organize versions
   - Each version gets its own tab: `== V1 — Genre Description`
   - When regenerating a song with a new style, add a new tab rather than overwriting the previous one
   - The first generation is always the first tab; subsequent regenerations are added as new tabs
   ```markdown
   <script setup>
   import { withBase } from 'vitepress'
   </script>

   ## Listen

   :::tabs
   == V1 — Genre Description

   ### Clip 1

   <audio controls preload="metadata" style="width: 100%; margin-bottom: 1rem;">
     <source :src="withBase('/audio/{downloaded-filename}.mp3')" type="audio/mpeg">
     Your browser does not support the audio element.
   </audio>

   [View on Suno](https://suno.com/song/{clip-id})
   :::
   ```
   Repeat the `### Clip N` block for each clip within a tab. Add new `== VN — Genre` tabs for regenerations.

3. **Add to song catalog index** (`docs/songs/index.md`):
   - Insert a row in the table in alphabetical order
   - Format: `| [Song Title](./song-slug) | Genre | BPM | Mood |`

4. **Add to sidebar** (`docs/.vitepress/config.mts`):
   - Insert entry in the `/songs/` sidebar items array in alphabetical order
   - Format: `{ text: "Song Title", link: "/songs/song-slug" }`

### Output Structure

After generation, the song file gets a `## Generations` section:

```markdown
## Generations

- **2026-02-14 15:31** (ace MCP):
  - Clip 1: `so_1234567890` | [Listen](https://acemusic.ai/song/example) | [my-song-ace-clip1-so_12345678.mp3](../../downloads/my-song-ace-clip1-so_12345678.mp3)

- **2026-02-14 15:30** (suno MCP):
  - [Clip 1](https://suno.com/song/a1b2c3d4-1111-2222-3333-444444444444) | [my-song-clip1-a1b2c3d4.mp3](../../downloads/my-song-clip1-a1b2c3d4.mp3)
```

Downloaded mp3s are saved to `downloads/` at the project root.
