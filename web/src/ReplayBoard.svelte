<script lang="ts">
  import CatalogImage from "./CatalogImage.svelte";
  import OperatorLabel from "./OperatorLabel.svelte";
  import type { Asset } from "./catalog-data";
  import { arrows, cells, directions, displayName, terrain } from "./replay-text";
  import { nextArrow, type Board, type Frame, type Inspection, type Layout, type Point, type ReplayEvent } from "./workbench-data";

  let { frame, board, layout, advice, portraits, operatorAsset, inspect, inspectionKey, clearInspection }: {
    frame: Frame; board?: Board; layout?: Layout; advice: ReplayEvent | null;
    portraits?: Record<string, Asset>; operatorAsset: (name: string) => Asset | undefined;
    inspect: (inspection: Inspection) => void; inspectionKey?: string; clearInspection: () => void;
  } = $props();
  let proposed = $state(false);
  let failed = $state(false);
  let canPreview = $derived(Boolean(advice?.cell && ["deploy", "swap", "turn"].includes(advice.action)));
  let showingPlan = $derived(canPreview && proposed);
  let units = $derived.by(() => {
    const current = board?.units ?? [];
    if (!showingPlan || !advice) return current;
    return current.map(unit => {
      if (unit.id === advice.unit) return { ...unit, cell: advice.cell, facing: advice.facing };
      if (unit.cell === advice.cell) return { ...unit, cell: null, facing: null };
      return unit;
    });
  });
  let bench = $derived(units.filter(unit => !unit.cell));
  let display = $derived.by(() => {
    if (layout?.display) return layout.display;
    const names = Object.keys(layout?.cells ?? {});
    return {
      columns: names.length, rows: 1,
      cells: Object.fromEntries(names.map((name, index) => [name, [index, 0] as Point])),
      path: [] as Point[]
    };
  });
  let positions = $derived(new Map(Object.entries(display.cells).map(([cell, point]) => [point.join(","), cell])));
  let route = $derived(new Map(display.path.map((point, index) => {
    const next = display.path[index + 1];
    return [point.join(","), index === 0 ? "入口" : next ? nextArrow(point, next) : "出口"];
  })));
</script>

{#if frame.capture}
  {@const capture = frame.capture}
  {@const [x, y, width, height] = capture.crop}
  {@const unit = board?.units[0]}
  {@const portrait = unit?.name ? portraits?.[unit.name] : undefined}
  {@const facing = unit?.facing ?? advice?.facing}
  {@const location = unit?.facing ? "落位已核对" : unit?.cell ? "朝向选择中" : unit ? "备战区第 8 位" : "购买前"}
  <section>
    <div class="section-head"><h3>模拟棋盘</h3><span class="sub">当前片段已核对 1 格</span></div>
    <div class="field phone-field">
      <div class="board" style:--columns={1}>
        <div class="tile placeable" class:selected={Boolean(advice?.cell)}>
          <small>左侧已校准地面格</small><strong>{unit?.cell ? unit.name : "空格"}</strong>
          {#if facing}<span class="arrow">{arrows[facing]} {directions[facing]}</span>{/if}
        </div>
      </div>
      <div class="board-note capture-caption">
        {#if portrait}<CatalogImage asset={portrait} />{/if}
        <span>{[unit?.name, location, frame.remaining_deployments == null ? null : `可部署 ${frame.remaining_deployments} 位`].filter(Boolean).join(" · ")}</span>
      </div>
    </div>
    <details class="photo-evidence">
      <summary>查看本帧实拍证据</summary>
      <div class="field">
        <span class="image-window capture" style:aspect-ratio={`${width} / ${height}`}>
          {#if failed}
            <span class="capture-missing">本地实拍截图缺失</span>
          {:else}
            <img src={capture.url} alt="个人极速模拟沙漠战场实拍" loading="lazy"
              style:width={`${100 * capture.size[0] / width}%`}
              style:left={`${-100 * x / width}%`} style:top={`${-100 * y / height}%`}
              onerror={() => failed = true} />
            {#if advice?.cell && capture.point}
              <span class="capture-marker" aria-hidden="true"
                style:left={`${100 * (capture.point[0] - x) / width}%`}
                style:top={`${100 * (capture.point[1] - y) / height}%`}></span>
            {/if}
          {/if}
        </span>
      </div>
    </details>
  </section>
{:else if board && layout}
  <section>
    <div class="section-head"><h3>棋盘与备战区</h3><span class="sub">逻辑格位示意</span></div>
    <div class="field">
      <div class="board-caption">
        <span class="sub">{showingPlan ? "建议站位预演 · 按当前建议摆放" : "当前棋盘 · 回放观测"}</span>
        {#if canPreview}
          <button id="board-view" type="button" class="basic" aria-pressed={showingPlan}
            onclick={() => { proposed = !proposed; clearInspection(); }}>{showingPlan ? "返回当前站位" : "预览建议站位"}</button>
        {/if}
      </div>
      <div class="board" style:--columns={display.columns}>
        {#each { length: display.rows * display.columns } as _, index}
          {@const point = [index % display.columns, Math.floor(index / display.columns)].join(",")}
          {@const cell = positions.get(point)}
          {@const lane = route.get(point)}
          {@const unit = cell ? units.find(item => item.cell === cell) : undefined}
          {@const highlight = Boolean(cell && cell === advice?.cell)}
          {@const facing = highlight ? advice?.facing : unit?.facing}
          {#if cell}
            {@const name = cells[cell] ?? cell}
            {@const operator = unit && displayName(unit)}
            <button type="button" class="tile placeable" class:lane={Boolean(lane)} class:selected={highlight}
              aria-expanded={inspectionKey === "cell-" + cell} aria-controls="inspect"
              onclick={event => inspect({ key: "cell-" + cell, trigger: event.currentTarget, title: name, operator,
                text: [terrain[layout.cells[cell].terrain], operator, unit?.facing && directions[unit.facing],
                  highlight && "当前推荐格位"].filter(Boolean).join(" · ") })}>
              <small>{name}</small>
              {#if operator}<OperatorLabel name={operator} asset={operatorAsset(operator)} className="tile-operator" />
              {:else}<strong>空格</strong>{/if}
              {#if facing}<span class="arrow">{arrows[facing]} {highlight ? "建议" : ""}{directions[facing]}</span>{/if}
            </button>
          {:else}
            <button type="button" class="tile" class:lane={Boolean(lane)} disabled aria-hidden="true">
              {#if lane}<small>{lane}</small>{/if}
            </button>
          {/if}
        {/each}
      </div>
      <div class="bench">
        <span class="bench-label">备战区 · 在场 {units.length - bench.length} / {layout.capacity}</span>
        {#each bench as unit (unit.id)}
          {@const name = displayName(unit)}
          <button type="button" class:is-candidate={advice?.unit === unit.id}
            aria-expanded={inspectionKey === "bench-" + unit.id} aria-controls="inspect"
            onclick={event => inspect({ key: "bench-" + unit.id, trigger: event.currentTarget, title: name, text: "备战区", operator: name })}>
            <OperatorLabel {name} asset={operatorAsset(name)} className="tile-operator" />
          </button>
        {:else}<span class="bench-label">空</span>{/each}
      </div>
    </div>
  </section>
{/if}
