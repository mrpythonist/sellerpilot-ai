"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  type AiBudget,
  type CustomRole,
  type Organization,
  type Team,
} from "@/lib/api";

export default function EnterprisePage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [teams, setTeams] = useState<Team[]>([]);
  const [roles, setRoles] = useState<CustomRole[]>([]);
  const [permissions, setPermissions] = useState<string[]>([]);
  const [budget, setBudget] = useState<AiBudget | null>(null);
  const [integrations, setIntegrations] = useState<
    { provider: string; enabled: boolean }[]
  >([]);
  const [auditTotal, setAuditTotal] = useState<number | null>(null);
  const [teamName, setTeamName] = useState("");
  const [roleName, setRoleName] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    setTeams(await api.listTeams(orgId));
    const rolesResponse = await api.listCustomRoles(orgId);
    setRoles(rolesResponse.data);
    const perms = await api.getEffectivePermissions(orgId);
    setPermissions(perms.permissions);
    setBudget(await api.getAiBudget(orgId));
    setIntegrations(await api.listIntegrationSettings(orgId));
    const report = await api.getAuditReport(orgId, 30);
    setAuditTotal(report.total_returned);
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
        setError(err instanceof Error ? err.message : "Could not load enterprise data.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function createTeam() {
    if (organizations.length === 0 || !teamName.trim()) return;
    await api.createTeam(organizations[0].id, teamName.trim());
    setTeamName("");
    await load(organizations[0].id);
  }

  async function createRole() {
    if (organizations.length === 0 || !roleName.trim()) return;
    await api.createCustomRole(organizations[0].id, roleName.trim(), ["audit.export"]);
    setRoleName("");
    await load(organizations[0].id);
  }

  async function toggleProvider(provider: string, enabled: boolean) {
    if (organizations.length === 0) return;
    await api.updateIntegrationSetting(organizations[0].id, provider, { enabled });
    await load(organizations[0].id);
  }

  if (loading) return <main className="p-8">Loading enterprise settings...</main>;

  return (
    <main className="p-8">
      <h1 className="text-2xl font-bold">Enterprise</h1>
      <p className="mt-2 text-sm text-gray-600">
        Teams, custom roles, integrations, AI cost budgets, and audit activity for the
        first organization. All values come from stored data. No enterprise customer
        exists yet.
      </p>
      {error && <p className="mt-4 text-red-600">{error}</p>}
      {organizations.length === 0 && (
        <p className="mt-4">No organization yet. Create one from the dashboard first.</p>
      )}
      {organizations.length > 0 && (
        <div className="mt-6 space-y-8">
          <section>
            <h2 className="text-lg font-semibold">Your permissions</h2>
            <p className="mt-1 text-sm">
              Role permissions in this organization: {permissions.join(", ") || "none"}.
            </p>
            <p className="mt-1 text-sm text-gray-600">
              Audit entries in the last 30 days: {auditTotal === null ? "unknown" : auditTotal}.
            </p>
          </section>
          <section>
            <h2 className="text-lg font-semibold">Teams</h2>
            <ul className="mt-2 list-disc pl-6">
              {teams.map((team) => (
                <li key={team.id}>
                  {team.name} ({team.member_count} members)
                </li>
              ))}
              {teams.length === 0 && <li>No teams yet.</li>}
            </ul>
            <div className="mt-2 flex gap-2">
              <input
                className="border px-2 py-1"
                placeholder="New team name"
                value={teamName}
                onChange={(event) => setTeamName(event.target.value)}
              />
              <button className="border px-3 py-1" onClick={createTeam}>
                Create team
              </button>
            </div>
          </section>
          <section>
            <h2 className="text-lg font-semibold">Custom roles</h2>
            <ul className="mt-2 list-disc pl-6">
              {roles.map((role) => (
                <li key={role.id}>
                  {role.name}: {role.permission_keys.join(", ") || "no extra permissions"}
                </li>
              ))}
              {roles.length === 0 && <li>No custom roles yet.</li>}
            </ul>
            <div className="mt-2 flex gap-2">
              <input
                className="border px-2 py-1"
                placeholder="New role name"
                value={roleName}
                onChange={(event) => setRoleName(event.target.value)}
              />
              <button className="border px-3 py-1" onClick={createRole}>
                Create role (grants audit export)
              </button>
            </div>
          </section>
          <section>
            <h2 className="text-lg font-semibold">Integrations</h2>
            <ul className="mt-2 list-disc pl-6">
              {integrations.map((row) => (
                <li key={row.provider}>
                  {row.provider}: {row.enabled ? "enabled" : "disabled"}{" "}
                  <button
                    className="ml-2 text-brand-600 underline"
                    onClick={() => toggleProvider(row.provider, !row.enabled)}
                  >
                    {row.enabled ? "Disable" : "Enable"}
                  </button>
                </li>
              ))}
            </ul>
            <p className="mt-1 text-sm text-gray-600">
              Disabling a provider stops new syncs for its stores. It never deletes
              stored data or credentials.
            </p>
          </section>
          <section>
            <h2 className="text-lg font-semibold">AI cost budget</h2>
            {budget && (
              <p className="mt-1 text-sm">
                {budget.tokens_used_this_month} of {budget.monthly_token_budget} tokens
                used this month ({budget.tokens_remaining} remaining). Per-run cap:{" "}
                {budget.per_run_token_cap} tokens. Provider: {budget.provider}.{" "}
                {budget.allowed ? "Within budget." : "Over budget: new runs are blocked."}
              </p>
            )}
          </section>
        </div>
      )}
    </main>
  );
}
