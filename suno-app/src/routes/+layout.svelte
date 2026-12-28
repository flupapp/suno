<script lang="ts">
	import './layout.css';
	import { asset } from '$app/paths';

	let { children } = $props();
</script>

<svelte:head>
	<link rel="icon" type="image/svg+xml" href={asset('/flup-song.icon.svg')} />
	<link rel="icon" type="image/png" sizes="32x32" href={asset('/flup-song.icon-32.png')} />
	<link rel="apple-touch-icon" href={asset('/flup-song.icon-180.png')} />
</svelte:head>
{@render children()}
