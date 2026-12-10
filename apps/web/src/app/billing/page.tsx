"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  formatMinor,
  type Invoice,
  type Organization,
  type PaymentAttempt,
  type Plan,
  type SubscriptionInfo,
  type UsageMetrics,
} from "@/lib/api";

export default function BillingPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [subscription, setSubscription] = useState<SubscriptionInfo | null>(null);
  const [usage, setUsage] = useState<UsageMetrics | null>(null);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [attempts, setAttempts] = useState<PaymentAttempt[]>([]);
  const [selectedPlan, setSelectedPlan] = useState("growth");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    setPlans(await api.listPlans(orgId));
    setSubscription(await api.getSubscription(orgId));
    setUsage(await api.getUsage(orgId));
    setInvoices(await api.listInvoices(orgId));
    setAttempts(await api.listPaymentAttempts(orgId));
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
        setError(err instanceof Error ? err.message : "Could not load billing.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function refresh() {
    if (organizations.length === 0) return;
    await load(organizations[0].id);
  }

  async function run(action: () => Promise<SubscriptionInfo>, message: string) {
    try {
      setError("");
      const result = await action();
      setSubscription(result);
      setNotice(message);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Billing action failed.");
    }
  }

  async function generateInvoice() {
    if (organizations.length === 0) return;
    try {
      setError("");
      const invoice = await api.generateInvoice(organizations[0].id);
      setInvoices([invoice, ...invoices]);
      setNotice(`Invoice ${invoice.number} generated. Amount due: ${formatMinor(invoice.amount_due_minor, invoice.currency_code)}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate the invoice.");
    }
  }

  if (loading) return <p>Loading...</p>;

  const orgId = organizations.length > 0 ? organizations[0].id : "";

  return (
    <div>
      <h1 className="text-2xl font-bold">Billing</h1>
      <p className="mt-2 text-slate-600">
        Subscriptions run in Stripe test mode only. Plan prices are not set yet, so subscriptions
        record the plan and its limits, and invoices total zero until a price is set. No real
        charge is ever made from this page.
      </p>
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}

      <h2 className="mt-8 text-lg font-semibold">Plans</h2>
      {plans.length === 0 ? (
        <p className="mt-2 text-sm text-slate-600">No plans are configured.</p>
      ) : (
        <table className="mt-2 w-full text-sm">
          <thead>
            <tr className="text-left text-slate-500">
              <th className="py-1 pr-4">Plan</th>
              <th className="py-1 pr-4">Limits</th>
              <th className="py-1 pr-4">Price</th>
            </tr>
          </thead>
          <tbody>
            {plans.map((plan) => (
              <tr key={plan.id} className="border-t">
                <td className="py-2 pr-4 font-medium">{plan.name}</td>
                <td className="py-2 pr-4 text-slate-600">
                  {Object.entries(plan.limits)
                    .map(([key, value]) => `${key}: ${value === -1 ? "unlimited" : value}`)
                    .join(", ")}
                </td>
                <td className="py-2 pr-4 text-slate-600">
                  {plan.price_minor === null ? "Not set yet" : formatMinor(plan.price_minor, plan.currency_code || "USD")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2 className="mt-8 text-lg font-semibold">Current subscription</h2>
      {subscription ? (
        <div className="mt-2 text-sm">
          <p>
            Plan: <strong>{subscription.plan.name}</strong>
            {subscription.subscription ? ` (${subscription.subscription.status}, ${subscription.subscription.provider_mode})` : " (no subscription yet)"}
          </p>
          {subscription.subscription?.pending_plan ? (
            <p className="mt-1 text-slate-600">
              Downgrade to {subscription.subscription.pending_plan} scheduled for{" "}
              {subscription.subscription.pending_plan_effective_at}
            </p>
          ) : null}
          {subscription.note ? <p className="mt-1 text-slate-600">{subscription.note}</p> : null}
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <select
              className="rounded border px-2 py-1"
              value={selectedPlan}
              onChange={(event) => setSelectedPlan(event.target.value)}
            >
              {plans.map((plan) => (
                <option key={plan.id} value={plan.name}>
                  {plan.name}
                </option>
              ))}
            </select>
            <button
              className="rounded bg-brand-600 px-3 py-1 text-white"
              onClick={() =>
                run(
                  () => api.subscribe(orgId, selectedPlan),
                  `Subscribed to the ${selectedPlan} plan. No charge was made.`,
                )
              }
            >
              Subscribe
            </button>
            <button
              className="rounded border px-3 py-1"
              onClick={() =>
                run(() => api.changePlan(orgId, selectedPlan), `Plan change to ${selectedPlan} requested.`)
              }
            >
              Change plan
            </button>
            <button
              className="rounded border px-3 py-1"
              onClick={() => run(() => api.cancelSubscription(orgId, true), "Subscription will end at the period end.")}
            >
              Cancel at period end
            </button>
            <button
              className="rounded border px-3 py-1"
              onClick={() => run(() => api.cancelSubscription(orgId, false), "Subscription cancelled immediately.")}
            >
              Cancel now
            </button>
            <button
              className="rounded border px-3 py-1"
              onClick={() => run(() => api.reactivateSubscription(orgId), "Subscription reactivated.")}
            >
              Reactivate
            </button>
          </div>
        </div>
      ) : (
        <p className="mt-2 text-sm text-slate-600">Create an organization first.</p>
      )}

      <h2 className="mt-8 text-lg font-semibold">Usage this month</h2>
      {usage ? (
        <div className="mt-2 text-sm">
          <p className="text-slate-600">
            Plan: {usage.plan} | Period: {usage.period} | {usage.token_note}
          </p>
          <table className="mt-2 w-full">
            <thead>
              <tr className="text-left text-slate-500">
                <th className="py-1 pr-4">Metric</th>
                <th className="py-1 pr-4">Used</th>
                <th className="py-1 pr-4">Limit</th>
                <th className="py-1 pr-4">Status</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(usage.metrics).map(([metric, entry]) => (
                <tr key={metric} className="border-t">
                  <td className="py-2 pr-4 font-medium">{metric}</td>
                  <td className="py-2 pr-4">{entry.available ? entry.used : "Unavailable"}</td>
                  <td className="py-2 pr-4">{entry.unlimited ? "Unlimited" : entry.limit}</td>
                  <td className="py-2 pr-4">
                    {!entry.available ? entry.reason : entry.over ? "Over limit" : "Within limit"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <h2 className="mt-8 text-lg font-semibold">Billing history</h2>
      <button className="mt-2 rounded border px-3 py-1 text-sm" onClick={generateInvoice}>
        Generate invoice for this period
      </button>
      {invoices.length === 0 ? (
        <p className="mt-2 text-sm text-slate-600">No invoices yet.</p>
      ) : (
        <table className="mt-2 w-full text-sm">
          <thead>
            <tr className="text-left text-slate-500">
              <th className="py-1 pr-4">Invoice</th>
              <th className="py-1 pr-4">Status</th>
              <th className="py-1 pr-4">Amount due</th>
              <th className="py-1 pr-4">Paid</th>
              <th className="py-1 pr-4">Provider</th>
            </tr>
          </thead>
          <tbody>
            {invoices.map((invoice) => (
              <tr key={invoice.id} className="border-t">
                <td className="py-2 pr-4 font-medium">{invoice.number}</td>
                <td className="py-2 pr-4">{invoice.status}</td>
                <td className="py-2 pr-4">{formatMinor(invoice.amount_due_minor, invoice.currency_code)}</td>
                <td className="py-2 pr-4">{formatMinor(invoice.amount_paid_minor, invoice.currency_code)}</td>
                <td className="py-2 pr-4">{invoice.provider_mode}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2 className="mt-8 text-lg font-semibold">Payment attempts</h2>
      {attempts.length === 0 ? (
        <p className="mt-2 text-sm text-slate-600">No payment attempts yet.</p>
      ) : (
        <table className="mt-2 w-full text-sm">
          <thead>
            <tr className="text-left text-slate-500">
              <th className="py-1 pr-4">Status</th>
              <th className="py-1 pr-4">Amount</th>
              <th className="py-1 pr-4">Provider</th>
              <th className="py-1 pr-4">Failure</th>
              <th className="py-1 pr-4">When</th>
            </tr>
          </thead>
          <tbody>
            {attempts.map((attempt) => (
              <tr key={attempt.id} className="border-t">
                <td className="py-2 pr-4">{attempt.status}</td>
                <td className="py-2 pr-4">{formatMinor(attempt.amount_minor, attempt.currency_code)}</td>
                <td className="py-2 pr-4">{attempt.provider}</td>
                <td className="py-2 pr-4">{attempt.failure_message || "-"}</td>
                <td className="py-2 pr-4">{attempt.attempted_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
