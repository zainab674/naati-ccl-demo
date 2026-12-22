"use client";

import { ArrowDown, ArrowUp, CheckCircle2, Eye, EyeOff, Plus, Star, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Badge, Button, Card, ErrorNote, Field, inputClass, PageHeader, Spinner, SuccessNote } from "@/components/ui";
import { api } from "@/lib/api";

type AdminPlan = {
  id: string; key: string; name: string; tagline: string; description: string; features: string[];
  price_display: string; stripe_price_id: string; price_shown: string; contact_only: boolean; contact_email: string;
  cta_label: string; highlight: boolean; active: boolean; sort_order: number; buyable: boolean;
  active_subscriptions: number; used: boolean; access_days: number | null;
};
type PlansData = { plans: AdminPlan[]; stripe_configured: boolean; checkout_mode: string };
type Draft = Omit<AdminPlan, "features"> & { features: string };

const toDraft = (p: AdminPlan): Draft => ({ ...p, features: p.features.join("\n") });

/** Admin > Plans and pricing: the plans on the pricing pages, their price and what checkout charges. */
export default function PlansPage() {
  const [data, setData] = useState<PlansData | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    api<PlansData>("/admin/plans").then((d) => { setData(d); setSelected(d.plans[0]?.id ?? null); })
      .catch((e) => setError((e as Error).message));
  }, []);

  const replace = (plans: AdminPlan[]) => setData((d) => (d ? { ...d, plans } : d));

  if (error && !data) return <ErrorNote>{error}</ErrorNote>;
  if (!data) return <Spinner label="Loading plans" />;
  const plan = data.plans.find((p) => p.id === selected) ?? null;

  const move = async (p: AdminPlan, direction: -1 | 1) => {
    try { replace((await api<{ plans: AdminPlan[] }>(`/admin/plans/${p.id}/move`, { method: "POST", json: { direction } })).plans); }
    catch (e) { setError((e as Error).message); }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="Plans and pricing"
        subtitle={<>The plans students can buy. Visible plans appear on the <Link href="/pricing" target="_blank" className="text-brand-600 hover:underline">pricing page</Link>, the home page and the plan pages, in this order.</>}
        actions={<Button onClick={() => { setCreating(true); setSelected(null); }}><Plus className="size-4" /> New plan</Button>} />

      {!data.stripe_configured && (
        <div className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-200">
          Payments are not set up on this server (STRIPE_SECRET_KEY is missing), so no plan can be bought online yet. You can still prepare the plans here.
        </div>
      )}
      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="grid gap-6 lg:grid-cols-[20rem_1fr]">
        <Card className="h-fit p-2">
          <ul className="space-y-1">
            {data.plans.map((p, i) => (
              <li key={p.id} className={`flex items-center gap-2 rounded-lg px-2 py-2 ${p.id === selected ? "bg-brand-50 ring-1 ring-brand-200" : "hover:bg-slate-50"}`}>
                <button className="min-w-0 flex-1 text-left" onClick={() => { setSelected(p.id); setCreating(false); }}>
                  <div className="flex items-center gap-1.5 truncate font-medium text-ink">
                    {p.highlight && <Star className="size-3.5 shrink-0 fill-amber-400 text-amber-400" aria-label="Most popular" />}
                    {p.name}
                  </div>
                  <div className="mt-0.5 flex flex-wrap gap-1 text-xs">
                    {!p.active ? <Badge>Hidden</Badge> : p.buyable ? <Badge tone="green">On sale</Badge> : <Badge tone="amber">Contact us</Badge>}
                    {p.price_shown && <span className="text-slate-500">{p.price_shown}</span>}
                  </div>
                </button>
                <div className="flex flex-col">
                  <button title="Move up" aria-label={`Move ${p.name} up`} disabled={i === 0} onClick={() => move(p, -1)}
                    className="rounded p-0.5 text-slate-400 hover:text-ink disabled:opacity-30"><ArrowUp className="size-3.5" /></button>
                  <button title="Move down" aria-label={`Move ${p.name} down`} disabled={i === data.plans.length - 1} onClick={() => move(p, 1)}
                    className="rounded p-0.5 text-slate-400 hover:text-ink disabled:opacity-30"><ArrowDown className="size-3.5" /></button>
                </div>
              </li>
            ))}
            {!data.plans.length && <li className="px-2 py-3 text-sm text-slate-500">No plans yet.</li>}
          </ul>
        </Card>

        {creating ? (
          <NewPlan onCancel={() => setCreating(false)} onCreated={(plans, id) => { replace(plans); setSelected(id); setCreating(false); }} />
        ) : plan ? (
          <div className="min-w-0 space-y-6">
            <PlanEditor key={plan.id} plan={plan} checkoutMode={data.checkout_mode} stripeConfigured={data.stripe_configured}
              onSaved={replace} onDeleted={(plans) => { replace(plans); setSelected(plans[0]?.id ?? null); }} />
            <PlanContent key={`c-${plan.id}`} plan={plan} />
          </div>
        ) : null}
      </div>
    </div>
  );
}

