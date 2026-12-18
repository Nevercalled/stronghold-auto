<script lang="ts">
  import CatalogImage from "./CatalogImage.svelte";
  import { excerpt, summary, traits } from "./catalog-data";
  import type { Asset, Category, Entry } from "./catalog-data";

  let { category, name, entry, asset, openCovenant }: {
    category: Category;
    name: string;
    entry: Entry;
    asset?: Asset;
    openCovenant: (name: string) => void;
  } = $props();
</script>

<section class="reference-detail" id="reference-detail" aria-label="图鉴详情">
  <div class="detail-heading">
    {#if asset}<CatalogImage {asset} label={name} eager />{/if}
    <h3>{name}</h3>
  </div>
  {#if asset?.note}<p class="sub">{asset.note}</p>{/if}
  {#if category === "operators"}
    <p class="sub">第 {entry.tier} 阶</p>
    <div class="track">
      {#each entry.covenants ?? [] as covenant (covenant)}
        <button type="button" onclick={() => openCovenant(covenant)}>{covenant}</button>
      {/each}
    </div>
    <div class="ref-forms">
      {#each ["普通", "精锐"] as label, form (label)}
        <section>
          <h4>{label}</h4>
          {#each traits(entry, form) as trait}
            <p>{trait.traitDescription}</p>
          {:else}
            <p class="sub">资料未收录</p>
          {/each}
        </section>
      {/each}
    </div>
  {:else if category === "covenants"}
    <p class="sub">首次激活需 {entry.required} 人</p>
    {#each entry.effects ?? [] as effect}
      <p>{[effect.condition, effect.text].filter(Boolean).join(" · ")}</p>
    {/each}
  {:else if category === "equipment"}
    <p class="sub">{summary(category, entry)}</p>
    <div class="ref-forms">
      {#each ["基础", "进阶"] as label, form (label)}
        <section><h4>{label}</h4><p>{excerpt(category, entry, form) ?? "资料未收录"}</p></section>
      {/each}
    </div>
  {:else if category === "strategies"}
    {#if entry.initiator}<p class="sub">发起者 {entry.initiator}</p>{/if}
    {#if entry.description}<p>{entry.description}</p>{/if}
    {#if entry.unlockRequirement}<p>{entry.unlockRequirement}</p>{/if}
  {:else}
    {#if entry.enemyIndex}<p class="sub">{entry.enemyIndex}</p>{/if}
    {#if entry.description}<p>{entry.description}</p>{/if}
    {#each entry.abilityList ?? [] as ability}<p>{ability}</p>{/each}
  {/if}
</section>
