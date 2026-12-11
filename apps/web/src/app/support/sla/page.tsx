"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  type Organization,
  type SlaBreach,
  type SlaPolicy,
  type SupportRequest,
} from "@/lib/api";

const CATEGORIES = [
  "billing",
  "account",
  "store_connection",
  "agents",
  "bug",
  "feature",
  "refund",
  "dispute",
  "legal",
  "other",
];

export default function SupportSlaPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [policies, setPolicies] = useState<SlaPolicy[]>([]);
  const [breaches, setBreaches] = useState<SlaBreach[]>([]);
  const [requests, setRequests] = useState<SupportRequest[]>([]);
  const [category, setCategory] = useState("bug");
  const [firstResponse, setFirstResponse] = useState("60");
  const [resolution, setResolution] = useState("1440");
  const [assignRequestId, setAssignRequestId] = useState("");
  const [assigneeUserId, setAssigneeUserId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    setPolicies(await api.listSlaPolicies(orgId));
    setBreaches(await api.getSlaBreaches(orgId));
    setRequests(await api.listSupportRequests(orgId));
  }

  useEffect(() => {
    api
      .listOrganizations()
      .then(async (orgs) => {
        setOrganizations(orgs);
        if (orgs.length > 0) await load(orgs[0].id);
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Could not load SLA data.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function savePolicy() {
    if (organizations.length === 0) return;
    setError("");
    setNotice("");
    try {
      const first = Number.parseInt(firstResponse, 10);
      const resolve = Number.parseInt(resolution, 10);
      if (Number.isNaN(first) || Number.isNaN(resolve) || first < 1 || resolve < 1) {
        setError("Response and resolution targets must be whole minutes of at least 1.");
        return;
      }
      await api.upsertSlaPolicy(organizations[0].id, category, first, resolve);
      await load(organizations[0].id);
      setNotice(`SLA policy saved for ${category}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the SLA policy.");
    }
  }

  async function assign() {
    if (organizations.length === 0 || !assignRequestId || !assigneeUserId.trim()) return;
    setError("");
    setNotice("");
    try {
      const result = await api.assignSupportRequest(
        organizations[0].id,
        assignRequestId,
        assigneeUserId.trim(),
      );
      await load(organizations[0].id);
      setAssigneeUserId("");
      setNotice(`Request assigned. Status is now ${result.status}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not assign the request.");
    }
  }

  if (loading) return <main className="p-8">Loading SLA policies...</main>;

  return (
    <main className="p-8">
      <h1 className="text-2xl font-bold">Support SLA</h1>
      <p className="mt-2 text-sm text-gray-600">
        First-response and resolution targets per support category, requests that
        are past their first-response target, and assignment of open requests.
        Targets are recorded and reported. There is no support team yet, so no
        response time is enforced. Assigning needs the support.assign permission,
        and the assignee must already be a member of this organization.
      </p>
      {error && <p className="mt-4 text-red-600">{error}</p>}
      {notice && <p className="mt-4 text-green-700">{notice}</p>}
      {organizations.length === 0 && (
        <p className="mt-4">No organization yet. Create one from the dashboard first.</p>
      )}
      {organizations.length > 0 && (
        <div className="mt-6 space-y-8">
          <section>
            <h2 className="text-lg font-semibold">SLA policies</h2>
            {policies.length === 0 && (
              <p className="mt-2 text-sm text-gray-600">
                No SLA policies set yet. Categories without a policy have no target
                and never appear as breaches.
              </p>
            )}
            <ul className="mt-2 list-disc pl-6">
              {policies.map((policy) => (
                <li key={policy.category}>
                  {policy.category}: first response within {policy.first_response_minutes}{" "}
                  minutes, resolution within {policy.resolution_minutes} minutes
                </li>
              ))}
            </ul>
            <div className="mt-3 flex flex-wrap items-end gap-2">
              <label className="block">
                <span className="text-sm text-gray-600">Category</span>
                <select
                  className="mt-1 border px-2 py-1"
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                >
                  {CATEGORIES.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block">
                <span className="text-sm text-gray-600">First response (minutes)</span>
                <input
                  className="mt-1 w-32 border px-2 py-1"
                  value={firstResponse}
                  onChange={(event) => setFirstResponse(event.target.value)}
                />
              </label>
              <label className="block">
                <span className="text-sm text-gray-600">Resolution (minutes)</span>
                <input
                  className="mt-1 w-32 border px-2 py-1"
                  value={resolution}
                  onChange={(event) => setResolution(event.target.value)}
                />
              </label>
              <button className="border px-3 py-1" onClick={savePolicy}>
                Save policy
              </button>
            </div>
          </section>
          <section>
            <h2 className="text-lg font-semibold">SLA breaches</h2>
            {breaches.length === 0 && (
              <p className="mt-2 text-sm text-gray-600">
                No open request is past its first-response target.
              </p>
            )}
            <ul className="mt-2 list-disc pl-6">
              {breaches.map((breach) => (
                <li key={breach.request_id}>
                  {breach.category} request {breach.request_id} ({breach.status}):{" "}
                  {breach.age_minutes} minutes old, target{" "}
                  {breach.first_response_target_minutes} minutes ({breach.breach})
                </li>
              ))}
            </ul>
          </section>
          <section>
            <h2 className="text-lg font-semibold">Assign a request</h2>
            {requests.length === 0 && (
              <p className="mt-2 text-sm text-gray-600">No support requests yet.</p>
            )}
            <div className="mt-3 flex flex-wrap items-end gap-2">
              <label className="block">
                <span className="text-sm text-gray-600">Request</span>
                <select
                  className="mt-1 border px-2 py-1"
                  value={assignRequestId}
                  onChange={(event) => setAssignRequestId(event.target.value)}
                >
                  <option value="">Select a request</option>
                  {requests.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.subject} ({item.status})
                    </option>
                  ))}
                </select>
              </label>
              <label className="block">
                <span className="text-sm text-gray-600">Assignee user ID</span>
                <input
                  className="mt-1 w-80 border px-2 py-1"
                  placeholder="Member user ID"
                  value={assigneeUserId}
                  onChange={(event) => setAssigneeUserId(event.target.value)}
                />
              </label>
              <button
                className="border px-3 py-1"
                onClick={assign}
                disabled={!assignRequestId || !assigneeUserId.trim()}
              >
                Assign
              </button>
            </div>
            <p className="mt-1 text-sm text-gray-600">
              Assigning an open request moves it to in progress.
            </p>
          </section>
        </div>
      )}
    </main>
  );
}
