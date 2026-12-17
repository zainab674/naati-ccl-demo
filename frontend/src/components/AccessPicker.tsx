"use client";

import { useEffect, useState } from "react";

import { Badge, inputClass } from "@/components/ui";
import { api } from "@/lib/api";

type PlanOption = { key: string; name: string; active: boolean };
export type Access = { is_free: boolean; plan_keys: string[] };

let cache: Promise<PlanOption[]> | null = null;
/** The plans an item can be limited to (Admin > Plans and pricing), loaded once per page. */
export function usePlanOptions(): PlanOption[] {
  const [plans, setPlans] = useState<PlanOption[]>([]);
  useEffect(() => {
    cache ??= api<PlanOption[]>("/admin/plan-options").catch(() => { cache = null; return []; });
    let live = true;
    cache.then((p) => { if (live) setPlans(p); });
    return () => { live = false; };
  }, []);
  return plans;
}

/** Who can open a course, lesson, dialogue, mock test or resource: everyone (free), any paid plan, or chosen plans. */
export function AccessPicker({ value, onChange, freeLabel = "Free: any signed-in student, no plan needed", note }:
  { value: Access; onChange: (v: Access) => void; freeLabel?: string; note?: string }) {
  const plans = usePlanOptions();
  const mode = value.is_free ? "free" : value.plan_keys.length ? "plans" : "paid";
  const set = (m: string) => {
    if (m === "free") onChange({ is_free: true, plan_keys: [] });
    else if (m === "paid") onChange({ is_free: false, plan_keys: [] });
    else onChange({ is_free: false, plan_keys: value.plan_keys.length ? value.plan_keys : plans.filter((p) => p.key === "coaching").map((p) => p.key) });
  };
  const toggle = (key: string) => {
    const next = value.plan_keys.includes(key) ? value.plan_keys.filter((k) => k !== key) : [...value.plan_keys, key];
    onChange({ is_free: false, plan_keys: plans.map((p) => p.key).filter((k) => next.includes(k)) });
  };
  const unknown = value.plan_keys.filter((k) => !plans.some((p) => p.key === k));
  return (
    <fieldset className="space-y-1.5 text-sm">
      <legend className="mb-1 font-medium text-slate-700">Who can open it</legend>
      {[["free", freeLabel], ["paid", "Any paid plan"], ["plans", "Only these plans"]].map(([m, label]) => (
        <label key={m} className="flex items-center gap-2">
          <input type="radio" checked={mode === m} onChange={() => set(m)} className="accent-brand-600" /> {label}
        </label>
      ))}
      {mode === "plans" && (
        <div className="ml-6 space-y-1 rounded-lg bg-slate-50 p-2 ring-1 ring-slate-200">
          {plans.map((p) => (
            <label key={p.key} className="flex items-center gap-2">
              <input type="checkbox" checked={value.plan_keys.includes(p.key)} onChange={() => toggle(p.key)} className="accent-brand-600" />
              {p.name}{!p.active && <span className="text-xs text-slate-500">(hidden)</span>}
            </label>
          ))}
          {unknown.length > 0 && <p className="text-xs text-amber-700">Deleted plan(s): {unknown.join(", ")}</p>}
          {value.plan_keys.length === 0 && <p className="text-xs text-amber-700">Tick at least one plan, or choose Any paid plan.</p>}
          <p className="text-xs text-slate-500">Students on other plans see it locked, with an upgrade message.</p>
        </div>
      )}
      {note && <p className="text-xs text-slate-500">{note}</p>}
    </fieldset>
  );
}

/** "Free" or the plan names, for admin lists. */
export function AccessBadges({ value }: { value: Access }) {
  const plans = usePlanOptions();
  if (value.is_free) return <Badge tone="brand">Free</Badge>;
  if (!value.plan_keys.length) return null;
  return <Badge tone="violet">{value.plan_keys.map((k) => plans.find((p) => p.key === k)?.name ?? k).join(" / ")} only</Badge>;
}

/** The plan a hand-given access opens: one plan, or every plan's content. */
export function PlanSelect({ plans, value, onChange, disabled }:
  { plans: PlanOption[]; value: string; onChange: (key: string) => void; disabled?: boolean }) {
  return (
    <label className="block"><span className="text-sm font-medium text-slate-700">Plan</span>
      <select className={inputClass} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        <option value="">All plans (opens everything)</option>
        {plans.map((p) => <option key={p.key} value={p.key}>{p.name}{!p.active ? " (hidden)" : ""}</option>)}
      </select>
      <span className="mt-1 block text-xs text-slate-500">Content limited to some plans (e.g. Coaching only) opens only for those plans.</span>
    </label>
  );
}
