"use client";

import { useEffect, useState } from "react";
import { api, type PublicPlan } from "@/lib/api";

const LIMIT_LABELS: Record<string, string> = {
  stores: "Stores",
  agent_executions_per_month: "Agent executions per month",
  products_monitored: "Products monitored",
  orders_processed_per_month: "Orders processed per month",
  ai_tokens_per_month: "AI tokens per month",
  workflow_executions_per_month: "Workflow executions per month",
  storage_mb: "Storage (MB)",
};

function formatLimit(key: string, value: number): string {
  if (value === -1) return "Unlimited";
  return value.toLocaleString();
}

export default function PricingPage() {
  const [plans, setPlans] = useState<PublicPlan[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listPublicPlans()
      .then((data) => {
        setPlans(data.plans);
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load plans.");
        setLoading(false);
      });
  }, []);

  if (loading) return <p>Loading plans...</p>;
  if (error) return <p className="text-red-600">{error}</p>;

  return (
    <div>
      <h1 className="text-3xl font-bold">Pricing</h1>
      <p className="mt-4 max-w-2xl text-slate-600">
        Four plans, each defined by its limits. Prices are not set yet and will be announced
        before any charge is made. No plan is charged today, and invoices total zero until a
        price exists.
      </p>
      <div className="mt-8 grid gap-6 md:grid-cols-2">
        {plans.map((plan) => (
          <div key={plan.id} className="rounded border p-6">
            <h2 className="text-xl font-semibold capitalize">{plan.name}</h2>
            <p className="mt-2 text-slate-600">{plan.description}</p>
            <p className="mt-4 text-2xl font-bold">Price not set yet</p>
            <p className="text-sm text-slate-500">{plan.price_note}</p>
            <ul className="mt-4 space-y-1 text-slate-600">
              {Object.entries(plan.limits).map(([key, value]) => (
                <li key={key}>
                  {LIMIT_LABELS[key] || key}: {formatLimit(key, value)}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <p className="mt-8 max-w-2xl text-slate-600">
        Limits are configurable and enforced in the product: creating a store, product, agent run,
        or workflow beyond the plan limit is refused with a clear error. See the{" "}
        <a className="text-brand-600 underline" href="/demo">demo environment</a> or{" "}
        <a className="text-brand-600 underline" href="/register">create an account</a> to try the
        platform.
      </p>
    </div>
  );
}
