import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';

export type Song = { slug: string; title: string; genre: string; bpm: string; mood: string };

function findSongDir(start = process.cwd()): string {
	for (let dir = start; ; dir = dirname(dir)) {
		const songs = join(dir, 'docs/songs');
		if (existsSync(songs)) return songs;
		if (dir === dirname(dir)) throw new Error(`No docs/songs directory found in ${start} or above`);
	}
}

export function parseSong(slug: string, markdown: string): Song {
	const field = (name: string) =>
		markdown
			.match(new RegExp(`^\\|\\s*\\*\\*${name}\\*\\*\\s*\\|([^|\\n]*)\\|`, 'm'))?.[1]
			.trim() || '—';
	return {
		slug,
		title: markdown.match(/^# (.+)$/m)?.[1].trim() || slug,
		genre: field('Genre'),
		bpm: field('BPM'),
		mood: field('Mood')
	};
}

export function loadSongs(dir = findSongDir()): Song[] {
	return readdirSync(dir)
		.filter((file) => file.endsWith('.md') && file !== 'index.md')
		.map((file) => parseSong(file.slice(0, -3), readFileSync(join(dir, file), 'utf8')))
		.sort((a, b) => a.title.localeCompare(b.title, 'en'));
}
