<script lang="ts">
  import { onMount } from "svelte";
  import MapView from "./MapView.svelte";
  import type { Asset } from "./catalog-data";
  import type { MapData } from "./workbench-data";
  import { arrows, cells, directions, pages } from "./replay-text";

  let { showReplays, maps, mapAssets }: {
    showReplays: () => void; maps: MapData[]; mapAssets?: Record<string, Asset>;
  } = $props();
  let view = $state("screen");
  let trackedName = $state("");
  type RecordFrame = {
    frame?: number;
    capture_ms?: number;
    advice?: {
      purchases?: { slot: number; name: string; cost: number }[];
      placement?: { action: "deploy" | "turn"; unit: string; cell: string; bench?: string;
        facing: keyof typeof directions; point: [number, number] };
    };
    total_ms?: number;
    page: string;
    purchase: { gold?: number | string; slots?: ({ name?: string; cost?: number } | string | null)[] };
  };
  let imported = $state<RecordFrame[]>([]);
  let importedIndex = $state(0);
  let live = $state<RecordFrame>();
  let status = $state("offline");
  let recording = $state("off");
  let record = $derived(live ?? (status === "offline" ? imported[importedIndex] : undefined));
  const phaseGuidance: Record<string, [string, string]> = {
    info: ["核对本局情报", "先看本局地图、禁用干员和核心盟约。"],
    squad: ["核对开局阵容", "先确认首轮阻挡位和输出位，再进入休整。"],
    preparation: ["休整中 · 展开商店核对卡位", "当前只识别到休整阶段。可在手机右下角展开商店，再核对卡名和价格。"],
    shop: ["检查商店与部署", "先核对要追踪的干员和标价，再用路线棋盘检查入口与防守点。"],
    ready: ["等待进入模拟", "画面已显示就绪，本阶段无需再点准备。"],
    battlefield: ["检查战场路线", "核对入口、场上阻挡和漏怪方向，再决定是否调整站位。"],
    battle: ["观察防线", "优先关注漏怪和阻挡位；休整后再调整部署。"],
    settlement: ["核对结算", "在游戏内确认团队胜负和本人盟约层数。"]
  };
  let candidates = $derived((record?.advice?.purchases ?? [])
    .filter(card => !trackedName.trim() || card.name === trackedName.trim())
    .sort((a, b) => a.cost - b.cost || a.slot - b.slot));
  let placement = $derived(record?.advice?.placement);
  let guidance = $derived(record ? phaseGuidance[record.page] : undefined);
  const statusLabels: Record<string, string> = {
    offline: "未连接实时采集", starting: "正在等待采集帧", waiting: "等待游戏进入前台",
    unavailable: "设备或识别暂不可用，正在重试", active: "实时采集中"
  };

  onMount(() => {
    if (location.protocol === "file:") return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const abort = new AbortController();
    async function poll() {
      try {
        const response = await fetch("/api/live", { cache: "no-store", signal: abort.signal });
        if (!response.ok) throw new Error("采集接口不可用");
        const snapshot = await response.json();
        if (stopped) return;
        status = snapshot.status;
        recording = snapshot.recording;
        live = status === "active" ? snapshot.record : undefined;
      } catch {
        if (stopped) return;
        status = "offline";
        recording = "off";
        live = undefined;
      }
      timer = setTimeout(poll, 500);
    }
    void poll();
    return () => { stopped = true; clearTimeout(timer); abort.abort(); };
  });
  let fileName = $state("");
  let error = $state("");

  async function importLog(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    input.value = "";
    try {
      const lines = (await file.text()).trim().split(/\r?\n/);
      const frames = lines.filter(line => line.trim()).map(line => JSON.parse(line));
      if (!frames.length || frames.some(frame =>
        typeof frame?.page !== "string" || typeof frame?.purchase?.page !== "string")) {
        throw new TypeError("invalid observation");
      }
      imported = frames;
      importedIndex = frames.length - 1;
      fileName = file.name;
      error = "";
    } catch {
      imported = [];
      importedIndex = 0;
      fileName = "";
      error = "无法读取识别记录，请选择采集工具生成的 observations.jsonl。";
    }
  }

  function observed(value: unknown) {
    return typeof value === "number" || (typeof value === "string" && /^\d+$/.test(value)) ? value : "未知";
  }
</script>

