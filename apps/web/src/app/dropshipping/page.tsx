"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Organization, type SupplierSwitchRequest } from "@/lib/api";

export default function DropshippingPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [overview, setOverview] = useState<Record<string, unknown>[]>([]);
  const [fulfillment, setFulfillment] = useState<Record<string, unknown> | null>(null);
  const [switches, setSwitches] = useState<SupplierSwitchRequest[]>([]);
  const [failureResult, setFailureResult] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) {
          setOverview(await api.getDropshippingOverview(orgs[0].id));
          setFulfillment(await api.getDropshippingFulfillment(orgs[0].id, 30));
          setSwitches(await api.listSupplierSwitchRequests(orgs[0].id));
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load dropshipping data.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function runFailureCheck() {
    if (organizations.length === 0) return;
    const result = await api.runSupplierFailureCheck(organizations[0].id);
    setFailureResult(`${result.count} supplier failure alert(s) raised.`);
    setOverview(await api.getDropshippingOverview(organizations[0].id));
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Dropshipping intelligence</h1>
      <p className="mt-2 text-slate-600">
        Stock, price, shipping time, and fulfillment risks for your mapped suppliers, from stored
        supplier history and CSV data only. There is no live supplier API: a supplier with no
        stored history reports unavailable, never a guessed signal. Supplier switching is
        approval-based: a request waits for a human, and only then does the stored mapping change.
        No adapter contacts a supplier.
      </p>
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}

      <div className="mt-4">
        <button className="rounded bg-brand-600 px-3 py-1 text-sm text-white" onClick={runFailureCheck}>
          Check supplier failures
        </button>
        {failureResult ? <span className="ml-2 text-sm text-slate-600">{failureResult}</span> : null}
      </div>

      <div className="mt-4 rounded border p-4">
        <h2 className="text-lg font-semibold">Fulfillment</h2>
        {fulfillment && fulfillment.available ? (
          <p className="mt-2 text-sm text-slate-600">
            Orders: {String(fulfillment.orders)}. Fulfilled: {String(fulfillment.fulfilled)}. Fulfillment
            rate: {String(fulfillment.fulfillment_rate)}. Average fulfillment time:{" "}
            {String(fulfillment.average_fulfillment_days ?? "unknown")} days. At risk:{" "}
            {String(fulfillment.at_risk_count)}.
          </p>
        ) : (
          <p className="mt-2 text-sm text-slate-600">
            Unavailable: {String(fulfillment?.reason ?? "No orders stored yet.")}
          </p>
        )}
      </div>

      <div className="mt-4 rounded border p-4">
        <h2 className="text-lg font-semibold">Mapped products ({overview.length})</h2>
        {overview.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600">No products have a supplier mapping yet.</p>
        ) : (
          <pre className="mt-2 overflow-auto whitespace-pre-wrap text-xs text-slate-600">
            {JSON.stringify(overview, null, 2)}
          </pre>
        )}
      </div>

      <div className="mt-4 rounded border p-4">
        <h2 className="text-lg font-semibold">Supplier switch requests ({switches.length})</h2>
        {switches.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600">
            No switch requests. Create one from a product&apos;s alternative suppliers; it waits for
            approval in the Approval Centre.
          </p>
        ) : (
          <ul className="mt-2 list-disc pl-5 text-sm text-slate-600">
            {switches.map((request) => (
              <li key={request.id}>
                {request.status}: {request.from_supplier_product_id ?? "no current supplier"} to{" "}
                {request.to_supplier_product_id} ({request.reason})
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
