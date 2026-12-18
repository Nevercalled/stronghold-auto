<script lang="ts">
  import { onMount, tick } from "svelte";
  import Catalog from "./Catalog.svelte";
  import MapView from "./MapView.svelte";
  import LiveView from "./LiveView.svelte";
  import MatchView from "./MatchView.svelte";
  import { labels } from "./replay-text";
  import type { OpenReference, WorkbenchData } from "./workbench-data";

  let { data }: { data: WorkbenchData } = $props();
  const navigation = [
    { key: "reference", hash: "#catalog", name: "图鉴", icon: "▤" },
    { key: "match", hash: "#match", name: "本局", icon: "◫" },
    { key: "maps", hash: "#maps", name: "地图", icon: "◇" },
    { key: "replays", hash: "#replays", name: "回放", icon: "◴" }
  ] as const;
  type Page = typeof navigation[number]["key"];
  let page = $state<Page>("reference");
  let selected = $state("match");
  let openSample = $state(false);
  let catalogView: ReturnType<typeof Catalog>;
  let matchView: ReturnType<typeof MatchView>;
  let currentPage = $derived(navigation.find(item => item.key === page) ?? navigation[0]);
  let replayList = $derived(Object.entries(labels).filter(([id]) => data.scenarios[id]));

  function showPage(next: Page, updateHistory = true) {
    page = next;
    const hash = navigation.find(item => item.key === next)?.hash;
    if (updateHistory && hash && location.hash !== hash) history.pushState(null, "", hash);
    window.scrollTo(0, 0);
  }

  async function selectReplay(id: string) {
    if (id === selected) return;
    matchView.savePosition();
    selected = id;
    await tick();
    if (selected === id) matchView.restorePosition();
  }

  async function showUrlPage() {
    if (data.scenarios.phone_board && location.hash === "#phone-board") {
      await selectReplay("phone_board");
      openSample = true;
      showPage("replays", false);
    } else if (location.hash.startsWith("#replay=")) {
      const id = location.hash.slice("#replay=".length);
      openSample = Boolean(data.scenarios[id]);
      if (openSample) await selectReplay(id);
      showPage("replays", false);
    } else {
      if (location.hash === "#replays") openSample = false;
      showPage(navigation.find(item => item.hash === location.hash)?.key ?? "reference", false);
    }
  }

  const openReference: OpenReference = (kind, name) => {
    showPage("reference");
    catalogView.open(kind, name);
  };

  onMount(() => {
    matchView.restorePosition();
    void showUrlPage();
  });
</script>

<svelte:head><title>卫戍协议 · {currentPage.name}</title></svelte:head>
<svelte:window onhashchange={showUrlPage} />
<main class="shell">
  <header>
    <div class="brand"><span class="brand-mark" aria-hidden="true"></span><h1>卫戍协议工作台</h1></div>
    <nav class="app-nav" aria-label="主导航">
      {#each navigation as item (item.key)}
        <button type="button" data-app-page={item.key} aria-current={page === item.key ? "page" : undefined}
          onclick={() => { if (item.key === "replays") openSample = false; showPage(item.key); }}><b aria-hidden="true">{item.icon}</b>{item.name}</button>
      {/each}
    </nav>
    <span class="mode" id="app-context">{page === "match" ? "辅助模式" : "规程序列 I"}</span>
  </header>
  <div id="app-match" hidden={page !== "match"}>
    <LiveView maps={data.maps} mapAssets={data.assets.maps} showReplays={() => { openSample = false; showPage("replays"); }} />
  </div>
  <section id="app-reference" class="archive" aria-labelledby="reference-title" hidden={page !== "reference"}>
    <Catalog bind:this={catalogView} catalog={data.catalog} assets={data.assets} portraits={data.scenarios.match.portraits} />
  </section>
  <section id="app-maps" class="archive map-dialog" aria-labelledby="map-title" hidden={page !== "maps"}>
    <MapView maps={data.maps} assets={data.assets.maps} />
  </section>
  <section id="app-replays" class="archive" aria-labelledby="library-title" hidden={page !== "replays"}>
    <div class="page-heading"><h2 id="library-title">回放</h2><p class="sub">选择一局或一个历史片段</p></div>
    <div id="library-list" class="library-list" hidden={openSample}>
      {#each replayList as [id, label] (id)}
        <button type="button" class="basic" aria-current={id === selected ? "true" : undefined}
          onclick={async () => { await selectReplay(id); openSample = true; history.pushState(null, "", "#replay=" + id); window.scrollTo(0, 0); }}>{label}</button>
      {/each}
    </div>
    <div hidden={!openSample}>
      <button type="button" class="basic" onclick={() => { openSample = false; showPage("replays"); }}>返回回放列表</button>
      <p class="sub">{data.scenarios[selected].source === "annotated" ? "手机实拍标注回放" : "合成样本回放"}</p>
      <MatchView bind:this={matchView} {data} {selected} {openReference} />
    </div>
  </section>
</main>
