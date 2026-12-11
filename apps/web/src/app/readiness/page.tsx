"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Organization, type Readiness } from "@/lib/api";

export default function ReadinessPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) setReadiness(await api.getReadiness(orgs[0].id));
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load readiness data.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function storeReview() {
    if (organizations.length === 0) return;
    await api.storeReadinessReview(organizations[0].id);
    setReadiness(await api.getReadiness(organizations[0].id));
  }

  if (loading) return <main className="p-8">Loading production readiness...</main>;

  return (
    <main className="p-8">
      <h1 className="text-2xl font-bold">Production readiness</h1>
      {error && <p className="mt-4 text-red-600">{error}</p>}
      {organizations.length === 0 && (
        <p className="mt-4">No organization yet. Create one from the dashboard first.</p>
      )}
      {readiness && (
        <div className="mt-4 space-y-6">
          <section>
            <p className="text-lg">
              Verdict: <strong>{readiness.verdict_text}</strong>
            </p>
            <p className="mt-2 text-sm text-gray-700">{readiness.reason}</p>
            <p className="mt-2 text-sm">
              Open conditions: {readiness.open_count}. Closed checks:{" "}
              {readiness.closed_count}.
            </p>
            <p className="mt-1 text-sm">
              Production monitoring operational:{" "}
              {readiness.monitoring_operational ? "yes" : "no"}. {readiness.monitoring_note}
            </p>
            <button className="mt-3 border px-3 py-1" onClick={storeReview}>
              Store this review
            </button>
            {readiness.latest_stored_review && (
              <p className="mt-2 text-sm text-gray-600">
                Latest stored review: {readiness.latest_stored_review.verdict} at{" "}
                {readiness.latest_stored_review.created_at}.
              </p>
            )}
          </section>
          <section>
            <h2 className="text-lg font-semibold">Open GO conditions</h2>
            <ul className="mt-2 list-disc pl-6">
              {readiness.open_conditions.map((condition) => (
                <li key={condition.id}>
                  <strong>{condition.id}</strong>: {condition.description} (owner:{" "}
                  {condition.owner ?? "Aqib"})
                </li>
              ))}
            </ul>
          </section>
          <section>
            <h2 className="text-lg font-semibold">Closed checks</h2>
            <ul className="mt-2 list-disc pl-6">
              {readiness.closed_conditions.map((condition) => (
                <li key={condition.id}>
                  <strong>{condition.id}</strong>: {condition.description}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-sm text-gray-600">
              Closed checks are code, tests, and local verification only. None of them
              is a penetration test, and none of them makes the platform production
              ready.
            </p>
          </section>
        </div>
      )}
    </main>
  );
}
