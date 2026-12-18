<script lang="ts">
  import CatalogImage from "./CatalogImage.svelte";
  import type { Asset } from "./catalog-data";

  let { name, asset, className }: { name: string; asset?: Asset; className: string } = $props();
</script>

<span class={className}>
  {#if asset}
    {#key asset.url}<CatalogImage {asset} imageClass="portrait" />{/key}
  {/if}
  <b>{name}</b>
</span>
