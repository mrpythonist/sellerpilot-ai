"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  formatMoney,
  type CategoryTrend,
  type Organization,
  type Ranking,
  type ResearchResult,
} from "@/lib/api";

const DIMENSIONS: { key: string; label: string }[] = [
  { key: "demand", label: "Demand" },
  { key: "sales_velocity", label: "Sales velocity" },
  { key: "trend_momentum", label: "Trend momentum" },
  { key: "competition", label: "Competition" },
  { key: "exact_supplier_match", label: "Exact supplier match" },
  { key: "supplier_availability", label: "Supplier availability" },
  { key: "shipping", label: "Shipping" },
  { key: "profitability", label: "Profitability" },
  { key: "returns_risk", label: "Returns risk" },
  { key: "compliance_risk", label: "Data completeness" },
  { key: "data_confidence", label: "Data confidence" },
];

export default function ResearchPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [rankings, setRankings] = useState<Ranking[]>([]);
  const [results, setResults] = useState<ResearchResult[]>([]);
  const [trends, setTrends] = useState<CategoryTrend[]>([]);
  const [trendsNote, setTrendsNote] = useState("");
  const [selected, setSelected] = useState<ResearchResult | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    const rankingPage = await api.listRankings(orgId);
    setRankings(rankingPage.data);
    const resultPage = await api.listResearchResults(orgId);
    setResults(resultPage.data);
    const trendPage = await api.listTrends(orgId);
    setTrends(trendPage.data);
    setTrendsNote(trendPage.note);
  }

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) {
          await load(orgs[0].id);
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load research.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function runResearch() {
    if (organizations.length === 0) return;
    try {
      const run = await api.startResearchRun(organizations[0].id);
      setNotice(`Research run completed: ${run.results_count} products evaluated.`);
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Research run failed.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Product research</h1>
      <p className="mt-2 text-slate-600">
        Research is computed from this organization&apos;s own stored data: synced orders and listings, imported
        reviews, stored supplier records, profit calculations, and inventory levels. Dimensions with no data are
        shown as unavailable and lower the confidence score. Nothing here is a live marketplace feed.
      </p>
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      <div className="mt-4">
        <button className="rounded bg-brand-600 px-4 py-2 text-white" onClick={runResearch}>
          Run research over all products
        </button>
      </div>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Rankings ({rankings.length})</h2>
        {rankings.length === 0 ? (
          <p className="mt-2 text-slate-600">No research run has completed yet. Run research above.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {rankings.map((ranking) => (
              <li key={ranking.product_id} className="rounded border p-3">
                <button
                  className="font-semibold text-brand-600 underline"
                  onClick={() => setSelected(results.find((result) => result.product_id === ranking.product_id) || null)}
                >
                  #{ranking.rank} {ranking.product_name || "Unnamed product"}
                </button>
                {ranking.total_score !== null ? ` - total ${ranking.total_score}` : " - no total score"}
                {` - confidence ${(ranking.confidence_score * 100).toFixed(0)}%`}
                <div className="mt-2 grid grid-cols-2 gap-1 md:grid-cols-3">
                  {DIMENSIONS.map((dimension) => {
                    const value = ranking.dimension_scores[dimension.key];
                    return (
                      <span key={dimension.key}>
                        {dimension.label}: {value === null || value === undefined ? "unavailable" : value}
                      </span>
                    );
                  })}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {selected ? (
        <section className="mt-6">
          <h2 className="text-lg font-semibold">Research detail</h2>
          <p className="mt-2 text-sm text-slate-600">
            Total score {selected.total_score === null ? "unavailable" : selected.total_score}, confidence{" "}
            {(selected.confidence_score * 100).toFixed(0)}%. Units sold in 30 days:{" "}
            {String(selected.evidence.units_sold_30d ?? "unknown")}, in 7 days:{" "}
            {String(selected.evidence.units_sold_7d ?? "unknown")}. Reviews:{" "}
            {String(selected.evidence.review_count ?? 0)}
            {selected.evidence.average_rating !== undefined && selected.evidence.average_rating !== null
              ? `, average rating ${String(selected.evidence.average_rating)}`
              : ""}
            .
          </p>
          {selected.missing_data.length > 0 ? (
            <div className="mt-2">
              <h3 className="font-semibold">Missing data</h3>
              <ul className="mt-1 list-disc pl-5 text-sm text-slate-600">
                {selected.missing_data.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </section>
      ) : null}

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Category trends</h2>
        <p className="mt-2 text-sm text-slate-600">{trendsNote}</p>
        {trends.length === 0 ? (
          <p className="mt-2 text-slate-600">No categories yet.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {trends.map((trend) => (
              <li key={trend.category} className="rounded border p-3">
                {trend.category} - {trend.products} products, {trend.listings} listings, {trend.units_sold_30d}{" "}
                units sold in 30 days, {trend.units_sold_7d} in 7 days
                {trend.trend_momentum !== null ? `, momentum ${trend.trend_momentum}` : ""}
                {trend.median_price_minor !== null ? `, median price ${formatMoney(trend.median_price_minor)}` : ""}
                {trend.data_available ? "" : " - no data yet"}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
