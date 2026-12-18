<script lang="ts">
  import { ToggleGroup } from "bits-ui";
  import { untrack } from "svelte";
  import OperatorLabel from "./OperatorLabel.svelte";
  import ReplayBoard from "./ReplayBoard.svelte";
  import { adviceTitle, cardFor, cells, directions, displayName, known, matchProgress, pages, reasons } from "./replay-text";
  import type { Frame, Inspection, OpenReference, WorkbenchData } from "./workbench-data";

  let { data, selected, openReference }: { data: WorkbenchData; selected: string; openReference: OpenReference } = $props();
  const positions = new Map<string, number>();
  let targets = $state(untrack(() => [...(data.scenarios.shop.config.targets ?? [])]));
  let paused = $state(false);
  let inspection = $state<Inspection>();
  let scenario = $derived(data.scenarios[selected]);
  let events = $derived(selected === "shop"
    ? scenario.variants?.find(item => item.targets.length === targets.length && item.targets.every(name => targets.includes(name)))?.events ?? []
    : scenario.events ?? []);
  let index = $state(0);
  let event = $derived(events[index]);
  let observation = $derived(event?.observation);
  let frame: Frame | undefined = $derived(observation?.own === true ? observation : observation && {
    id: observation.id, own: false, page: observation.page, round: observation.round
  });
  let ownFrame = $derived(frame?.own ? frame : undefined);
  let advice = $derived(ownFrame && !paused ? event : null);
  let stage = $derived(scenario.brief?.stages.filter(item => item.round <= (frame?.round || 1)).at(-1));
  let phase = $derived(pages[frame?.page ?? ""] ?? "对局");
  let source = $derived(scenario.source === "annotated" ? "手机画面标注" : "合成回放");
  let editable = $derived(selected === "shop");
  let tracking = $derived(editable ? targets : stage?.targets ?? scenario.config.targets ?? []);
  let cost = $derived(advice ? advice.cost ?? cardFor(advice)?.cost : undefined);
  let balance = $derived(advice?.remaining ?? (cost != null && ownFrame?.gold != null ? ownFrame.gold - cost : null));
  let reason = $derived.by(() => {
    if (paused) return "恢复后显示当前帧的建议。";
    let value = reasons[event?.reason ?? ""] ?? (frame?.page === "squad"
      ? "可查看本局目标、禁用记录和阶段追踪。" : "等待可核对的局面变化。");
    if (advice?.slot != null) value = `第 ${advice.slot} 格。 ${value}`;
    if (advice?.cell) value += ` 目标 ${cells[advice.cell] ?? advice.cell}，${advice.facing ? directions[advice.facing] : "朝向待确认"}。`;
    if (advice?.action === "ready" && ownFrame?.gold && ownFrame.gold > 0) value += ` 当前还有 ${ownFrame.gold} 金币。`;
    if (balance != null) value += ` 预计剩余 ${balance} 金币。`;
    return value;
  });
  let destination = $derived(advice?.cell ? ownFrame?.board?.units.find(unit => unit.cell === advice.cell) : undefined);
  let proposed = $derived(advice?.cell && ["swap", "deploy"].includes(advice.action)
    ? ownFrame?.board?.units.find(unit => unit.id === advice.unit) : undefined);
  let observations = $derived(ownFrame?.covenants ?? Object.fromEntries(
    Object.entries(ownFrame?.current_layers ?? {}).map(([name, layers]) => [name, { layers, active: undefined }])));
  let core = $derived(ownFrame ? scenario.brief?.core ?? event.core ?? Object.keys(observations) : []);
  let common = $derived(core.length && core.every(name => observations[name]?.active != null && Number.isInteger(observations[name].layers))
    ? `共同 ${Math.min(...core.map(name => observations[name].active ? observations[name].layers ?? 0 : 0))} 层`
    : advice?.projection ? `预计共同 ${advice.projection.common} 层` : "");
  let summary = $derived(ownFrame?.page === "settlement"
    ? events.slice(0, index + 1).reverse().find(item => item.settlement)?.settlement : undefined);
  let slots = $derived(ownFrame?.page === "detail"
    ? Array.from({ length: ownFrame.slot_count ?? 0 }, (_, i) => i === ownFrame.detail?.slot ? ownFrame.detail : undefined)
    : ownFrame?.page === "shop" ? ownFrame.slots : undefined);
  let layout = $derived(scenario.config.layouts?.[ownFrame?.board?.layout ?? ""]);
  let jumps: [string, number][] = $derived(selected === "match"
    ? matchProgress.map(([name, test]): [string, number] => [name, events.findIndex(test)]).filter(([, pos]) => pos >= 0)
    : events.map((row, pos) => [`${pos + 1} ${adviceTitle(row)}`, pos]));
  let checkpoint = $derived(jumps.filter(([, pos]) => pos <= index).at(-1)?.[1]);
  const results: Record<string, string> = { win: "团队通关", loss: "团队未通关", unknown: "胜负未记录" };

  function operatorAsset(name: string) {
    return data.assets.operators?.[name] ?? scenario.portraits?.[name];
  }

  function go(position: number) {
    index = Math.min(Math.max(position, 0), Math.max(events.length - 1, 0));
    clearInspection();
  }

  function clearInspection(restoreFocus = false) {
    const trigger = inspection?.trigger;
    inspection = undefined;
    if (restoreFocus) trigger?.focus();
  }

  export function savePosition() {
    positions.set(selected, index);
  }

  export function restorePosition() {
    const action = selected === "match" ? "swap" : undefined;
    go(positions.get(selected) ?? events.findIndex(row => action ? row.action === action : row.action !== "wait"));
  }
