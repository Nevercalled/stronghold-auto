import type { ReplayEvent, Unit } from "./workbench-data";

export const labels: Record<string, string> = {match: "多人对局 · 联防与结算", phone_board: "手机部署 · 角峰",
  shop: "手机商店 · 购买核验", economy: "回合经济",
  positioning: "站位与朝向", growth: "多盟约预测", integrated: "购买与部署回归", settlement: "终极模拟 · 结算样例"};
export const pages: Record<string, string> = {squad: "开局情报", shop: "休整", preparation: "休整", detail: "购买确认", direction: "选择朝向", battle: "战斗", battlefield: "战场", defense: "联防",
  boss: "领袖战", ready: "已准备", settlement: "结算"};
export const directions = {east: "朝右", west: "朝左", north: "朝上", south: "朝下"};
export const arrows = {east: "→", west: "←", north: "↑", south: "↓"};
export const cells: Record<string, string> = {gate: "入口地面格", back: "后排高台", side: "侧翼高台", "left-ground": "左侧地面格"};
export const terrain: Record<string, string> = {ground: "地面格", high: "高台格"};
const people: Record<string, string> = {tank: "阻挡位", carry: "主输出", medic: "治疗位", "boss-dps": "领袖输出位"};
const actions: Record<string, string> = {wait: "等待下一帧", select: "建议购买", confirm: "核对购买", verified: "结果已核对",
  refresh: "建议刷新", freeze: "建议冻结", upgrade: "建议升级", turn: "调整朝向", deploy: "建议部署",
  swap: "建议换人", promote: "建议精锐化", ready: "可以准备开战", record: "对局已结算", pause: "暂停判断"};
export const reasons: Record<string, string> = {affordable: "符合当前追踪目标和预算。", same_offer: "卡位、干员和价格与已识别的商店一致。",
  paid: "余额和目标卡位发生了预期变化。", first_frame: "等待两帧一致的商店画面。",
  no_plan: "当前没有同时符合目标和预算的购买建议。", unmatched_dialog: "确认页与当前追踪建议不同。",
  formation_plan: "按本轮防线和当前阵容给出的调整。", formation_first_frame: "正在核对棋盘状态。",
  formation_verified: "已核对新的站位、朝向或形态。", formation_checked: "样本中的上场条件已满足。",
  forecast: "按当前策略比较战力、资金和盟约收益。", spectator: "等待回到本人视角。",
  settled: "已记录这局的本人盟约和团队结果。", ended: "回放已结束。",
  phone_offer: "实拍商店第 4 格为角峰，本次记录中以 2 金币购入。",
  phone_deploy: "实拍确认角峰在备战区第 8 位，左侧已标定地面格为空。",
  phone_facing: "实拍确认角峰进入目标格的朝向选择。",
  phone_placed: "已核对角峰在目标地面格朝右，备战区第 8 位已清空。"};
export const matchProgress: [string, (row: ReplayEvent) => boolean][] = [
  ["开局", row => row.observation.page === "squad"],
  ["购买", row => row.action === "select"],
  ["部署", row => row.action === "deploy"],
  ["换人", row => row.action === "swap"],
  ["准备", row => row.action === "ready"],
  ["联防", row => row.observation.page === "defense" && row.observation.own === true],
  ["观战", row => !row.observation.own],
  ["领袖", row => row.observation.page === "boss"],
  ["结算", row => row.action === "record"]
];
export const known = (value: string | number | null | undefined) => value ?? "未知";

export function cardFor(event: ReplayEvent) {
  if (event.action === "confirm") return event.observation.detail;
  if (event.action === "select" && event.slot != null) {
    const card = event.observation.slots?.[event.slot - 1];
    return card === "empty" ? undefined : card;
  }
}

export function displayName(unit: Unit) {
  return unit.name ?? people[unit.id] ?? unit.id;
}

export function adviceTitle(event: ReplayEvent) {
  const frame = event.observation;
  if (!frame.own) return "正在观战";
  if (frame.page === "squad") return "核对本局阵容";
  const unit = frame.board?.units.find(item => item.id === event.unit);
  const name = event.name ?? cardFor(event)?.name ?? (unit && displayName(unit)) ?? event.unit;
  if (!name) return actions[event.action] ?? "等待下一帧";
  if (event.action === "turn") return name + (event.facing ? directions[event.facing] : "");
  return actions[event.action] + " " + name;
}
