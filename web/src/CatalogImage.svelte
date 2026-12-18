<script lang="ts">
  import type { Asset } from "./catalog-data";

  let { asset, label = "", eager = false, imageClass = "catalog-art" }: {
    asset: Asset; label?: string; eager?: boolean; imageClass?: string;
  } = $props();
  let failed = $state(false);
</script>

{#if failed}
  <span class="catalog-mark">{label ? "图片缺失" : "—"}</span>
{:else if asset.crop && asset.size}
  {@const [x, y, width, height] = asset.crop}
  <span class="image-window portrait" style:aspect-ratio={`${width} / ${height}`}>
    <img src={asset.url} alt={label}
      style:width={`${100 * asset.size[0] / width}%`}
      style:left={`${-100 * x / width}%`}
      style:top={`${-100 * y / height}%`}
      onerror={() => failed = true} />
  </span>
{:else}
  <img class={imageClass} src={asset.url} alt={label} loading={eager ? "eager" : "lazy"}
    decoding="async" onerror={() => failed = true} />
{/if}
