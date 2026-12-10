"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Organization, type PurchaseOrder } from "@/lib/api";

export default function PurchaseOrdersPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    setOrders(await api.listPurchaseOrders(orgId));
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
        setError(err instanceof Error ? err.message : "Could not load purchase orders.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function act(order: PurchaseOrder, action: "submit" | "receive" | "cancel") {
    if (organizations.length === 0) return;
    try {
      if (action === "submit") {
        const result = await api.submitPurchaseOrder(organizations[0].id, order.id);
        setNotice(`Purchase order submitted for approval. Decision confidence ${(result.decision.confidence * 100).toFixed(0)}%.`);
      } else if (action === "receive") {
        await api.receivePurchaseOrder(organizations[0].id, order.id);
        setNotice("Purchase order marked received. Stock levels were updated.");
      } else {
        await api.cancelPurchaseOrder(organizations[0].id, order.id);
        setNotice("Purchase order cancelled.");
      }
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the purchase order.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Purchase Orders</h1>
      <p className="mt-2 text-slate-600">
        Purchase orders are prepared by the Inventory Intelligence Agent from stored stock levels, sales velocity, and
        supplier prices. A draft waits for approval in the Approval Centre. An ordered purchase order is a record
        inside SellerPilot: the supplier is not contacted by any adapter, so the seller sends the order outside the
        system and marks it received when the goods arrive.
      </p>
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      <p className="mt-4 text-sm">
        <a className="mr-4 text-brand-600 underline" href="/automations">
          Automations
        </a>
        <a className="mr-4 text-brand-600 underline" href="/approvals">
          Approval Centre
        </a>
        <a className="text-brand-600 underline" href="/inventory">
          Inventory
        </a>
      </p>

      {orders.length === 0 ? (
        <p className="mt-6 text-slate-600">No purchase orders yet. A low stock level starts an inventory reorder workflow, which prepares one.</p>
      ) : (
        <ul className="mt-6 space-y-2 text-sm">
          {orders.map((order) => (
            <li key={order.id} className="rounded border p-3">
              <p className="font-semibold">
                {order.supplier_name || order.supplier_id} - {order.total_minor} {order.currency_code} - {order.status}
              </p>
              <p className="mt-1">Created {order.created_at}</p>
              {order.notes ? <p className="mt-1">{order.notes}</p> : null}
              <ul className="mt-2 space-y-1">
                {order.items.map((item) => (
                  <li key={item.id}>
                    {item.quantity} units at {item.unit_cost_minor} minor units each - total {item.total_minor}
                  </li>
                ))}
              </ul>
              <div className="mt-2 flex gap-2">
                {order.status === "draft" ? (
                  <button className="rounded bg-brand-600 px-4 py-2 text-white" onClick={() => act(order, "submit")}>
                    Submit for approval
                  </button>
                ) : null}
                {order.status === "ordered" ? (
                  <button className="rounded bg-brand-600 px-4 py-2 text-white" onClick={() => act(order, "receive")}>
                    Mark received
                  </button>
                ) : null}
                {order.status === "draft" || order.status === "pending_approval" ? (
                  <button className="rounded border px-4 py-2" onClick={() => act(order, "cancel")}>
                    Cancel
                  </button>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