</script>

{#snippet facts(rows: [string, string | number][])}
  {#each rows as [label, value]}<div><dt>{label}</dt><dd>{value}</dd></div>{/each}
{/snippet}

{#snippet heading(title: string, note?: string)}
  <div class="section-head"><h3>{title}</h3>{#if note}<span class="sub">{note}</span>{/if}</div>
{/snippet}

{#if frame && observation}
  <section class="overview" aria-labelledby="page-title">
    <div class="context">
      <h2 id="page-title">{frame.own ? phase : "队友视角"}</h2>
      <p id="context">{[scenario.title ?? (scenario.config.mode === "joint" ? "多人" : "个人"), scenario.difficulty,
        scenario.brief?.map, frame.round ? `第 ${frame.round} 回合` : null, source].filter(Boolean).join(" · ")}</p>
    </div>
    <dl class="stats" id="stats">
      {@render facts([["准备剩余", frame.remaining_ms == null ? "—" : `${frame.remaining_ms / 1000} 秒`],
        ["金币", known(frame.gold)], ["生命", known(frame.health)]])}
    </dl>
  </section>
  <div class="workspace">
    <div class="main-pane" id="main-pane">
      {#if summary}
        <section>
          {@render heading("结算记录", "本人有效层数")}
          <h3>{results[summary.outcome] ?? results.unknown}</h3>
          <ul class="settle-list">
            {#each Object.entries(summary.effective_layers) as [name, count]}
              <li><span>{name}</span><b>{count == null ? "未知" : `${count} 层`}</b></li>
            {/each}
            {#if summary.common_layers != null}<li><span>共同层数</span><b>{summary.common_layers} 层</b></li>{/if}
          </ul>
        </section>
      {:else if !ownFrame}
        <section>
          {@render heading("观战")}
          <div class="notice"><h3>当前为队友视角</h3><p class="sub">回到本人视角后恢复商店、棋盘和盟约。</p></div>
        </section>
      {:else if frame.page === "squad"}
        <section>
          {@render heading("本局情报")}
          <dl class="data-list">{@render facts([["地图", known(scenario.brief?.map)], ["策略", known(scenario.brief?.strategy)],
            ["已记录的禁用", scenario.brief?.banned.join("、") || "无"], ["核心盟约", scenario.brief?.core.join("、") || "未知"]])}</dl>
        </section>
        {#if scenario.brief}
          <section>
            {@render heading("阵容阶段")}
            <dl class="data-list">{@render facts(scenario.brief.stages.map(item => [item.name, item.targets.join("、")]))}</dl>
          </section>
        {/if}
      {:else}
        {#if slots?.length}
          <section>
            {@render heading(frame.page === "detail" ? "购买确认" : "商店", "卡位从左到右")}
            <div class="slots" style:--columns={slots.length}>
              {#each slots as item, position}
                {@const card = item === "empty" ? undefined : item}
                {@const active = position + 1 === advice?.slot}
                {@const tracked = Boolean(!active && advice && card?.name && tracking.includes(card.name))}
                {@const name = item === "empty" ? "空" : card?.name ?? "未知"}
                {@const key = "slot-" + position}
                <button type="button" class="slot" class:selected={active} class:tracked disabled={!card?.name}
                  aria-expanded={card?.name ? inspection?.key === key : undefined} aria-controls={card?.name ? "inspect" : undefined}
                  onclick={e => inspection = { key, trigger: e.currentTarget, title: name, operator: name,
                    text: `当前样本第 ${position + 1} 格，标价 ${known(card?.cost)} 金币。` }}>
                  <small>第 {position + 1} 格</small>
                  <OperatorLabel {name} asset={operatorAsset(name)} className="slot-portrait" />
                  <small>{card?.cost == null ? "—" : `${card.cost} 金币${active ? " · 优先" : tracked ? " · 追踪" : ""}`}</small>
                </button>
              {/each}
            </div>
          </section>
        {/if}
        {#if ownFrame.capture || (ownFrame.board && layout)}
          {#key [selected, index, paused].join(",")}
            <ReplayBoard frame={ownFrame} board={ownFrame.board} {layout} {advice} portraits={scenario.portraits}
              {operatorAsset} inspect={value => inspection = value} inspectionKey={inspection?.key} {clearInspection} />
          {/key}
        {:else}
          <section>
            {@render heading("回合状态")}
            <dl class="data-list">{@render facts([["阶段", phase], ["调度中心", known(frame.level)],
              ["当前余额", known(frame.gold)], ["本轮刷新序号", known(frame.revision)]])}</dl>
          </section>
        {/if}
      {/if}
    </div>
    <aside class="sidebar" aria-label="本局建议和状态">
      <section id="recommendation" aria-live="polite">
        <div class="side-head"><h3>当前建议</h3><span id="price" hidden={cost == null}>{cost ?? ""}{cost == null ? "" : " 金币"}</span></div>
        <strong id="advice">{paused ? "提示已暂停" : adviceTitle(event)}</strong><p id="reason">{reason}</p>
        {#if proposed}
          <div class="action-delta" id="action-delta">
            <div><small>当前格位</small><span>{destination ? displayName(destination) : "空格"}</span></div>
            <span>→</span><div><small>建议上场</small><span>{displayName(proposed)}</span></div>
          </div>
        {/if}
      </section>
      <section id="covenants" hidden={!core.length}>
        <div class="side-head"><h3>核心盟约</h3><span class="sub" id="common">{common}</span></div>
        <ul class="layers" id="layers">
          {#each core as name (name)}
            {@const fact = observations[name]}
            {@const projected = advice?.projection?.layers[name]}
            <li>
              {#if Object.hasOwn(data.catalog.covenants, name)}
                <button type="button" class="basic" onclick={() => openReference("covenants", name)}>{name}</button>
              {:else}<b>{name}</b>{/if}
              <span class="counts">{fact?.layers == null ? "未知" : `${fact.layers} 层`}</span>
              <span class="label">{fact?.active == null ? "激活未知" : fact.active ? "已激活" : "未激活"}</span>
              {#if projected != null}<span class="label predicted">预计 {projected} 层</span>{/if}
            </li>
          {/each}
        </ul>
      </section>
      <section id="tracking" hidden={!ownFrame || (!editable && !tracking.length)}>
        <div class="side-head"><h3>阵容与追踪</h3><span class="sub" id="stage">{editable ? `预留 ${scenario.config.reserve} 金币` : stage?.name ?? ""}</span></div>
        {#if editable}
          <ToggleGroup.Root id="targets" class="track" type="multiple" aria-label="追踪干员" bind:value={targets}
            onValueChange={() => clearInspection()}>
            {#each scenario.config.targets ?? [] as name (name)}<ToggleGroup.Item value={name}>{name}</ToggleGroup.Item>{/each}
          </ToggleGroup.Root>
        {:else}
          <div id="targets" class="track">{#each tracking as name}<span class="tag">{name}</span>{/each}</div>
        {/if}
      </section>
      <section id="inspect" hidden={!inspection}>
        <div class="side-head"><h3 id="inspect-title">{inspection?.title ?? ""}</h3>
          <button type="button" id="close-inspect" class="basic" onclick={() => clearInspection(true)}>收起</button>
        </div>
        <p id="inspect-text">{inspection?.text ?? ""}</p>
        {#if inspection?.operator && Object.hasOwn(data.catalog.operators, inspection.operator)}
          {@const operator = inspection.operator}
          <button type="button" class="basic" id="inspect-reference" onclick={() => openReference("operators", operator)}>查看干员特质</button>
        {/if}
      </section>
    </aside>
  </div>
  <section class="replay" aria-labelledby="replay-title">
    <div class="footer-head">
      <div><h3 id="replay-title">本局回放</h3><p class="sub" id="evidence">{source} · 帧 {observation.id}</p></div>
      <div class="controls">
        <button type="button" class="basic" id="previous" disabled={index === 0} onclick={() => go(index - 1)}>上一帧</button>
        <output id="position">{index + 1} / {events.length}</output>
        <button type="button" class="basic" id="next" disabled={index >= events.length - 1} onclick={() => go(index + 1)}>下一帧</button>
        <button type="button" class="basic" id="pause" aria-pressed={paused}
          onclick={() => { paused = !paused; clearInspection(); }}>{paused ? "恢复提示" : "暂停提示"}</button>
      </div>
    </div>
    <div class="jumps" id="jumps" role="group" aria-label="回放关键节点">
      {#each jumps as [name, pos] (pos)}
        <button type="button" aria-current={pos === checkpoint ? "step" : undefined} onclick={() => go(pos)}>{name}</button>
      {/each}
    </div>
  </section>
{:else}
  <p class="sub">当前回放暂无可查看的帧。</p>
{/if}