function NewPlan({ onCancel, onCreated }: { onCancel: () => void; onCreated: (plans: AdminPlan[], id: string) => void }) {
  const [name, setName] = useState("");
  const [key, setKey] = useState("");
  const [keyEdited, setKeyEdited] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 59);

  return (
    <Card className="space-y-4 p-5">
      <h2 className="text-lg font-semibold text-ink">New plan</h2>
      <Field label="Name" value={name} maxLength={100} autoFocus
        onChange={(e) => { setName(e.target.value); if (!keyEdited) setKey(slug(e.target.value)); }} />
      <Field label="Key" value={key} maxLength={59} onChange={(e) => { setKey(slug(e.target.value)); setKeyEdited(true); }}
        hint={<>Used in the enrol link (/enrol/{key || "key"}). It can&apos;t be changed later.</>} />
      <p className="text-sm text-slate-500">The plan starts hidden. Fill in its details and price, then make it visible.</p>
      {error && <ErrorNote>{error}</ErrorNote>}
      <div className="flex gap-2">
        <Button loading={busy} disabled={!name.trim() || key.length < 2} onClick={async () => {
          setBusy(true); setError("");
          try {
            const r = await api<{ plans: AdminPlan[]; id: string }>("/admin/plans", { method: "POST", json: { key, name: name.trim() } });
            onCreated(r.plans, r.id);
          } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
        }}>Create plan</Button>
        <Button variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
    </Card>
  );
}

