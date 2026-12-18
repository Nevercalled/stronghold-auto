<script lang="ts">
  import { ToggleGroup } from "bits-ui";
  import CatalogImage from "./CatalogImage.svelte";
  import type { Asset } from "./catalog-data";
  import { nextArrow, type MapData } from "./workbench-data";

  let { maps, assets, embedded = false }: { maps: MapData[]; assets?: Record<string, Asset>; embedded?: boolean } = $props();
  let selected = $state("");
  let view = $state("");
  let map = $derived(maps.find(item => item.id === selected) ?? maps[0]);
  let photo = $derived(map && assets?.[map.id]);
  let showPhoto = $derived((view || (embedded ? "grid" : "photo")) === "photo" && Boolean(photo));
  let steps = $derived.by(() => {
    const result = new Map<string, Set<string>>();
    for (const route of map?.routes ?? []) {
      route.cells.slice(0, -1).forEach((point, index) => {
        const key = point.join(",");
        const directions = result.get(key) ?? new Set<string>();
        directions.add(nextArrow(point, route.cells[index + 1]));
        result.set(key, directions);
      });
    }
    return result;
  });
  const types: Record<string, [string, string, string]> = {
    G: ["ground", "地面", "地"], H: ["high", "高台", "高"], S: ["spawn", "出怪口", "入"],
    D: ["endpoint", "防守点", "守"], T: ["special", "特殊地形", "特"], X: ["blocked", "不可部署", ""]
  };
  const names: Record<string, string> = { hide: "隐匿", mire: "沼泽", speedup: "加速", infection: "红地板" };
</script>

<div class="page-heading"><h2 id={embedded ? "live-map-title" : "map-title"}>地图</h2><p class="sub">战场实图与部署格位</p></div>
<div id={embedded ? "live-map-thumbs" : "map-thumbs"} class="map-thumbs" role="group" aria-label="选择地图">
  {#each maps as item (item.id)}
    {@const thumbnail = assets?.[item.id]}
    <button type="button" class="map-thumb" data-map={item.id} aria-pressed={map?.id === item.id}
      onclick={() => selected = item.id}>
      {#if thumbnail}<CatalogImage asset={thumbnail} imageClass="" />{/if}
      <span>{item.name}</span>
    </button>
  {/each}
</div>
<ToggleGroup.Root type="single" class="map-controls" aria-label="地图显示方式"
  value={showPhoto ? "photo" : "grid"} onValueChange={value => { if (value) view = value; }}>
  <ToggleGroup.Item class="basic" value="photo" data-map-view="photo" disabled={!photo}>战场实图</ToggleGroup.Item>
  <ToggleGroup.Item class="basic" value="grid" data-map-view="grid" disabled={!map}>路线棋盘</ToggleGroup.Item>
  <strong id={embedded ? "live-map-name" : "map-name"}>{map?.name ?? ""}</strong>
</ToggleGroup.Root>
<div id={embedded ? "live-map-photo" : "map-photo"} class="map-photo" hidden={!showPhoto}>
  {#if showPhoto && photo && map}
    {#key map.id}<CatalogImage asset={photo} label={map.name + "战场实图"} eager imageClass="" />{/key}
    <a class="asset-credit" href="https://squad-pool.com/arknights-pacts?v=bo">图片来源 · SquadPool</a>
  {/if}
</div>
<div id={embedded ? "live-map-preview" : "map-preview"} class="map-grid" hidden={showPhoto}>
  {#if map && !showPhoto}
    <div class="field">
      <div class="board" style:--columns={map.cells[0]?.length ?? 1}>
        {#each map.cells as rowCells, row}
          {#each [...rowCells] as type, index}
            {@const col = map.first_col + index}
            {@const [className, label, mark] = types[type] ?? ["blocked", "未知", ""]}
            {@const direction = [...(steps.get([col, row].join(",")) ?? [])].join("")}
            {@const effect = Object.entries(map.terrain).find(([, points]) => points.some(pair => pair[0] === col && pair[1] === row))?.[0]}
            <div class={`tile ${className}`} title={`(${col}, ${row}) ${names[effect ?? ""] ?? label}${direction ? " · " + direction : ""}`}>
              {direction && type !== "S" && type !== "D" ? direction : mark}
            </div>
          {/each}
        {/each}
      </div>
      <p class="board-note">地 地面 · 高 高台 · 入 出怪口 · 守 防守点 · 特 特殊地形 · 箭头 地面路线</p>
    </div>
  {/if}
</div>
<p class="sub" id={embedded ? "live-map-status" : "map-status"}>
  {map ? (showPhoto ? "同编号战场参考实图。实际部署以本局可部署格为准。" : "不同波次或领袖的走法可能变化。") : "本地地图库尚未加载。"}
</p>
