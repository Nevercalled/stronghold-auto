import type { Asset, Assets, Catalog, Category } from "./catalog-data";

export type Point = [number, number];
export type Facing = "east" | "west" | "north" | "south";

export interface Card { name: string; cost: number }
export interface Unit { id: string; name?: string; cell?: string | null; facing?: Facing | null }
export interface Board { layout?: string; units: Unit[] }
export interface Layout {
  capacity: number;
  cells: Record<string, { terrain: string }>;
  display?: { columns: number; rows: number; cells: Record<string, Point>; path: Point[] };
}

export interface Capture extends Asset {
  crop: [number, number, number, number];
  size: [number, number];
  point?: Point;
}

export interface BondObservation { active?: boolean; layers?: number }
export interface Frame {
  id: number;
  own?: boolean;
  page: string;
  round?: number;
  remaining_ms?: number;
  gold?: number;
  health?: number;
  level?: number;
  revision?: number;
  slots?: (Card | "empty" | null)[];
  slot_count?: number;
  detail?: Card & { slot: number };
  board?: Board;
  capture?: Capture;
  remaining_deployments?: number;
  covenants?: Record<string, BondObservation>;
  current_layers?: Record<string, number>;
}

export interface Settlement {
  outcome: string;
  effective_layers: Record<string, number | null>;
  common_layers: number | null;
}

export interface ReplayEvent {
  observation: Frame;
  action: string;
  reason: string;
  name?: string;
  unit?: string;
  slot?: number;
  cell?: string;
  facing?: Facing;
  cost?: number;
  remaining?: number;
  core?: string[];
  projection?: { common: number; layers: Record<string, number> };
  settlement?: Settlement;
}

export interface Scenario {
  source: string;
  config: { mode: string; targets?: string[]; reserve?: number; layouts?: Record<string, Layout> };
  events?: ReplayEvent[];
  variants?: { targets: string[]; events: ReplayEvent[] }[];
  brief?: { map?: string; strategy?: string; banned: string[]; core: string[];
    stages: { round: number; name: string; targets: string[] }[] };
  portraits?: Record<string, Asset>;
  title?: string;
  difficulty?: string;
}

export interface MapData {
  id: string;
  name: string;
  cells: string[];
  first_col: number;
  routes: { cells: Point[] }[];
  terrain: Record<string, Point[]>;
}

export interface WorkbenchData {
  scenarios: Record<string, Scenario>;
  maps: MapData[];
  catalog: Catalog;
  assets: Assets;
}

export interface Inspection {
  key: string;
  title: string;
  text: string;
  operator?: string;
  trigger: HTMLButtonElement;
}

export type OpenReference = (category: Category, name: string) => void;

export function nextArrow([col, row]: Point, [nextCol, nextRow]: Point) {
  return nextCol > col ? "→" : nextCol < col ? "←" : nextRow > row ? "↓" : "↑";
}
