"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Organization } from "@/lib/api";

type AuditEntry = {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string;
  result: string;
  user_id: string | null;
  ip_address: string | null;
  created_at: string;
};

function asString(value: unknown): string {
  if (typeof value === "string") return value;
  if (value === null || value === undefined) return "";
  return String(value);
}

export default function AuditReportPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [byAction, setByAction] = useState<Record<string, number>>({});
  const [total, setTotal] = useState<number | null>(null);
  const [days, setDays] = useState("30");
  const [actionFilter, setActionFilter] = useState("");
  const [resultFilter, setResultFilter] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string, daysValue: number, action: string, result: string) {
    const report = await api.getAuditReport(orgId, daysValue, {
      action: action.trim() || undefined,
      result: result.trim() || undefined,
    });
    setTotal(report.total_returned);
    setByAction(report.by_action);
    setEntries(
      report.entries.map((entry) => ({
        id: asString(entry.id),
        action: asString(entry.action),
        resource_type: asString(entry.resource_type),
        resource_id: asString(entry.resource_id),
        result: asString(entry.result),
        user_id: typeof entry.user_id === "string" ? entry.user_id : null,
        ip_address: typeof entry.ip_address === "string" ? entry.ip_address : null,
        created_at: asString(entry.created_at),
      })),
    );
  }

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) await load(orgs[0].id, 30, "", "");
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load the audit report.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function applyFilters() {
    if (organizations.length === 0) return;
    setError("");
    try {
      const parsedDays = Number.parseInt(days, 10);
      await load(
        organizations[0].id,
        Number.isNaN(parsedDays) ? 30 : parsedDays,
        actionFilter,
        resultFilter,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the audit report.");
    }
  }

  async function exportCsv() {
    if (organizations.length === 0) return;
    setError("");
    try {
      const parsedDays = Number.parseInt(days, 10);
      const csv = await api.exportAuditCsv(
        organizations[0].id,
        Number.isNaN(parsedDays) ? 30 : parsedDays,
      );
      const blob = new Blob([csv], { type: "text/csv" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "audit-report.csv";
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not export the audit report.");
    }
  }

  if (loading) return <main className="p-8">Loading audit report...</main>;

  return (
    <main className="p-8">
      <h1 className="text-2xl font-bold">Audit report</h1>
      <p className="mt-2 text-sm text-gray-600">
        Stored audit log entries for the first organization. Filter by action or
        result, or export the same range as CSV. Export needs an admin role. All
        entries come from stored data; an empty report means nothing was recorded
        in that range.
      </p>
      {error && <p className="mt-4 text-red-600">{error}</p>}
      {organizations.length === 0 && (
        <p className="mt-4">No organization yet. Create one from the dashboard first.</p>
      )}
      {organizations.length > 0 && (
        <div className="mt-6 space-y-8">
          <section className="flex flex-wrap items-end gap-2">
            <label className="block">
              <span className="text-sm text-gray-600">Days</span>
              <input
                className="mt-1 w-24 border px-2 py-1"
                value={days}
                onChange={(event) => setDays(event.target.value)}
              />
            </label>
            <label className="block">
              <span className="text-sm text-gray-600">Action</span>
              <input
                className="mt-1 w-64 border px-2 py-1"
                placeholder="e.g. organization_settings_updated"
                value={actionFilter}
                onChange={(event) => setActionFilter(event.target.value)}
              />
            </label>
            <label className="block">
              <span className="text-sm text-gray-600">Result</span>
              <input
                className="mt-1 w-32 border px-2 py-1"
                placeholder="success"
                value={resultFilter}
                onChange={(event) => setResultFilter(event.target.value)}
              />
            </label>
            <button className="border px-3 py-1" onClick={applyFilters}>
              Apply filters
            </button>
            <button className="border px-3 py-1" onClick={exportCsv}>
              Export CSV
            </button>
          </section>
          <section>
            <h2 className="text-lg font-semibold">Summary</h2>
            <p className="mt-1 text-sm">
              Entries returned: {total === null ? "unknown" : total}.
            </p>
            {Object.keys(byAction).length === 0 && (
              <p className="mt-1 text-sm text-gray-600">No actions recorded in this range.</p>
            )}
            <ul className="mt-2 list-disc pl-6">
              {Object.entries(byAction).map(([action, count]) => (
                <li key={action}>
                  {action}: {count}
                </li>
              ))}
            </ul>
          </section>
          <section>
            <h2 className="text-lg font-semibold">Entries</h2>
            {entries.length === 0 && (
              <p className="mt-2 text-sm text-gray-600">No audit entries match these filters.</p>
            )}
            {entries.length > 0 && (
              <div className="mt-2 overflow-x-auto">
                <table className="border-collapse border text-sm">
                  <thead>
                    <tr>
                      <th className="border px-2 py-1 text-left">When</th>
                      <th className="border px-2 py-1 text-left">Action</th>
                      <th className="border px-2 py-1 text-left">Resource</th>
                      <th className="border px-2 py-1 text-left">Result</th>
                      <th className="border px-2 py-1 text-left">User</th>
                      <th className="border px-2 py-1 text-left">IP</th>
                    </tr>
                  </thead>
                  <tbody>
                    {entries.map((entry) => (
                      <tr key={entry.id}>
                        <td className="border px-2 py-1">{entry.created_at}</td>
                        <td className="border px-2 py-1">{entry.action}</td>
                        <td className="border px-2 py-1">
                          {entry.resource_type}
                          {entry.resource_id ? ` (${entry.resource_id})` : ""}
                        </td>
                        <td className="border px-2 py-1">{entry.result}</td>
                        <td className="border px-2 py-1">{entry.user_id ?? "—"}</td>
                        <td className="border px-2 py-1">{entry.ip_address ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}
    </main>
  );
}