function PlanEditor({ plan, checkoutMode, stripeConfigured, onSaved, onDeleted }: {
  plan: AdminPlan; checkoutMode: string; stripeConfigured: boolean;
  onSaved: (plans: AdminPlan[]) => void; onDeleted: (plans: AdminPlan[]) => void;
}) {
  const [f, setF] = useState<Draft>(toDraft(plan));
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const [priceCheck, setPriceCheck] = useState("");
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => { setF((x) => ({ ...x, [k]: v })); setOk(""); };

  const original = toDraft(plan);
  const fields = ["name", "tagline", "description", "features", "price_display", "stripe_price_id", "contact_only",
    "contact_email", "cta_label", "highlight", "active", "access_days"] as const;
  const dirty = fields.some((k) => f[k] !== original[k]);

  const run = async (name: string, fn: () => Promise<{ plans: AdminPlan[] }>, done: string) => {
    setBusy(name); setError(""); setOk("");
    try {
      const { plans } = await fn();
      // Show what the server saved (trimmed text, empty lines dropped), so the form is no longer "changed".
      const saved = plans.find((p) => p.id === plan.id);
      if (saved) setF(toDraft(saved));
      onSaved(plans); setOk(done);
    } catch (e) { setError((e as Error).message); } finally { setBusy(""); }
  };

  const save = () => run("save", () => api(`/admin/plans/${plan.id}`, { method: "PATCH", json: {
    ...Object.fromEntries(fields.map((k) => [k, f[k]])),
    features: f.features.split("\n").map((x) => x.trim()).filter(Boolean),
    access_days: f.access_days ?? 0,
  } }), "Plan saved. The pricing pages show it within a minute.");

  // A plan sold for a number of days is paid once; the others follow the server's STRIPE_CHECKOUT_MODE.
  const recurring = !f.access_days && checkoutMode === "subscription";
  const sellsOnline = !f.contact_only && !!f.stripe_price_id.trim();
  const area = `${inputClass} h-auto py-2`;

  return (
    <Card className="space-y-6 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-ink">{plan.name}</h2>
          <p className="text-sm text-slate-500">Key <code className="rounded bg-slate-100 px-1">{plan.key}</code>
            {plan.active_subscriptions > 0 && <> · {plan.active_subscriptions} active subscription{plan.active_subscriptions === 1 ? "" : "s"}</>}</p>
        </div>
        <label className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium text-ink">
          <input type="checkbox" className="size-4 accent-brand-600" checked={f.active} onChange={(e) => set("active", e.target.checked)} />
          {f.active ? <><Eye className="size-4" /> Visible on the site</> : <><EyeOff className="size-4" /> Hidden</>}
        </label>
      </div>

      <section className="space-y-4">
        <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Plan card</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name" value={f.name} maxLength={100} onChange={(e) => set("name", e.target.value)} />
          <Field label="Button text" value={f.cta_label} maxLength={60} placeholder={sellsOnline ? "Enrol now" : "Contact us"}
            onChange={(e) => set("cta_label", e.target.value)} />
        </div>
        <Field label="Tagline" value={f.tagline} maxLength={200} onChange={(e) => set("tagline", e.target.value)}
          hint="One line under the price." />
        <label className="block">
          <span className="text-sm font-medium text-slate-700">What&apos;s included</span>
          <textarea className={area} rows={6} value={f.features} onChange={(e) => set("features", e.target.value)} />
          <span className="mt-1 block text-xs text-slate-500">One item per line.</span>
        </label>
        <label className="block">
          <span className="text-sm font-medium text-slate-700">Description</span>
          <textarea className={area} rows={3} value={f.description} maxLength={5000} onChange={(e) => set("description", e.target.value)} />
        </label>
        <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-ink">
          <input type="checkbox" className="size-4 accent-brand-600" checked={f.highlight} onChange={(e) => set("highlight", e.target.checked)} />
          Show the &quot;Most popular&quot; badge (only one plan can have it)
        </label>
      </section>

      <section className="space-y-4">
        <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Price and payment</h3>
        <div className="flex flex-wrap gap-4 text-sm">
          <label className="inline-flex cursor-pointer items-center gap-2">
            <input type="radio" name="sell" className="accent-brand-600" checked={!f.contact_only} onChange={() => set("contact_only", false)} />
            Sell online with Stripe
          </label>
          <label className="inline-flex cursor-pointer items-center gap-2">
            <input type="radio" name="sell" className="accent-brand-600" checked={f.contact_only} onChange={() => set("contact_only", true)} />
            &quot;Contact us&quot; only
          </label>
        </div>
        {!f.contact_only && (
          <div className="max-w-xs">
            <Field label="Days of access (one-off payment)" type="number" min={1} max={3650} value={f.access_days ?? ""} placeholder="e.g. 30 or 90"
              onChange={(e) => { set("access_days", e.target.value ? Math.max(1, Math.floor(Number(e.target.value))) : null); setPriceCheck(""); }}
              hint={f.access_days ? `Students pay once and have access for ${f.access_days} days from the payment. Nothing renews.`
                : checkoutMode === "subscription" ? "Empty: a subscription that renews until it is cancelled." : "Empty: paid once, with no end date."} />
          </div>
        )}
        {!f.contact_only ? (
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <Field label="Stripe price ID" value={f.stripe_price_id} maxLength={100} placeholder="price_1AbC..."
                onChange={(e) => { set("stripe_price_id", e.target.value.trim()); setPriceCheck(""); }}
                hint={<>In Stripe: Product catalogue → the product → the price → copy its ID. Checkout charges this price ({recurring ? "it must be a recurring price" : "it must be a one-off price"}).</>} />
              {stripeConfigured && plan.stripe_price_id && f.stripe_price_id === plan.stripe_price_id && f.access_days === plan.access_days && (
                <Button size="sm" variant="secondary" className="mt-2" loading={busy === "check"} onClick={async () => {
                  setBusy("check"); setPriceCheck(""); setError("");
                  try {
                    const r = await api<{ amount: string; active: boolean; matches_checkout_mode: boolean; expected: string }>(`/admin/plans/${plan.id}/check-price`, { method: "POST" });
                    setPriceCheck([`Stripe charges ${r.amount}.`, !r.active && "This price is archived in Stripe.",
                      !r.matches_checkout_mode && `This plan needs a ${r.expected} price, but this one is ${r.expected === "recurring" ? "one-off" : "recurring"}: students could not pay.`]
                      .filter(Boolean).join(" "));
                  } catch (e) { setError((e as Error).message); } finally { setBusy(""); }
                }}><CheckCircle2 className="size-4" /> Check price in Stripe</Button>
              )}
              {priceCheck && <p className="mt-2 text-sm text-slate-700">{priceCheck}</p>}
            </div>
            <Field label="Price shown on the site" value={f.price_display} maxLength={60} placeholder={plan.price_shown || (f.access_days ? `$59 AUD for ${f.access_days} days` : "$99 AUD / month")}
              onChange={(e) => set("price_display", e.target.value)}
              hint="Leave empty to show the Stripe price automatically. If you type one, keep it the same as the Stripe price." />
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Contact email" type="email" value={f.contact_email} maxLength={200} onChange={(e) => set("contact_email", e.target.value)}
              hint="The button opens an email to this address. Empty: the contact page." />
            <Field label="Price shown on the site (optional)" value={f.price_display} maxLength={60} placeholder="Contact us for pricing"
              onChange={(e) => set("price_display", e.target.value)} />
          </div>
        )}
        {!f.contact_only && !f.stripe_price_id && (
          <p className="text-sm text-amber-700">Without a Stripe price ID this plan shows &quot;Contact us&quot; on the site.</p>
        )}
      </section>

      {error && <ErrorNote>{error}</ErrorNote>}
      {ok && <SuccessNote>{ok}</SuccessNote>}

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
        <div className="flex gap-2">
          <Button loading={busy === "save"} disabled={!dirty || !f.name.trim()} onClick={save}>Save plan</Button>
          {dirty && <Button variant="ghost" onClick={() => { setF(original); setError(""); }}>Undo changes</Button>}
        </div>
        <Button variant="ghost" className="text-rose-600 hover:bg-rose-50" loading={busy === "delete"}
          title={plan.used ? "Students have bought this plan. Hide it instead." : undefined}
          disabled={plan.used}
          onClick={async () => {
            if (!confirm(`Delete the plan "${plan.name}"? This can't be undone.`)) return;
            setBusy("delete"); setError("");
            try { onDeleted((await api<{ plans: AdminPlan[] }>(`/admin/plans/${plan.id}`, { method: "DELETE" })).plans); }
            catch (e) { setError((e as Error).message); setBusy(""); }
          }}><Trash2 className="size-4" /> Delete plan</Button>
      </div>
      {plan.used && <p className="-mt-3 text-right text-xs text-slate-500">Plans students have bought can be hidden but not deleted.</p>}
    </Card>
  );
}

