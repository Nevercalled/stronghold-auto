<script lang="ts">
  import { Tabs, ToggleGroup } from "bits-ui";
  import { tick } from "svelte";
  import CatalogCard from "./CatalogCard.svelte";
  import CatalogDetail from "./CatalogDetail.svelte";
  import { excerpt, labels } from "./catalog-data";
  import type { Asset, Assets, Catalog, Category } from "./catalog-data";

  let { catalog, assets, portraits = {} }: {
    catalog: Catalog;
    assets: Assets;
    portraits?: Record<string, Asset>;
  } = $props();

  const categories = Object.keys(labels) as Category[];
  const groups = [["SEASON", "核心盟约"], ["REGULAR", "附加盟约"]] as const;
  const layouts = [["detail", "详览"], ["compact", "小卡"], ["list", "列表"]] as const;
  const sorter = new Intl.Collator("zh-CN");
  const viewport = window.matchMedia("(max-width: 1024px)");

  let category: Category = $state("operators");
  let name = $state<string>();
  let detail = $state(false);
  let query = $state("");
  let tier = $state("");
  let sort = $state("low");
  let view = $state("detail");
  let form = $state("0");
  let bondMode = $state("all");
  let bonds = $state<string[]>([]);
  let narrow = $state(viewport.matches);
  let filtersOpen = $state(false);
  let position = 0;
  let backButton = $state<HTMLButtonElement>();
  let filtersButton = $state<HTMLButtonElement>();
  let cards = $state<HTMLDivElement>();

  const showsForms = $derived(category === "operators" || category === "equipment");
  const matchesCovenants = $derived(category === "operators");
  const allEntries = $derived(Object.entries(catalog[category]));
  const tiers = $derived([...new Set(allEntries.map(([, entry]) => entry.tier))]
    .filter((value): value is number => typeof value === "number").sort((a, b) => a - b));
  const covenantGroups = $derived(groups.map(([kind, label]) => ({
    label,
    names: Object.entries(catalog.covenants).filter(([, entry]) => entry.kind === kind).map(([key]) => key)
  })));
  const counts = $derived.by(() => {
    const results = new Map<string, number>();
    for (const entry of Object.values(catalog.operators)) {
      for (const covenant of entry.covenants ?? []) results.set(covenant, (results.get(covenant) ?? 0) + 1);
    }
    return results;
  });
  const entries = $derived.by(() => {
    const term = query.trim().toLowerCase();
    return allEntries.filter(([key, entry]) => {
      const covenants = entry.covenants ?? [];
      const matchesBonds = !matchesCovenants || !bonds.length ||
        (bondMode === "all" ? bonds.every(bond => covenants.includes(bond)) : bonds.some(bond => covenants.includes(bond)));
      return matchesBonds && (!tier || String(entry.tier) === tier) &&
        [key, ...covenants, entry.initiator, entry.enemyIndex, excerpt(category, entry, 0), excerpt(category, entry, 1)]
          .some(value => value?.toLowerCase().includes(term));
    }).sort(([key, entry], [otherKey, other]) => {
      const difference = (entry.tier ?? 0) - (other.tier ?? 0);
      return (sort === "name" ? 0 : sort === "low" ? difference : -difference) || sorter.compare(key, otherKey);
    });
  });
  const current = $derived(name ? catalog[category][name] : undefined);

  $effect(() => {
    const onResize = (event: MediaQueryListEvent) => { narrow = event.matches; };
    viewport.addEventListener("change", onResize);
    return () => viewport.removeEventListener("change", onResize);
  });

  function selectCategory(value: string) {
    if (!Object.hasOwn(labels, value) || value === category) return;
    category = value as Category;
    name = undefined;
    detail = false;
    query = "";
    tier = "";
    position = 0;
  }

  function assetFor(key: string) {
    return assets[category]?.[key] ?? (category === "operators" ? portraits[key] : undefined);
  }

  async function openEntry(key: string) {
    position = window.scrollY;
    name = key;
    detail = true;
    await tick();
    window.scrollTo(0, 0);
    backButton?.focus();
  }

  export function open(kind: Category, key?: string) {
    selectCategory(kind);
    if (key && catalog[kind][key]) {
      bonds = [];
      query = key;
      tier = "";
      void openEntry(key);
    }
  }

  async function returnToList() {
    detail = false;
    await tick();
    cards?.querySelector<HTMLButtonElement>('[aria-current="true"]')?.focus({preventScroll: true});
    window.scrollTo(0, position);
  }

  async function closeFilters() {
    filtersOpen = false;
    await tick();
    filtersButton?.focus();
  }
</script>

