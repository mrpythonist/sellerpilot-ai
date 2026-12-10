"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  type Agent,
  type AgentRun,
  type AgentStep,
  type AgentToolCall,
  type Decision,
  type ExecutionHistoryRow,
  type Organization,
} from "@/lib/api";

export default function AgentsPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [history, setHistory] = useState<ExecutionHistoryRow[]>([]);
  const [selectedRun, setSelectedRun] = useState<AgentRun | null>(null);
  const [steps, setSteps] = useState<AgentStep[]>([]);
  const [toolCalls, setToolCalls] = useState<AgentToolCall[]>([]);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [emergencyStop, setEmergencyStop] = useState<{ active: boolean; reason: string | null } | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    setAgents(await api.listAgents(orgId));
    setRuns(await api.listAgentRuns(orgId));
    setHistory(await api.listExecutionHistory(orgId));
    setEmergencyStop(await api.getEmergencyStop(orgId));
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
        setError(err instanceof Error ? err.message : "Could not load agents.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function runAgent(agentName: string) {
    if (organizations.length === 0) return;
    try {
      const run = await api.startAgentRun(organizations[0].id, agentName, {});
      setNotice(`Agent ${agentName} run ${run.status}.`);
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Agent run failed.");
    }
  }

  async function toggleAgent(agent: Agent) {
    if (organizations.length === 0) return;
    try {
      await api.updateAgentConfig(organizations[0].id, agent.name, { enabled: !agent.enabled });
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the agent.");
    }
  }

  async function selectRun(run: AgentRun) {
    if (organizations.length === 0) return;
    setSelectedRun(run);
    const orgId = organizations[0].id;
    setSteps(await api.listAgentRunSteps(orgId, run.id));
    setToolCalls(await api.listAgentRunToolCalls(orgId, run.id));
    setDecisions(await api.listAgentRunDecisions(orgId, run.id));
  }

  async function toggleEmergencyStop() {
    if (organizations.length === 0 || !emergencyStop) return;
    try {
      if (emergencyStop.active) {
        await api.releaseEmergencyStop(organizations[0].id);
        setNotice("Emergency stop released.");
      } else {
        await api.activateEmergencyStop(organizations[0].id, "Activated from the agent dashboard.");
        setNotice("Emergency stop activated. All agent actions are blocked.");
      }
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change the emergency stop.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">AI agent workforce</h1>
      <p className="mt-2 text-slate-600">
        Eight agents: five LangGraph workflow agents and three deterministic intelligence agents from Phase 3
        (inventory, profit, supplier). Every run is stored with its steps, tool calls, decision, and verification.
        Controlled actions (publishing, sending, refunds, cancellations, purchases) need human approval in the
        Approval Centre. No live model call runs until an LLM API key is configured; until then agents use the
        clearly-marked stub provider, and profit always comes from the deterministic profit module.
      </p>
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      <p className="mt-4 text-sm">
        <a className="mr-4 text-brand-600 underline" href="/approvals">
          Approval Centre
        </a>
        <a className="text-brand-600 underline" href="/dashboard">
          Dashboard
        </a>
      </p>
      {emergencyStop ? (
        <section className="mt-6 rounded border p-3">
          <h2 className="text-lg font-semibold">Emergency stop</h2>
          <p className="mt-2 text-sm">
            {emergencyStop.active
              ? `Active${emergencyStop.reason ? `: ${emergencyStop.reason}` : ""}. All agent actions are blocked.`
              : "Not active."}
          </p>
          <button className="mt-2 rounded bg-red-600 px-4 py-2 text-white" onClick={toggleEmergencyStop}>
            {emergencyStop.active ? "Release emergency stop" : "Activate emergency stop"}
          </button>
        </section>
      ) : null}

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Agents ({agents.length})</h2>
        {agents.length === 0 ? (
          <p className="mt-2 text-slate-600">No agents registered.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {agents.map((agent) => (
              <li key={agent.name} className="rounded border p-3">
                <span className="font-semibold">{agent.name}</span> ({agent.kind}, v{agent.version}) -{" "}
                {agent.description}
                <br />
                Permission: {agent.permission_level}, model: {agent.model}, token budget: {agent.token_budget},
                timeout: {agent.timeout_seconds}s, retries: {agent.retry_limit}, enabled:{" "}
                {agent.enabled ? "yes" : "no"}
                {agent.last_run ? (
                  <>
                    <br />
                    Last run: {agent.last_run.status}
                    {agent.last_run.tokens_used ? `, ${agent.last_run.tokens_used} tokens` : ""}
                    {agent.last_run.error_code ? `, error ${agent.last_run.error_code}` : ""}
                  </>
                ) : null}
                <div className="mt-2 flex gap-2">
                  <button
                    className="rounded bg-brand-600 px-3 py-1 text-white"
                    onClick={() => runAgent(agent.name)}
                    disabled={!agent.enabled}
                  >
                    Run now
                  </button>
                  <button className="rounded border px-3 py-1" onClick={() => toggleAgent(agent)}>
                    {agent.enabled ? "Disable" : "Enable"}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Execution history ({runs.length})</h2>
        {runs.length === 0 ? (
          <p className="mt-2 text-slate-600">No agent runs yet. Run an agent above.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {runs.map((run) => (
              <li key={run.id} className="rounded border p-3">
                <button className="font-semibold text-brand-600 underline" onClick={() => selectRun(run)}>
                  {run.agent_id}
                </button>{" "}
                - {run.status}, trigger {run.trigger}, {run.tokens_used} tokens
                {run.duration_ms !== null ? `, ${run.duration_ms}ms` : ""}
                {run.error_code ? `, error ${run.error_code}: ${run.error_message || ""}` : ""}
                <br />
                <span className="text-slate-600">
                  {run.created_at}
                  {run.output && typeof run.output === "object" && "ranked_products" in run.output
                    ? ` - ${(run.output.ranked_products as unknown[]).length} products ranked`
                    : ""}
                  {run.output && typeof run.output === "object" && "exceptions" in run.output
                    ? ` - ${(run.output.exceptions as unknown[]).length} exceptions`
                    : ""}
                  {run.output && typeof run.output === "object" && "changes" in run.output
                    ? ` - ${(run.output.changes as unknown[]).length} competitor changes`
                    : ""}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {selectedRun ? (
        <section className="mt-6">
          <h2 className="text-lg font-semibold">
            Run detail: {selectedRun.agent_id} ({selectedRun.status})
          </h2>
          <h3 className="mt-4 font-semibold">Steps ({steps.length})</h3>
          <ul className="mt-2 space-y-1 text-sm">
            {steps.map((step) => (
              <li key={step.id}>
                {step.step_name} - {step.status}
                {step.duration_ms !== null ? `, ${step.duration_ms}ms` : ""}
              </li>
            ))}
          </ul>
          <h3 className="mt-4 font-semibold">Tool calls ({toolCalls.length})</h3>
          <ul className="mt-2 space-y-1 text-sm">
            {toolCalls.map((call) => (
              <li key={call.id}>
                {call.tool_name}
                {call.duration_ms !== null ? `, ${call.duration_ms}ms` : ""}
                {call.tokens_used ? `, ${call.tokens_used} tokens` : ""}
              </li>
            ))}
          </ul>
          <h3 className="mt-4 font-semibold">Decisions ({decisions.length})</h3>
          {decisions.map((decision) => (
            <div key={decision.id} className="mt-2 rounded border p-3 text-sm">
              <p>{decision.analysis}</p>
              <p className="mt-1">Recommendation: {decision.recommendation}</p>
              <p className="mt-1">
                Confidence {(decision.confidence * 100).toFixed(0)}% - {decision.confidence_reason}
              </p>
              <p className="mt-1">Risk: {decision.risk_assessment}</p>
              <p className="mt-1">
                Execution: {decision.execution_status}
                {decision.verification_result ? ` - ${decision.verification_result}` : ""}
              </p>
            </div>
          ))}
        </section>
      ) : null}

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Execution records ({history.length})</h2>
        {history.length === 0 ? (
          <p className="mt-2 text-slate-600">No executed actions yet.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {history.map((row) => (
              <li key={row.id} className="rounded border p-3">
                {row.action_type} - {row.status}, verified: {row.verified ? "yes" : "no"}
                {row.verified_at ? `, ${row.verified_at}` : ""}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
