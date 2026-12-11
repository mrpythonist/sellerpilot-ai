"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Organization, type Store } from "@/lib/api";

export default function DashboardPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [error, setError] = useState("");
  const [orgName, setOrgName] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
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
        setError(err instanceof Error ? err.message : "Could not load the dashboard.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
  }, [router]);

  async function createOrg(event: React.FormEvent) {
    event.preventDefault();
    try {
      const org = await api.createOrganization(orgName);
      setOrganizations([...organizations, org]);
      setOrgName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the organization.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Dashboard</h1>
      <p className="mt-2 text-slate-600">
        This dashboard shows only real stored data. With no stores connected, the counts are zero.
        Product research, profit, and inventory intelligence work from stored data only.
      </p>
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      <p className="mt-4 text-sm">
        <a className="mr-4 text-brand-600 underline" href="/stores">
          Manage connected stores
        </a>
        <a className="mr-4 text-brand-600 underline" href="/suppliers">
          Manage suppliers
        </a>
        <a className="mr-4 text-brand-600 underline" href="/products">
          Products
        </a>
        <a className="mr-4 text-brand-600 underline" href="/research">
          Product research
        </a>
        <a className="mr-4 text-brand-600 underline" href="/profit">
          Profit intelligence
        </a>
        <a className="mr-4 text-brand-600 underline" href="/inventory">
          Inventory
        </a>
        <a className="mr-4 text-brand-600 underline" href="/agents">
          AI agents
        </a>
        <a className="mr-4 text-brand-600 underline" href="/automations">
          Automations
        </a>
        <a className="mr-4 text-brand-600 underline" href="/forecasting">
          Forecasting
        </a>
        <a className="mr-4 text-brand-600 underline" href="/dropshipping">
          Dropshipping
        </a>
        <a className="mr-4 text-brand-600 underline" href="/purchase-orders">
          Purchase orders
        </a>
        <a className="mr-4 text-brand-600 underline" href="/approvals">
          Approval Centre
        </a>
        <a className="mr-4 text-brand-600 underline" href="/enterprise">
          Enterprise
        </a>
        <a className="mr-4 text-brand-600 underline" href="/readiness">
          Production readiness
        </a>
        <a className="mr-4 text-brand-600 underline" href="/onboarding">
          Onboarding
        </a>
        <a className="mr-4 text-brand-600 underline" href="/support">
          Support
        </a>
        <a className="text-brand-600 underline" href="/help">
          Help
        </a>
      </p>
      <section className="mt-6">
        <h2 className="text-lg font-semibold">Organizations ({organizations.length})</h2>
        <ul className="mt-2 list-disc pl-5">
          {organizations.map((org) => (
            <li key={org.id}>
              {org.name} ({org.role})
            </li>
          ))}
        </ul>
        <form onSubmit={createOrg} className="mt-4 flex gap-2">
          <input className="rounded border px-3 py-2" placeholder="New organization name" value={orgName} onChange={(e) => setOrgName(e.target.value)} required />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Create organization</button>
        </form>
      </section>
      <section className="mt-6">
        <h2 className="text-lg font-semibold">Stores ({stores.length})</h2>
        {stores.length === 0 ? <p className="mt-2 text-slate-600">No stores connected yet.</p> : null}
        <ul className="mt-2 list-disc pl-5">
          {stores.map((store) => (
            <li key={store.id}>
              {store.name} ({store.provider}, {store.status})
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
