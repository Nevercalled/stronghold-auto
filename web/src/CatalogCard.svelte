<script lang="ts">
  import CatalogImage from "./CatalogImage.svelte";
  import { excerpt, labels, summary, traits } from "./catalog-data";
  import type { Asset, Category, Entry } from "./catalog-data";

  let { category, name, entry, asset, view, form, current, open }: {
    category: Category;
    name: string;
    entry: Entry;
    asset?: Asset;
    view: string;
    form: number;
    current: boolean;
    open: () => void;
  } = $props();
</script>

<button type="button" class="basic catalog-card" aria-current={current ? "true" : undefined} onclick={open}>
  {#if asset}
    <CatalogImage {asset} />
  {:else}
    <span class="catalog-mark">{entry.tier ?? labels[category][0]}</span>
  {/if}
  <div class="catalog-text">
    <div class="card-title">
      <strong>{name}</strong>
      {#if entry.tier != null}<span class="card-tier">{entry.tier} 阶</span>{/if}
    </div>
    {#if view === "compact" || category !== "operators"}
      <small>{summary(category, entry)}</small>
    {:else}
      {@const firstTrait = traits(entry, form)[0]}
      {#if firstTrait?.traitType}<small class="trait-i">{firstTrait.traitType}</small>{/if}
      <div class="card-bonds">
        {#each entry.covenants ?? [] as covenant (covenant)}<span>{covenant}</span>{/each}
      </div>
    {/if}
    {#if view !== "compact"}
      <p class="trait-excerpt">{excerpt(category, entry, form) || "当前形态资料未收录"}</p>
    {/if}
  </div>
</button>
