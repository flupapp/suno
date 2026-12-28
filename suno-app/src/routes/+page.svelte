<script lang="ts">
	import { asset } from '$app/paths';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import * as Card from '$lib/components/ui/card';

	let { data } = $props();

	const site = 'https://suno.flup.app';
	const repo = 'https://github.com/flupapp/suno';
	const title = 'flup·app songs';
	const description = 'Songs from the Suno workspace, with their genre, tempo and mood.';
</script>

<svelte:head>
	<title>{title}</title>
	<meta name="description" content={description} />
	<link rel="canonical" href="{site}/" />
	<meta property="og:type" content="website" />
	<meta property="og:url" content="{site}/" />
	<meta property="og:title" content={title} />
	<meta property="og:description" content={description} />
	<meta property="og:image" content="{site}/flup-song.og.png" />
	<meta name="twitter:card" content="summary_large_image" />
</svelte:head>

<div class="mx-auto flex max-w-6xl flex-col gap-8 px-4 py-8 sm:px-6">
	<header class="flex flex-col gap-4">
		<div class="flex flex-wrap items-center justify-between gap-4">
			<img src={asset('/flup-song.dark.svg')} alt="flup·app song" class="h-8 w-auto" />
			<Button href={repo} variant="outline">
				Repository
				<ExternalLink aria-hidden="true" data-icon="inline-end" />
			</Button>
		</div>
		<h1 class="text-2xl font-semibold tracking-tight">Songs</h1>
		<p class="text-muted-foreground">{description}</p>
	</header>

	<main>
		<ul class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
			{#each data.songs as song (song.slug)}
				<li>
					<a
						href="{repo}/blob/main/docs/songs/{song.slug}.md"
						class="group block h-full rounded-xl"
					>
						<Card.Root class="h-full transition-colors duration-150 ease-out group-hover:bg-muted">
							<Card.Header>
								<Card.Title class="group-hover:text-primary">
									<h2>{song.title}</h2>
								</Card.Title>
								<Card.Description>
									<span class="font-mono tabular-nums">{song.bpm}</span> BPM
								</Card.Description>
							</Card.Header>
							<Card.Content class="flex flex-col items-start gap-2">
								<Badge variant="secondary" class="h-auto max-w-full whitespace-normal">
									<span class="sr-only">Genre:</span>
									{song.genre}
								</Badge>
								<p class="text-muted-foreground"><span class="sr-only">Mood:</span> {song.mood}</p>
							</Card.Content>
						</Card.Root>
					</a>
				</li>
			{/each}
		</ul>
	</main>
</div>