type ContentItem = { id: string; title: string; status: string; access: "free" | "all" | "this" | "other"; language: string | null; plans: string[] };
type ContentData = { content: Record<string, ContentItem[]>; groups: Record<string, string> };

/** What this plan unlocks: tick courses, mock tests, dialogues and resources. An item can be in several plans. */
function PlanContent({ plan }: { plan: AdminPlan }) {
  const [data, setData] = useState<ContentData | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [q, setQ] = useState("");

  useEffect(() => {
    api<ContentData>(`/admin/plans/${plan.id}/content`).then(setData).catch((e) => setError((e as Error).message));
  }, [plan.id]);

  const toggle = async (kind: string, ids: string[], included: boolean) => {
    if (!ids.length) return;
    setBusy(`${kind}:${ids.length === 1 ? ids[0] : "all"}`); setError("");
    try {
      const r = await api<{ content: ContentData["content"] }>(`/admin/plans/${plan.id}/content`, { method: "POST", json: { kind, ids, included } });
      setData((d) => (d ? { ...d, content: r.content } : d));
    } catch (e) { setError((e as Error).message); } finally { setBusy(""); }
  };

  if (!data) return <Card className="p-5">{error ? <ErrorNote>{error}</ErrorNote> : <Spinner label="Loading content" />}</Card>;
  const needle = q.trim().toLowerCase();

  return (
    <Card className="space-y-5 p-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">What {plan.name} unlocks</h3>
          <p className="mt-1 text-sm text-slate-500">Tick the courses, mock tests, dialogues and resources students on this plan can open.
            One item can be in several plans: ticking it here keeps its other plans. Free items are open to everyone.</p>
        </div>
        <input className={`${inputClass} max-w-xs`} placeholder="Search by title" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search content" />
      </div>
      {error && <ErrorNote>{error}</ErrorNote>}
      {Object.entries(data.groups).map(([kind, label]) => {
        const items = (data.content[kind] ?? []).filter((i) => !needle || i.title.toLowerCase().includes(needle));
        const inPlan = (i: ContentItem) => i.access !== "other";
        const notIn = items.filter((i) => !inPlan(i)).map((i) => i.id);
        const removable = items.filter((i) => i.access === "this" || i.access === "all").map((i) => i.id);
        return (
          <section key={kind}>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h4 className="font-semibold text-ink">{label} <span className="text-sm font-normal text-slate-500">
                {(data.content[kind] ?? []).filter(inPlan).length} of {(data.content[kind] ?? []).length} included</span></h4>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" disabled={!notIn.length} loading={busy === `${kind}:all`} onClick={() => toggle(kind, notIn, true)}>Add all</Button>
                <Button size="sm" variant="ghost" disabled={!removable.length} onClick={() => {
                  if (confirm(`Remove ${removable.length} item(s) from ${plan.name}?`)) toggle(kind, removable, false);
                }}>Remove all</Button>
              </div>
            </div>
            {items.length === 0 ? <p className="text-sm text-slate-500">{needle ? "No matches." : "Nothing yet."}</p> : (
              <ul className="max-h-80 divide-y divide-slate-100 overflow-y-auto rounded-lg ring-1 ring-slate-200">
                {items.map((i) => (
                  <li key={i.id}>
                    <label className={`flex items-center gap-3 px-3 py-2 text-sm ${i.access === "free" ? "cursor-default" : "cursor-pointer hover:bg-slate-50"}`}>
                      <input type="checkbox" className="size-4 accent-brand-600" checked={inPlan(i)} disabled={i.access === "free" || busy !== ""}
                        onChange={(e) => toggle(kind, [i.id], e.target.checked)} />
                      <span className="min-w-0 flex-1 truncate text-ink">{i.title}</span>
                      {i.language && <span className="hidden text-xs text-slate-500 sm:inline">{i.language}</span>}
                      {i.status !== "Published" && <Badge>{i.status}</Badge>}
                      {i.access === "free" ? <Badge tone="brand">Free for everyone</Badge>
                        : i.access === "all" ? <Badge tone="green">All paid plans</Badge>
                        : <Badge tone={i.access === "this" ? "green" : undefined}>{i.plans.join(" / ")}</Badge>}
                    </label>
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </Card>
  );
}
