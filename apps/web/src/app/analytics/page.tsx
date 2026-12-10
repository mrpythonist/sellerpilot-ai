"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, formatMinor, type AnalyticsOverview, type AnalyticsSection, type Organization } from "@/lib/api";

const SECTIONS: { key: keyof Omit<AnalyticsOverview, "organization_id" | "period_days" | "period_start" | "period_end">; title: string }[] = [
  { key: "store_performance", title: "Store performance" },
  { key: "product_performance", title: "Product performance" },
  { key: "profit_analytics", title: "Profit analytics" },
  { key: "inventory_analytics", title: "Inventory analytics" },
  { key: "supplier_analytics", title: "Supplier analytics" },
  { key: "competitor_analytics", title: "Competitor analytics" },
  { key: "order_exception_analytics", title: "Order exception analytics" },
  { key: "customer_support_analytics", title: "Customer support analytics" },
  { key: "agent_productivity", title: "Agent productivity" },
  { key: "financial_impact", title: "Financial impact" },
];

function Section({ title, section }: { title: string; section: AnalyticsSection }) {
  return (
    <div className="rounded border p-4">
      <h2 className="text-lg font-semibold">{title}</h2>
      {!section.available ? (
        <p className="mt-2 text-sm text-slate-600">Unavailable: {section.reason}</p>
      ) : (
        <pre className="mt-2 overflow-auto whitespace-pre-wrap text-xs text-slate-600">
          {JSON.stringify(section.data, null, 2)}
        </pre>
      )}
    </div>
  );
}

export default function AnalyticsPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [days, setDays] = useState("30");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string, periodDays: number) {
    setOverview(await api.getAnalyticsOverview(orgId, periodDays));
  }

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) {
          await load(orgs[0].id, 30);
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load analytics.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function changeDays(value: string) {
    setDays(value);
    if (organizations.length === 0) return;
    const parsed = Number.parseInt(value, 10);
    if (!Number.isNaN(parsed) && parsed >= 1) {
      await load(organizations[0].id, parsed);
    }
  }

  if (loading) return <p>Loading...</p>;

  const financialImpact = overview?.financial_impact.data.total_impact_minor;
  const impactMinor = typeof financialImpact === "number" ? financialImpact : null;

  return (
    <div>
      <h1 className="text-2xl font-bold">Analytics</h1>
      <p className="mt-2 text-slate-600">
        What the AI workforce has done and the measurable value it has delivered, from stored data
        only. Profit figures are the deterministic Phase 3 calculations, and financial impact is
        the sum of the stored decision values from Phase 5. Where data is missing, the section
        says so instead of showing an invented number.
      </p>
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}

      <div className="mt-4 flex items-center gap-2 text-sm">
        <label className="flex items-center gap-1">
          Period (days)
          <input className="w-20 rounded border px-2 py-1" value={days} onChange={(event) => changeDays(event.target.value)} />
        </label>
        {overview?.financial_impact.available && impactMinor !== null ? (
          <span className="text-slate-600">
            Total financial impact: {formatMinor(impactMinor, "USD")} (minor units: {impactMinor})
          </span>
        ) : null}
      </div>

      {overview ? (
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          {SECTIONS.map(({ key, title }) => (
            <Section key={key} title={title} section={overview[key]} />
          ))}
        </div>
      ) : (
        <p className="mt-4 text-sm text-slate-600">Create an organization first.</p>
      )}
    </div>
  );
}
