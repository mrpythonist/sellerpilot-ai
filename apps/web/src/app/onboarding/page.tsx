"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type OnboardingProgress, type Organization, type PublicPlan } from "@/lib/api";

const STEP_LABELS: Record<string, string> = {
  account: "Account",
  organization: "Organization",
  store: "Store",
  plan: "Plan",
  first_agent_run: "First agent run",
};

export default function OnboardingPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [progress, setProgress] = useState<OnboardingProgress | null>(null);
  const [plans, setPlans] = useState<PublicPlan[]>([]);
  const [selectedPlan, setSelectedPlan] = useState("growth");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    setProgress(await api.getOnboarding(orgId));
    setPlans((await api.listPublicPlans()).plans);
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
        setError(err instanceof Error ? err.message : "Could not load onboarding.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function advance(step: string, planName?: string) {
    if (organizations.length === 0) return;
    setError("");
    setNotice("");
    try {
      const updated = await api.advanceOnboarding(organizations[0].id, step, planName);
      setProgress(updated);
      setNotice("Progress updated from your stored records.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update onboarding.");
    }
  }

  if (loading) return <p>Loading onboarding...</p>;
  if (error && !progress) return <p className="text-red-600">{error}</p>;
  if (organizations.length === 0) {
    return (
      <div>
        <h1 className="text-3xl font-bold">Onboarding</h1>
        <p className="mt-4 max-w-2xl text-slate-600">
          Create an organization first. Onboarding starts with your account and organization.
        </p>
        <a href="/dashboard" className="mt-4 inline-block text-brand-600 underline">Go to the dashboard</a>
      </div>
    );
  }

  return (
    <div>
      <h1 className="text-3xl font-bold">Onboarding</h1>
      <p className="mt-4 max-w-2xl text-slate-600">
        Five steps: account, organization, store, plan, first agent run. A step completes only
        when the stored record behind it exists. Real marketplace connections are unavailable
        today; a store step completes with a stub or test store, and the page says so.
      </p>
      {error && <p className="mt-4 text-red-600">{error}</p>}
      {notice && <p className="mt-4 text-green-700">{notice}</p>}
      {progress && (
        <div className="mt-6 max-w-2xl">
          <p className="text-slate-600">Current step: {STEP_LABELS[progress.current_step] || progress.current_step}</p>
          <ul className="mt-4 space-y-3">
            {progress.steps.map((step) => (
              <li key={step.name} className="rounded border p-4">
                <p className="font-semibold">
                  {STEP_LABELS[step.name] || step.name} - {step.status}
                </p>
                <p className="mt-1 text-slate-600">{step.detail}</p>
                {step.name === "plan" && step.status === "pending" && (
                  <div className="mt-3 flex gap-2">
                    <select
                      className="rounded border px-2 py-1"
                      value={selectedPlan}
                      onChange={(e) => setSelectedPlan(e.target.value)}
                    >
                      {plans.map((plan) => (
                        <option key={plan.id} value={plan.name}>{plan.name}</option>
                      ))}
                    </select>
                    <button
                      className="rounded bg-brand-600 px-3 py-1 text-white"
                      onClick={() => advance("plan", selectedPlan)}
                    >
                      Choose plan
                    </button>
                  </div>
                )}
                {step.name === "store" && step.status === "pending" && (
                  <a href="/stores" className="mt-2 inline-block text-brand-600 underline">Add a store</a>
                )}
                {step.name === "first_agent_run" && step.status === "pending" && (
                  <a href="/agents" className="mt-2 inline-block text-brand-600 underline">Run an agent</a>
                )}
              </li>
            ))}
          </ul>
          {progress.completed_at && (
            <p className="mt-4 text-green-700">Onboarding completed {new Date(progress.completed_at).toLocaleString()}.</p>
          )}
        </div>
      )}
    </div>
  );
}