<div class="page-heading"><h2 id="reference-title">规程图鉴</h2><p class="sub">规程序列 I</p></div>
{#if detail && name && current}
  <button type="button" class="basic" id="back-list" bind:this={backButton} onclick={returnToList}>‹ 返回列表</button>
  {#key `${category}/${name}`}
    <CatalogDetail {category} {name} entry={current} asset={assetFor(name)} openCovenant={(key) => open("covenants", key)} />
  {/key}
{:else}
  <Tabs.Root value={category} onValueChange={selectCategory}>
    <Tabs.List class="archive-categories" aria-label="图鉴分类">
      {#each categories as kind (kind)}
        <Tabs.Trigger value={kind} class="basic" data-reference={kind}>{labels[kind]} {Object.keys(catalog[kind]).length}</Tabs.Trigger>
      {/each}
    </Tabs.List>
    <Tabs.Content value={category}>
      <div class="catalog-workspace" class:no-filters={!matchesCovenants} id="catalog-workspace">
        {#if matchesCovenants}
          <aside class="catalog-filters" id="catalog-filters" aria-label="盟约筛选" hidden={narrow && !filtersOpen}>
            <div class="filter-head">
              <h3>盟约筛选</h3>
              <button type="button" class="basic" id="clear-covenants" disabled={!bonds.length} onclick={() => bonds = []}>清空</button>
              <button type="button" class="basic" id="close-catalog-filters" onclick={closeFilters}>完成</button>
            </div>
            <div class="catalog-tools">
              <ToggleGroup.Root type="single" value={bondMode} onValueChange={(value) => { if (value) bondMode = value; }} aria-label="盟约匹配">
                <ToggleGroup.Item value="all" class="basic" data-bond-mode="all">同时具备</ToggleGroup.Item>
                <ToggleGroup.Item value="any" class="basic" data-bond-mode="any">任一匹配</ToggleGroup.Item>
              </ToggleGroup.Root>
            </div>
            <ToggleGroup.Root type="multiple" bind:value={bonds} class="filter-groups" aria-label="选择盟约">
              {#each covenantGroups as group (group.label)}
                <section>
                  <h4 class="filter-group-title">{group.label}</h4>
                  <div class="bond-options">
                    {#each group.names as covenant (covenant)}
                      <ToggleGroup.Item value={covenant} class="basic" data-filter-bond={covenant}>
                        <span>{covenant}</span><small>{counts.get(covenant) ?? 0}</small>
                      </ToggleGroup.Item>
                    {/each}
                  </div>
                </section>
              {/each}
            </ToggleGroup.Root>
          </aside>
        {/if}
        <div class="reference-content">
          <div class="reference-toolbar">
            <input type="search" id="reference-search" aria-label="搜索资料" placeholder="搜索干员、盟约或特质" bind:value={query} />
            {#if tiers.length}
              <select id="reference-tier" aria-label="等阶" bind:value={tier}>
                <option value="">全部等阶</option>
                {#each tiers as value (value)}<option value={String(value)}>第 {value} 阶</option>{/each}
              </select>
            {/if}
            <select id="reference-sort" aria-label="排序" bind:value={sort}>
              <option value="low">低阶优先</option><option value="high">高阶优先</option><option value="name">按名称</option>
            </select>
          </div>
          <div class="catalog-tools">
            <strong id="reference-count">{entries.length} 项</strong>
            {#if matchesCovenants}
              <button type="button" class="basic" id="catalog-filter-toggle" bind:this={filtersButton}
                aria-controls="catalog-filters" aria-expanded={filtersOpen} onclick={() => filtersOpen = !filtersOpen}>
                盟约筛选{bonds.length ? ` ${bonds.length}` : ""}
              </button>
            {/if}
            <ToggleGroup.Root type="single" value={view} onValueChange={(value) => { if (value) view = value; }} aria-label="显示方式">
              {#each layouts as [value, label] (value)}
                <ToggleGroup.Item {value} class="basic" data-card-view={value}>{label}</ToggleGroup.Item>
              {/each}
            </ToggleGroup.Root>
            {#if showsForms}
              <ToggleGroup.Root type="single" value={form} onValueChange={(value) => { if (value) form = value; }}
                id="form-selector" aria-label="展示形态">
                <ToggleGroup.Item value="0" class="basic" data-form="0">{category === "equipment" ? "基础" : "普通"}</ToggleGroup.Item>
                <ToggleGroup.Item value="1" class="basic" data-form="1">{category === "equipment" ? "进阶" : "精锐"}</ToggleGroup.Item>
              </ToggleGroup.Root>
            {/if}
          </div>
          <div class="reference-items" class:has-art={Object.keys(assets[category] ?? {}).length > 0}
            id="reference-items" data-view={view} bind:this={cards}>
            {#each entries as [key, entry] (`${category}/${key}`)}
              <CatalogCard {category} name={key} {entry} asset={assetFor(key)}
                {view} form={Number(form)} current={key === name} open={() => openEntry(key)} />
            {:else}
              <p class="sub">没有匹配的资料。</p>
            {/each}
          </div>
        </div>
      </div>
    </Tabs.Content>
  </Tabs.Root>
{/if}
