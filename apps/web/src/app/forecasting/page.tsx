"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  type AdvancedAlert,
  type Forecast,
  type Organization,
  type Product,
} from "@/lib/api";

export default function ForecastingPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [productId, setProductId] = useState("");
  const [method, setMethod] = useState("moving_average");
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [inventoryForecast, setInventoryForecast] = useState<Forecast | null>(null);
  const [alerts, setAlerts] = useState<AdvancedAlert[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) {
          const listed = await api.listProducts(orgs[0].id);
          setProducts(listed.data);
          if (listed.data.length > 0) setProductId(listed.data[0].id);
          setAlerts(await api.listAdvancedAlerts(orgs[0].id, "open"));
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load forecasting data.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function runForecast() {
    if (organizations.length === 0 || !productId) return;
    const orgId = organizations[0].id;
    setForecast(await api.getDemandForecast(orgId, productId, method, 7));
    setInventoryForecast(await api.getInventoryForecast(orgId, productId));
  }

  async function runScan() {
    if (organizations.length === 0) return;
    await api.scanAdvancedAlerts(organizations[0].id, 30);
    setAlerts(await api.listAdvancedAlerts(organizations[0].id, "open"));
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Forecasting and advanced analytics</h1>
      <p className="mt-2 text-slate-600">
        Demand and inventory forecasts are transparent statistics, not machine learning: a moving
        average, a least squares trend, or a same-weekday value, computed from your stored orders.
        Every forecast shows its method, its inputs, and its confidence interval. With too little
        stored history, the forecast says so instead of inventing a number.
      </p>
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}

      <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
        <label className="flex items-center gap-1">
          Product
          <select className="rounded border px-2 py-1" value={productId} onChange={(e) => setProductId(e.target.value)}>
            {products.map((product) => (
              <option key={product.id} value={product.id}>
                {product.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-1">
          Method
          <select className="rounded border px-2 py-1" value={method} onChange={(e) => setMethod(e.target.value)}>
            <option value="moving_average">Moving average</option>
            <option value="linear_trend">Linear trend</option>
            <option value="seasonal_naive">Seasonal naive</option>
          </select>
        </label>
        <button className="rounded bg-brand-600 px-3 py-1 text-white" onClick={runForecast}>
          Forecast
        </button>
        <button className="rounded border px-3 py-1" onClick={runScan}>
          Scan for alerts
        </button>
      </div>

      {forecast ? (
        <div className="mt-4 rounded border p-4">
          <h2 className="text-lg font-semibold">Demand forecast (next 7 days)</h2>
          {forecast.status === "available" ? (
            <p className="mt-2 text-sm text-slate-600">
              Method: {forecast.method}. Forecast: {forecast.forecast_value} units. Interval:{" "}
              {forecast.lower_bound} to {forecast.upper_bound} units. Confidence: {forecast.confidence}.
            </p>
          ) : (
            <p className="mt-2 text-sm text-slate-600">Unavailable: {forecast.reason}</p>
          )}
          <pre className="mt-2 overflow-auto whitespace-pre-wrap text-xs text-slate-600">
            {JSON.stringify(forecast.inputs, null, 2)}
          </pre>
        </div>
      ) : null}

      {inventoryForecast ? (
        <div className="mt-4 rounded border p-4">
          <h2 className="text-lg font-semibold">Inventory forecast</h2>
          {inventoryForecast.status === "available" ? (
            <p className="mt-2 text-sm text-slate-600">
              Days of inventory: {inventoryForecast.forecast_value}. Reorder by:{" "}
              {String(inventoryForecast.inputs.reorder_by_date ?? "unknown")}. Stockout date:{" "}
              {String(inventoryForecast.inputs.stockout_date ?? "unknown")}.
            </p>
          ) : (
            <p className="mt-2 text-sm text-slate-600">Unavailable: {inventoryForecast.reason}</p>
          )}
        </div>
      ) : null}

      <div className="mt-4 rounded border p-4">
        <h2 className="text-lg font-semibold">Open alerts ({alerts.length})</h2>
        {alerts.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600">No open alerts. Run a scan to check stored data.</p>
        ) : (
          <ul className="mt-2 list-disc pl-5 text-sm text-slate-600">
            {alerts.map((alert) => (
              <li key={alert.id}>
                [{alert.severity}] {alert.title} ({alert.kind})
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
