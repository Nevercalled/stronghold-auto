export const labels = {
  operators: "干员",
  equipment: "装备",
  covenants: "盟约",
  strategies: "策略",
  bosses: "领袖"
} as const;

export type Category = keyof typeof labels;

interface Trait {
  traitType?: string;
  traitDescription?: string;
}

export interface Entry {
  tier?: number;
  kind?: string;
  covenants?: string[];
  forms?: (Trait[] | string | null)[];
  required?: number;
  effects?: { condition?: string; text?: string }[];
  initiator?: string;
  description?: string;
  unlockRequirement?: string;
  enemyIndex?: string;
  abilityList?: string[];
}

export interface Asset {
  url: string;
  note?: string;
  crop?: [number, number, number, number];
  size?: [number, number];
}

export type Catalog = Record<Category, Record<string, Entry>>;
export type Assets = Partial<Record<Category | "maps", Record<string, Asset>>>;

export function traits(entry: Entry, form: number): Trait[] {
  const value = entry.forms?.[form];
  return Array.isArray(value) ? value : [];
}

export function excerpt(category: Category, entry: Entry, form: number) {
  switch (category) {
    case "operators":
      return traits(entry, form).map(trait => trait.traitDescription).filter(Boolean).join("；");
    case "equipment": {
      const value = entry.forms?.[form];
      return typeof value === "string" ? value : undefined;
    }
    case "covenants":
      return entry.effects?.[0]?.text;
    default:
      return entry.description;
  }
}

export function summary(category: Category, entry: Entry) {
  switch (category) {
    case "operators": return entry.covenants?.join(" · ") || "干员";
    case "equipment": return `第 ${entry.tier} 阶装备`;
    case "covenants": return `激活需 ${entry.required} 人`;
    case "strategies": return entry.initiator || "策略";
    default: return entry.enemyIndex || "领袖";
  }
}
