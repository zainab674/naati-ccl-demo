"use client";

import { Download, Search } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Badge, Card, cx, ErrorNote, inputClass, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";

type Total = { currency: string; total: number; count: number };
type Payment = {
  id: string; created_at: string; month: string; amount: number; currency: string; status: string; receipt_url: string;
  plan: { id: string; name: string } | null; student: { id: string; name: string; email: string };
};
type PaymentsData = {
  month: string; this_month: string; timezone: string; totals: Total[]; this_month_totals: Total[];
  by_month: (Total & { month: string })[]; by_plan: (Total & { plan_id: string | null; plan: string })[];
  items: Payment[]; count: number; truncated: boolean; plans: { id: string; name: string }[];
};

/** Amounts are stored in cents. */
const money = (cents: number, currency: string) =>
  new Intl.NumberFormat("en-AU", { style: "currency", currency: currency.toUpperCase() }).format(cents / 100);
const monthName = (m: string) =>
  new Date(`${m}-01T00:00:00`).toLocaleDateString("en-AU", { month: "long", year: "numeric" });
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const sumText = (totals: Total[]) => (totals.length ? totals.map((t) => money(t.total, t.currency)).join(" + ") : money(0, "aud"));

/** Admin > Payments: every payment Stripe confirmed, with totals by month and by plan, and a CSV export. */
export default function PaymentsPage() {
  const [month, setMonth] = useState("");
  const [plan, setPlan] = useState("");
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [data, setData] = useState<PaymentsData | null>(null);
  const [error, setError] = useState("");
  const params = new URLSearchParams({ month, plan, q: search }).toString();

  useEffect(() => {
    let live = true;
    api<PaymentsData>(`/admin/payments?${params}`)
      .then((d) => { if (live) { setData(d); setError(""); } })
      .catch((e) => { if (live) setError((e as Error).message); });
    return () => { live = false; };
  }, [params]);

  if (error && !data) return <ErrorNote>{error}</ErrorNote>;
  if (!data) return <Spinner label="Loading payments" />;
  const filtered = !!(month || plan || search);
  const maxMonth = Math.max(1, ...data.by_month.map((m) => m.total));

  return (
    <div className="space-y-6">
      <PageHeader title="Payments"
        subtitle={<>Every payment Stripe confirmed. Months follow {data.timezone.replace("_", " ")} time. Prices and plans are set in <Link href="/admin/plans" className="text-brand-600 hover:underline">Plans and pricing</Link>; refunds and disputes are handled in Stripe.</>}
        actions={<a href={`/api/admin/payments/export.csv?${params}`} className="inline-flex h-9 items-center gap-2 rounded-lg bg-white px-3 text-sm font-medium ring-1 ring-slate-200 hover:bg-slate-50">
          <Download className="size-4" /> Export CSV</a>} />
      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="grid gap-4 sm:grid-cols-3">
        <Card className="p-5">
          <div className="text-sm text-slate-500">This month ({monthName(data.this_month)})</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums">{sumText(data.this_month_totals)}</div>
          <div className="text-xs text-slate-500">{plural(data.this_month_totals.reduce((n, t) => n + t.count, 0), "payment")}</div>
        </Card>
        <Card className="p-5">
          <div className="text-sm text-slate-500">{month ? monthName(month) : "All time"}{(plan || search) && ", filtered"}</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums">{sumText(data.totals)}</div>
          <div className="text-xs text-slate-500">{plural(data.count, "payment")}</div>
        </Card>
        <Card className="p-5">
          <div className="text-sm text-slate-500">Average payment</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums">
            {data.totals.length ? data.totals.map((t) => money(Math.round(t.total / t.count), t.currency)).join(" · ") : "–"}
          </div>
          <div className="text-xs text-slate-500">{month ? monthName(month) : "All time"}</div>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="mb-3 font-semibold">By month</h2>
          {data.by_month.length === 0 ? <p className="text-sm text-slate-500">No payments yet.</p> : (
            <table className="w-full text-sm">
              <tbody>
                {data.by_month.map((m) => (
                  <tr key={`${m.month}-${m.currency}`} className="border-t border-slate-100 first:border-0">
                    <td className="py-2">
                      <button onClick={() => setMonth(month === m.month ? "" : m.month)}
                        className={cx("hover:underline", month === m.month ? "font-semibold text-brand-700" : "text-slate-700")}>{monthName(m.month)}</button>
                    </td>
                    <td className="w-1/3 px-3"><div className="h-2 rounded-full bg-brand-600" style={{ width: `${(100 * m.total) / maxMonth}%` }} /></td>
                    <td className="py-2 text-right tabular-nums">{money(m.total, m.currency)}</td>
                    <td className="py-2 pl-3 text-right text-slate-500 tabular-nums">{m.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
        <Card className="p-5">
          <h2 className="mb-3 font-semibold">By plan{month && `, ${monthName(month)}`}</h2>
          {data.by_plan.length === 0 ? <p className="text-sm text-slate-500">No payments{filtered && " match"}.</p> : (
            <table className="w-full text-sm">
              <tbody>
                {data.by_plan.map((p) => (
                  <tr key={`${p.plan_id}-${p.currency}`} className="border-t border-slate-100 first:border-0">
                    <td className="py-2">{p.plan}</td>
                    <td className="py-2 text-right tabular-nums">{money(p.total, p.currency)}</td>
                    <td className="py-2 pl-3 text-right text-slate-500 tabular-nums">{p.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>

      <Card className="p-5">
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <form className="relative min-w-56 flex-1" onSubmit={(e) => { e.preventDefault(); setSearch(q); }}>
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
            <input className={cx(inputClass, "mt-0 pl-9")} placeholder="Student name or email, then Enter" value={q}
              onChange={(e) => { setQ(e.target.value); if (!e.target.value) setSearch(""); }} aria-label="Search by student" />
          </form>
          <select className={cx(inputClass, "mt-0 sm:w-48")} value={plan} onChange={(e) => setPlan(e.target.value)} aria-label="Plan">
            <option value="">All plans</option>
            {data.plans.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            <option value="none">No plan recorded</option>
          </select>
          <input type="month" className={cx(inputClass, "mt-0 sm:w-44")} value={month} onChange={(e) => setMonth(e.target.value)} aria-label="Month" />
          {filtered && <button className="text-sm text-brand-600 hover:underline" onClick={() => { setMonth(""); setPlan(""); setQ(""); setSearch(""); }}>Clear filters</button>}
        </div>
        {data.items.length === 0 ? <p className="text-sm text-slate-500">No payments{filtered ? " match these filters" : " yet"}.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs uppercase tracking-wide text-slate-500">
                <th className="py-2">Date ({data.timezone.split("/").pop()?.replace("_", " ")} time)</th><th>Student</th><th>Plan</th><th className="text-right">Amount</th><th className="pl-3">Status</th><th />
              </tr></thead>
              <tbody>
                {data.items.map((p) => (
                  <tr key={p.id} className="border-t border-slate-100">
                    <td className="whitespace-nowrap py-2">{new Date(p.created_at).toLocaleString("en-AU", { dateStyle: "medium", timeStyle: "short", timeZone: data.timezone })}</td>
                    <td><Link href={`/admin/students/${p.student.id}`} className="text-brand-600 hover:underline">{p.student.name}</Link>
                      <div className="text-xs text-slate-500">{p.student.email}</div></td>
                    <td>{p.plan?.name ?? <span className="text-slate-400">No plan recorded</span>}</td>
                    <td className="text-right tabular-nums">{money(p.amount, p.currency)}</td>
                    <td className="pl-3"><Badge tone={p.status === "paid" ? "green" : "amber"}>{p.status}</Badge></td>
                    <td className="text-right">{p.receipt_url && <a href={p.receipt_url} target="_blank" rel="noreferrer" className="text-brand-600 hover:underline">Receipt</a>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data.truncated && <p className="mt-3 text-xs text-slate-500">Showing the newest {data.items.length} of {data.count}. Export CSV for all of them.</p>}
      </Card>
    </div>
  );
}
