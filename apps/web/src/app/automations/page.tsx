"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  type AutomationEvent,
  type AutomationRule,
  type AutomationSettings,
  type Organization,
  type WorkflowRun,
} from "@/lib/api";

const WORKFLOW_NAMES = ["supplier_price_increase", "inventory_reorder", "listing_optimization"];

export default function AutomationsPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [workflows, setWorkflows] = useState<Record<string, string>>({});
  const [rules, setRules] = useState<AutomationRule[]>([]);
  const [events, setEvents] = useState<AutomationEvent[]>([]);
  const [settings, setSettings] = useState<AutomationSettings | null>(null);
  const [emergencyStop, setEmergencyStop] = useState<{ active: boolean; reason: string | null } | null>(null);
  const [selectedRun, setSelectedRun] = useState<WorkflowRun | null>(null);
  const [workflowName, setWorkflowName] = useState(WORKFLOW_NAMES[0]);
  const [workflowInputs, setWorkflowInputs] = useState("{}");
  const [ruleName, setRuleName] = useState("");
  const [ruleTrigger, setRuleTrigger] = useState("supplier_price_change");
  const [ruleField, setRuleField] = useState("price_change_pct");
  const [ruleOp, setRuleOp] = useState(">=");
  const [ruleValue, setRuleValue] = useState("5");
  const [ruleWorkflow, setRuleWorkflow] = useState(WORKFLOW_NAMES[0]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    const runsResponse = await api.listWorkflows(orgId);
    setRuns(runsResponse.data);
    setWorkflows(runsResponse.workflows);
    setRules(await api.listAutomationRules(orgId));
    setEvents(await api.listAutomationEvents(orgId));
    setSettings(await api.getAutomationConfig(orgId));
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
        setError(err instanceof Error ? err.message : "Could not load automations.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function startWorkflow() {
    if (organizations.length === 0) return;
    try {
      const inputs = JSON.parse(workflowInputs || "{}") as Record<string, unknown>;
      const run = await api.runWorkflow(organizations[0].id, workflowName, inputs);
      setNotice(`Workflow ${run.workflow_name} started. Status: ${run.status}.`);
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the workflow.");
    }
  }

  async function createRule() {
    if (organizations.length === 0) return;
    try {
      const value = Number(ruleValue);
      await api.createAutomationRule(organizations[0].id, {
        name: ruleName,
        trigger_type: ruleTrigger,
        condition_json: { field: ruleField, op: ruleOp, value: Number.isNaN(value) ? ruleValue : value },
        action_json: { workflow: ruleWorkflow },
      });
      setNotice(`Rule ${ruleName} created.`);
      setRuleName("");
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the rule.");
    }
  }

  async function toggleRule(rule: AutomationRule) {
    if (organizations.length === 0) return;
    try {
      await api.updateAutomationRule(organizations[0].id, rule.id, { enabled: !rule.enabled });
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the rule.");
    }
  }

  async function toggleAutomation() {
    if (organizations.length === 0 || !settings) return;
    try {
      setSettings(await api.updateAutomationConfig(organizations[0].id, { enabled: !settings.enabled }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update automation settings.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Automations</h1>
      <p className="mt-2 text-slate-600">
        Workflows delegate steps to agents and build a persistent decision for each business situation. A workflow
        only recommends until a human approves an action in the Approval Centre. Nothing is purchased, published, or
        repriced without that approval, and an approved action no adapter supports is recorded as not supported.
      </p>
      {emergencyStop?.active ? (
        <p className="mt-4 rounded border border-red-300 bg-red-50 p-3 text-sm text-red-700">
          Emergency stop is active{emergencyStop.reason ? `: ${emergencyStop.reason}` : ""}. No action can execute
          until it is released.
        </p>
      ) : null}
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}
      <p className="mt-4 text-sm">
        <a className="mr-4 text-brand-600 underline" href="/approvals">
          Approval Centre
        </a>
        <a className="mr-4 text-brand-600 underline" href="/purchase-orders">
          Purchase orders
        </a>
        <a className="text-brand-600 underline" href="/agents">
          AI agent workforce
        </a>
      </p>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Start a workflow</h2>
        <div className="mt-2 flex flex-wrap gap-2">
          <select
            className="rounded border px-3 py-2"
            value={workflowName}
            onChange={(e) => setWorkflowName(e.target.value)}
          >
            {WORKFLOW_NAMES.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
          <input
            className="w-80 rounded border px-3 py-2"
            placeholder='Inputs as JSON, for example {"product_id": "..."}'
            value={workflowInputs}
            onChange={(e) => setWorkflowInputs(e.target.value)}
          />
          <button className="rounded bg-brand-600 px-4 py-2 text-white" onClick={startWorkflow}>
            Start workflow
          </button>
        </div>
        {workflowName && workflows[workflowName] ? <p className="mt-2 text-sm text-slate-600">{workflows[workflowName]}</p> : null}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Workflow runs ({runs.length})</h2>
        {runs.length === 0 ? (
          <p className="mt-2 text-slate-600">No workflow runs yet. Start one above or add a rule below.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {runs.map((run) => (
              <li key={run.id} className="rounded border p-3">
                <p className="font-semibold">
                  {run.workflow_name} - {run.status} - {run.trigger} - {run.started_at}
                </p>
                <p className="mt-1">Correlation: {run.correlation_id}</p>
                {run.error_message ? <p className="mt-1 text-red-600">{run.error_message}</p> : null}
                <button className="mt-2 text-brand-600 underline" onClick={() => setSelectedRun(run)}>
                  {selectedRun?.id === run.id ? "Hide steps" : "Show steps"}
                </button>
                {selectedRun?.id === run.id ? (
                  <ul className="mt-2 space-y-1">
                    {run.steps.map((step) => (
                      <li key={step.id} className="rounded bg-slate-100 p-2">
                        {step.step_name} - {step.status}
                        {step.agent_name ? ` - agent ${step.agent_name}` : ""}
                        {step.error_message ? ` - ${step.error_message}` : ""}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Business rules ({rules.length})</h2>
        <p className="mt-1 text-sm text-slate-600">
          A rule starts a workflow when an event matches its condition. Rules never execute a state change themselves.
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          <input
            className="rounded border px-3 py-2"
            placeholder="Rule name"
            value={ruleName}
            onChange={(e) => setRuleName(e.target.value)}
          />
          <select className="rounded border px-3 py-2" value={ruleTrigger} onChange={(e) => setRuleTrigger(e.target.value)}>
            <option value="supplier_price_change">supplier_price_change</option>
            <option value="stock_threshold">stock_threshold</option>
            <option value="listing_quality">listing_quality</option>
            <option value="competitor_price_change">competitor_price_change</option>
            <option value="order_exception">order_exception</option>
            <option value="schedule">schedule</option>
          </select>
          <input
            className="rounded border px-3 py-2"
            placeholder="Condition field"
            value={ruleField}
            onChange={(e) => setRuleField(e.target.value)}
          />
          <select className="rounded border px-3 py-2" value={ruleOp} onChange={(e) => setRuleOp(e.target.value)}>
            <option value=">=">&gt;=</option>
            <option value="<=">&lt;=</option>
            <option value=">">&gt;</option>
            <option value="<">&lt;</option>
            <option value="==">==</option>
            <option value="!=">!=</option>
          </select>
          <input
            className="w-24 rounded border px-3 py-2"
            placeholder="Value"
            value={ruleValue}
            onChange={(e) => setRuleValue(e.target.value)}
          />
          <select className="rounded border px-3 py-2" value={ruleWorkflow} onChange={(e) => setRuleWorkflow(e.target.value)}>
            {WORKFLOW_NAMES.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
          <button className="rounded bg-brand-600 px-4 py-2 text-white" onClick={createRule}>
            Add rule
          </button>
        </div>
        {rules.length === 0 ? (
          <p className="mt-2 text-slate-600">No rules yet.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {rules.map((rule) => (
              <li key={rule.id} className="rounded border p-3">
                <p className="font-semibold">
                  {rule.name} - {rule.trigger_type} - {rule.enabled ? "enabled" : "disabled"}
                </p>
                <p className="mt-1">Condition: {JSON.stringify(rule.condition_json)}</p>
                <p className="mt-1">Action: {JSON.stringify(rule.action_json)}</p>
                <button className="mt-2 text-brand-600 underline" onClick={() => toggleRule(rule)}>
                  {rule.enabled ? "Disable" : "Enable"}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Events ({events.length})</h2>
        {events.length === 0 ? (
          <p className="mt-2 text-slate-600">No events recorded yet. Events come from stored data, such as a supplier price import.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {events.slice(0, 10).map((event) => (
              <li key={event.id} className="rounded border p-3">
                <p className="font-semibold">
                  {event.event_type} - {event.status} - {event.created_at}
                </p>
                <p className="mt-1">Source: {event.source_type}</p>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Automation settings</h2>
        {settings ? (
          <div className="mt-2 text-sm">
            <p>Automation is {settings.enabled ? "enabled" : "disabled"} for new workflows.</p>
            <p className="mt-1">Auto-execute limit: {settings.auto_execute_limit_minor} minor units (0 means nothing executes without approval).</p>
            <button className="mt-2 rounded border px-4 py-2" onClick={toggleAutomation}>
              {settings.enabled ? "Disable automation" : "Enable automation"}
            </button>
          </div>
        ) : (
          <p className="mt-2 text-slate-600">Settings could not be loaded.</p>
        )}
      </section>
    </div>
  );
}