<section class="archive" aria-labelledby="live-title">
  <div class="page-heading"><h2 id="live-title">本局</h2><p class="sub">只读辅助</p></div>
  <div class="reference-detail">
    <h3 aria-live="polite">{statusLabels[status] ?? statusLabels.offline}</h3>
    {#if recording === "on"}<p class="sub">本场截图正在留档</p>
    {:else if recording === "error"}<p role="alert">留档写入失败，实时采集仍在运行。</p>{/if}
    {#if status === "offline"}
      <p>可以启动本地采集服务，或导入已有的手机识别记录。</p>
      <label>导入识别记录 <input type="file" accept=".jsonl" onchange={importLog} /></label>
      {#if error}<p role="alert">{error}</p>{/if}
    {/if}
    <button type="button" class="basic" onclick={showReplays}>查看回放</button>
  </div>
  <div class="live-layout">
      <section class="reference-detail live-board" aria-label="对局画面与路线">
        <div class="controls">
          <button class="basic" type="button" aria-pressed={view === "screen"} onclick={() => view = "screen"}>手机画面</button>
          <button class="basic" type="button" aria-pressed={view === "map"} onclick={() => view = "map"}>路线棋盘</button>
        </div>
        {#if view === "screen" && live}
          <div class="live-preview">
            <img class="live-screen" src={`/api/live/preview.png?frame=${live.frame}`} alt="手机游戏实时画面" />
            {#if placement}
              <span class="live-placement-marker" aria-hidden="true"
                style:left={`${100 * placement.point[0] / 2400}%`}
                style:top={`${100 * placement.point[1] / 1080}%`}>{arrows[placement.facing]}</span>
            {/if}
          </div>
        {:else if view === "screen"}
          <p class="sub">等待实时画面。可先打开路线棋盘查看参考地图。</p>
        {/if}
        <div class="map-dialog" hidden={view !== "map"}>
          <p class="sub">请按手机画面手动选地图。此处显示参考路线和格位。</p>
          <MapView {maps} assets={mapAssets} embedded />
        </div>
      </section>
      <section class="reference-detail">
        <h3>{record && !live ? "离线建议" : "当前提示"}</h3>
        <strong>{guidance?.[0] ?? "先对照手机画面"}</strong>
        <p>{guidance?.[1] ?? "当前帧尚未识别出阶段。可以查看实时画面，或手动切到路线棋盘核对地形。"}</p>
        <label>追踪干员 <input type="text" placeholder="输入游戏内干员名" bind:value={trackedName} /></label>
        {#if candidates.length}
          <h3>{trackedName.trim() ? "建议优先核对购买" : "当前可负担的卡"}</h3>
          <ul class="settle-list">
            {#each candidates as card (card.slot)}
              <li><span>第 {card.slot} 格 · {card.name}</span><b>{card.cost} 金币</b></li>
            {/each}
          </ul>
        {:else if record?.page === "shop"}
          <p class="sub">正在核对两帧的卡名、价格和余额，暂时没有符合条件的购买建议。</p>
        {/if}
        {#if placement}
          <h3>{placement.action === "deploy" ? "建议部署" : "建议朝向"}</h3>
          <p>{placement.unit} · {cells[placement.cell] ?? placement.cell} · {directions[placement.facing]}</p>
          {#if placement.bench}<p class="sub">从备战区第 {placement.bench} 位拖到画面标记处。</p>{/if}
        {:else}
          <p class="sub">只有在确认地图、干员和地块后才会显示部署与朝向。当前实机格位校准覆盖个人极速沙漠的左侧地面格。</p>
        {/if}
      </section>
  </div>
  {#if record}
    <div class="reference-detail">
      <h3>{live ? "手机画面识别" : "已导入的识别记录"}</h3>
      <p class="sub">{live ? `第 ${record.frame} 帧 · 截图 ${record.capture_ms} ms · 总计 ${record.total_ms} ms`
        : `${fileName} · 第 ${importedIndex + 1} / ${imported.length} 帧`}</p>
      {#if !live && imported.length > 1}
        <div class="controls">
          <button class="basic" type="button" disabled={importedIndex === 0} onclick={() => importedIndex -= 1}>上一帧</button>
          <button class="basic" type="button" disabled={importedIndex === imported.length - 1} onclick={() => importedIndex += 1}>下一帧</button>
        </div>
      {/if}
      <dl class="data-list">
        <div><dt>阶段</dt><dd>{pages[record.page] ?? (record.page === "unknown" ? "未知" : record.page)}</dd></div>
        <div><dt>金币</dt><dd>{observed(record.purchase.gold) === "未知" && ["battlefield", "battle"].includes(record.page)
          ? "未识别到金币" : observed(record.purchase.gold)}</dd></div>
      </dl>
      {#if Array.isArray(record.purchase.slots)}
        <h3>商店</h3>
        <dl class="data-list">
          {#each record.purchase.slots as card, index}
            <div><dt>第 {index + 1} 格</dt><dd>{card === "empty" ? "空" : typeof card === "object" && card?.name && card.name !== "unknown" ? card.name : "未知"}
              {#if typeof card === "object" && card && observed(card.cost) !== "未知"} · {observed(card.cost)} 金币{/if}</dd></div>
          {/each}
        </dl>
      {:else if record.page === "shop"}
        <p class="sub">当前画面的卡位和卡名尚未识别。</p>
      {/if}
    </div>
  {/if}
</section>
