"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  type InventoryAlert,
  type InventoryDashboard,
  type Organization,
  type ReorderRecommendation,
} from "@/lib/api";

export default function InventoryPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [dashboard, setDashboard] = useState<InventoryDashboard | null>(null);
  const [alerts, setAlerts] = useState<InventoryAlert[]>([]);
  const [recommendations, setRecommendations] = useState<ReorderRecommendation[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    setDashboard(await api.inventoryDashboard(orgId));
    setAlerts(await api.listInventoryAlerts(orgId));
    setRecommendations(await api.listReorderRecommendations(orgId));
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
        setError(err instanceof Error ? err.message : "Could not load inventory.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function recompute() {
    if (organizations.length === 0) return;
    try {
      const result = await api.recomputeInventory(organizations[0].id);
      setNotice(
        `Recomputed: ${result.alerts_created} alerts created, ${result.alerts_resolved} resolved, ${result.recommendations_created} reorder recommendations created.`,
      );
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Recompute failed.");
    }
  }

  async function requestReorders() {
    if (organizations.length === 0) return;
    try {
      const result = await api.requestReorderRecommendations(organizations[0].id);
      setNotice(`Reorder recommendations refreshed: ${result.recommendations_created} created.`);
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reorder refresh failed.");
    }
  }

  async function resolveAlert(alertId: string) {
    if (organizations.length === 0) return;
    try {
      await api.resolveInventoryAlert(organizations[0].id, alertId);
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resolve the alert.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Inventory</h1>
      <p className="mt-2 text-slate-600">
        Stock levels come from synced store data and CSV imports. Velocity is computed from orders in the last 30
        days; with no orders, velocity and days of inventory are unavailable, never invented.
      </p>
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      <div className="mt-4 flex flex-wrap gap-2">
        <button className="rounded bg-brand-600 px-4 py-2 text-white" onClick={recompute}>
          Recompute alerts
        </button>
        <button className="rounded bg-brand-600 px-4 py-2 text-white" onClick={requestReorders}>
          Refresh reorder recommendations
        </button>
      </div>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Stock levels</h2>
        {dashboard && dashboard.totals ? (
          <p className="mt-2 text-sm text-slate-600">
            {dashboard.totals.products} products tracked - {dashboard.totals.units_on_hand} units on hand,{" "}
            {dashboard.totals.units_available} available, {dashboard.totals.stockouts} stockouts,{" "}
            {dashboard.totals.overstocked} overstocked.
          </p>
        ) : null}
        {dashboard && dashboard.levels.length === 0 ? (
          <p className="mt-2 text-slate-600">No inventory levels yet. Sync a store or import an inventory CSV.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {(dashboard?.levels || []).map((level) => (
              <li key={`${level.store_id}-${level.product_id}`} className="rounded border p-3">
                <a className="font-semibold text-brand-600 underline" href={`/products/${level.product_id}`}>
                  {level.product_name || "Unnamed product"}
                </a>
                {level.product_sku ? ` - SKU ${level.product_sku}` : ""} - on hand {level.quantity_on_hand},
                available {level.quantity_available}, reserved {level.quantity_reserved} - velocity{" "}
                {level.velocity_per_day === null ? "unavailable" : `${level.velocity_per_day}/day`} - days of
                inventory {level.days_of_inventory === null ? "unavailable" : level.days_of_inventory}
                {level.recommended_quantity > 0 ? ` - reorder ${level.recommended_quantity} units` : ""}
                {level.alerts.length > 0 ? ` - ${level.alerts.join(", ")}` : ""}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Alerts ({alerts.length})</h2>
        {alerts.length === 0 ? (
          <p className="mt-2 text-slate-600">No alerts.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {alerts.map((alert) => (
              <li key={alert.id} className="rounded border p-3">
                {alert.alert_type} ({alert.severity}) - {alert.detail} - {alert.status} -{" "}
                {new Date(alert.created_at).toLocaleString()}
                {alert.status === "open" ? (
                  <button
                    className="ml-3 rounded bg-brand-600 px-3 py-1 text-white"
                    onClick={() => resolveAlert(alert.id)}
                  >
                    Resolve
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Reorder recommendations ({recommendations.length})</h2>
        {recommendations.length === 0 ? (
          <p className="mt-2 text-slate-600">
            No reorder recommendations. Recommendations need a known sales velocity from orders in the last 30 days.
          </p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {recommendations.map((recommendation) => (
              <li key={recommendation.id} className="rounded border p-3">
                <a className="font-semibold text-brand-600 underline" href={`/products/${recommendation.product_id}`}>
                  Product {recommendation.product_id.slice(0, 8)}
                </a>{" "}
                - reorder {recommendation.recommended_quantity} units - velocity{" "}
                {recommendation.velocity_per_day === null ? "unavailable" : `${recommendation.velocity_per_day}/day`}{" "}
                - days of inventory{" "}
                {recommendation.days_of_inventory === null ? "unavailable" : recommendation.days_of_inventory} -
                lead time {recommendation.lead_time_days} days, safety {recommendation.safety_days} days -{" "}
                {recommendation.reason} - {recommendation.status}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
