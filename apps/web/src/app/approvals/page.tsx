"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Approval, type Decision, type Organization } from "@/lib/api";

export default function ApprovalsPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    setApprovals(await api.listApprovals(orgId));
    setDecisions(await api.listDecisions(orgId));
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
        setError(err instanceof Error ? err.message : "Could not load approvals.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function decide(approval: Approval, decision: "approve" | "reject") {
    if (organizations.length === 0) return;
    try {
      if (approval.agent_run_id === null) {
        const result = await api.decideWorkflowApproval(organizations[0].id, approval.id, decision, reason || undefined);
        setNotice(
          `Approval ${decision}d.` +
            (result.workflow_run ? ` Workflow run is ${result.workflow_run.status}.` : ""),
        );
      } else {
        const result = await api.decideApproval(organizations[0].id, approval.id, decision, reason || undefined);
        setNotice(`Approval ${decision}d. Agent run is ${result.run.status}.`);
      }
      setReason("");
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not decide the approval.");
    }
  }

  if (loading) return <p>Loading...</p>;

  const pending = approvals.filter((approval) => approval.status === "pending");
  const decided = approvals.filter((approval) => approval.status !== "pending");

  return (
    <div>
      <h1 className="text-2xl font-bold">Approval Centre</h1>
      <p className="mt-2 text-slate-600">
        Every controlled action an agent proposes waits here until a human approves or rejects it. Approving resumes
        the agent run; rejecting stops the action and records the decision. Nothing is published, sent, refunded,
        cancelled, or purchased without this step. Publishing and message sending are not supported by any
        marketplace adapter yet, so an approved publish or send is recorded as not supported rather than claimed
        as done.
      </p>
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      <p className="mt-4 text-sm">
        <a className="mr-4 text-brand-600 underline" href="/agents">
          AI agent workforce
        </a>
        <a className="text-brand-600 underline" href="/dashboard">
          Dashboard
        </a>
      </p>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Pending approvals ({pending.length})</h2>
        {pending.length === 0 ? (
          <p className="mt-2 text-slate-600">No approvals are waiting. Agent runs that need approval will appear here.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {pending.map((approval) => {
              const decision = decisions.find((row) => row.id === approval.decision_id);
              return (
                <li key={approval.id} className="rounded border p-3">
                  <p className="font-semibold">
                    {approval.action_type} - requested {approval.requested_at} by {approval.requested_by}
                  </p>
                  {decision ? (
                    <div className="mt-2">
                      <p>{decision.analysis}</p>
                      <p className="mt-1">Recommendation: {decision.recommendation}</p>
                      <p className="mt-1">
                        Confidence {(decision.confidence * 100).toFixed(0)}% - {decision.confidence_reason}
                      </p>
                      <p className="mt-1">Risk: {decision.risk_assessment}</p>
                    </div>
                  ) : null}
                  <details className="mt-2">
                    <summary className="cursor-pointer text-brand-600 underline">Action payload</summary>
                    <pre className="mt-2 overflow-auto rounded bg-slate-100 p-2 text-xs">
                      {JSON.stringify(approval.action_payload, null, 2)}
                    </pre>
                  </details>
                  <input
                    className="mt-2 w-full rounded border px-3 py-2"
                    placeholder="Reason (optional)"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                  />
                  <div className="mt-2 flex gap-2">
                    <button className="rounded bg-brand-600 px-4 py-2 text-white" onClick={() => decide(approval, "approve")}>
                      Approve
                    </button>
                    <button className="rounded border px-4 py-2" onClick={() => decide(approval, "reject")}>
                      Reject
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Decided approvals ({decided.length})</h2>
        {decided.length === 0 ? (
          <p className="mt-2 text-slate-600">No approvals have been decided yet.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {decided.map((approval) => (
              <li key={approval.id} className="rounded border p-3">
                {approval.action_type} - {approval.status}
                {approval.decided_at ? `, decided ${approval.decided_at}` : ""}
                {approval.decision_reason ? `, reason: ${approval.decision_reason}` : ""}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Decisions ({decisions.length})</h2>
        {decisions.length === 0 ? (
          <p className="mt-2 text-slate-600">No agent decisions yet.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {decisions.map((decision) => (
              <li key={decision.id} className="rounded border p-3">
                <p>{decision.analysis}</p>
                <p className="mt-1">
                  Execution: {decision.execution_status}
                  {decision.verification_result ? ` - ${decision.verification_result}` : ""}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
