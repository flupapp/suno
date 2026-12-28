import { loadSongs } from '$lib/songs';

export const prerender = true;

export const load = () => ({ songs: loadSongs() });
