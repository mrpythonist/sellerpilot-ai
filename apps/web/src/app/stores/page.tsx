"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Organization, type Store, type StoreDiagnostics, type SyncRun } from "@/lib/api";

export default function StoresPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [diagnostics, setDiagnostics] = useState<Record<string, StoreDiagnostics>>({});
  const [syncRuns, setSyncRuns] = useState<Record<string, SyncRun[]>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [provider, setProvider] = useState("shopify");
  const [providerStoreId, setProviderStoreId] = useState("");
  const [storeName, setStoreName] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const connected = params.get("connected");
    const paramError = params.get("error");
    if (connected) setNotice("Store connected. Run a sync to pull its products, listings, inventory, and orders.");
    if (paramError) setError(`Connection failed: ${paramError}.`);
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) {
          setStores(await api.listStores(orgs[0].id));
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load stores.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
  }, [router]);

  async function refresh(orgId: string) {
    setStores(await api.listStores(orgId));
  }

  async function createStore(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    try {
      const store = await api.createStore(organizations[0].id, provider, providerStoreId, storeName || providerStoreId);
      setStores([...stores, store]);
      setProviderStoreId("");
      setStoreName("");
      setNotice("Store record created. It is disconnected until you connect it through OAuth.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the store.");
    }
  }

  async function connect(store: Store) {
    if (organizations.length === 0) return;
    try {
      const result = await api.connectStore(organizations[0].id, store.provider, store.id);
      window.location.href = result.authorization_url;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the connection.");
    }
  }

  async function sync(store: Store) {
    if (organizations.length === 0) return;
    try {
      await api.syncStore(organizations[0].id, store.id, "full");
      setNotice("Sync queued. Refresh the sync runs below to see its result.");
      const runs = await api.listSyncRuns(organizations[0].id, store.id);
      setSyncRuns({ ...syncRuns, [store.id]: runs });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the sync.");
    }
  }

  async function loadDiagnostics(store: Store) {
    if (organizations.length === 0) return;
    try {
      const data = await api.getDiagnostics(organizations[0].id, store.id);
      setDiagnostics({ ...diagnostics, [store.id]: data });
      const runs = await api.listSyncRuns(organizations[0].id, store.id);
      setSyncRuns({ ...syncRuns, [store.id]: runs });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load diagnostics.");
    }
  }

  async function disconnect(store: Store) {
    if (organizations.length === 0) return;
    try {
      await api.disconnectStore(organizations[0].id, store.id);
      setNotice("Store disconnected. Its stored tokens were deleted.");
      await refresh(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not disconnect the store.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Connected stores</h1>
      <p className="mt-2 text-slate-600">
        This page shows only real stored data. Live marketplace connections are not verified yet: no real test
        account is connected, so a connection will fail until the OAuth app is configured and a real account is
        used. See the capability list on each store for what is verified and what is not.
      </p>
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      <section className="mt-6">
        <h2 className="text-lg font-semibold">Add a store record</h2>
        <form onSubmit={createStore} className="mt-2 flex flex-wrap gap-2">
          <select className="rounded border px-3 py-2" value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="shopify">Shopify</option>
            <option value="ebay">eBay</option>
            <option value="amazon">Amazon</option>
            <option value="supplier_csv">Supplier (CSV)</option>
          </select>
          <input
            className="rounded border px-3 py-2"
            placeholder="Shop domain, seller id, or supplier name"
            value={providerStoreId}
            onChange={(e) => setProviderStoreId(e.target.value)}
            required
          />
          <input
            className="rounded border px-3 py-2"
            placeholder="Display name (optional)"
            value={storeName}
            onChange={(e) => setStoreName(e.target.value)}
          />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Add store</button>
        </form>
      </section>
      <section className="mt-6">
        <h2 className="text-lg font-semibold">Stores ({stores.length})</h2>
        {stores.length === 0 ? <p className="mt-2 text-slate-600">No stores yet.</p> : null}
        <ul className="mt-2 space-y-4">
          {stores.map((store) => (
            <li key={store.id} className="rounded border p-4">
              <p className="font-semibold">
                {store.name} ({store.provider}, {store.status})
              </p>
              <p className="text-sm text-slate-600">
                Last synced: {store.last_synced_at ? new Date(store.last_synced_at).toLocaleString() : "never"}
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                {store.provider !== "supplier_csv" ? (
                  <button className="rounded border px-3 py-1" onClick={() => connect(store)}>
                    Connect
                  </button>
                ) : null}
                <button className="rounded border px-3 py-1" onClick={() => sync(store)}>
                  Sync now
                </button>
                <button className="rounded border px-3 py-1" onClick={() => loadDiagnostics(store)}>
                  Diagnostics
                </button>
                <button className="rounded border px-3 py-1" onClick={() => disconnect(store)}>
                  Disconnect
                </button>
              </div>
              {diagnostics[store.id] ? (
                <div className="mt-3 text-sm">
                  <p>
                    Connected: {diagnostics[store.id].connected ? "yes" : "no"} | Credentials stored:{" "}
                    {diagnostics[store.id].has_credentials ? "yes" : "no"} | Last sync:{" "}
                    {diagnostics[store.id].last_sync.status || "none"} (
                    {diagnostics[store.id].last_sync.records_processed} records)
                  </p>
                  {diagnostics[store.id].last_error ? (
                    <p className="text-red-600">Last error: {diagnostics[store.id].last_error}</p>
                  ) : null}
                  <p>
                    Rate limited calls in the last 24 hours: {diagnostics[store.id].rate_limit.events_last_24h} |
                    Failed calls today: {diagnostics[store.id].rate_limit.failed_calls_today}
                  </p>
                  <ul className="mt-2 list-disc pl-5">
                    {diagnostics[store.id].capabilities.map((cap) => (
                      <li key={cap.operation}>
                        {cap.operation}: {cap.support_status}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {syncRuns[store.id] && syncRuns[store.id].length > 0 ? (
                <ul className="mt-3 list-disc pl-5 text-sm">
                  {syncRuns[store.id].slice(0, 5).map((run) => (
                    <li key={run.id}>
                      {run.sync_type} - {run.status} - {run.records_processed} processed, {run.records_created}{" "}
                      created, {run.records_updated} updated, {run.records_failed} failed
                      {run.error_message ? ` - ${run.error_message}` : ""}
                    </li>
                  ))}
                </ul>
              ) : null}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
