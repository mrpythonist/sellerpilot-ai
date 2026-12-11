export default function HelpPage() {
  return (
    <div>
      <h1 className="text-3xl font-bold">Help</h1>
      <p className="mt-4 max-w-2xl text-slate-600">
        How SellerPilot AI works, written against what the product actually does today. Fuller
        versions of these guides live in the repository under docs/support and docs/product.
      </p>

      <h2 className="mt-8 text-xl font-semibold">Getting started</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Create an account, verify your email, create an organization, add a store, choose a plan,
        and run your first agent. The onboarding page tracks these five steps and completes each
        one only when the stored record behind it exists. See the onboarding page for your current
        progress.
      </p>

      <h2 className="mt-8 text-xl font-semibold">Connecting a store</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Stores connect through official marketplace APIs (Shopify, eBay, Amazon SP-API) with OAuth
        and encrypted credentials, or through CSV import for supplier catalogs, prices,
        availability, products, and inventory. Real marketplace connections are unavailable today:
        no test account exists yet, so connections are stub or test only, and no real sync has run.
        A store with no sync shows its last sync as never, not as a guessed time.
      </p>

      <h2 className="mt-8 text-xl font-semibold">Agents and the decision cycle</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Eight agents share one cycle: observe, analyze, decide, approve, execute, verify, report.
        Five are workflow agents (product research, competitor intelligence, listing optimization,
        customer support, order operations) and three are deterministic (inventory, profit,
        supplier). Every agent run is stored with its inputs, tool calls, decision, and
        verification result. Until an LLM key is configured, agents run on a deterministic stub
        provider and no live model call is made.
      </p>

      <h2 className="mt-8 text-xl font-semibold">Agent permissions and approvals</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Every agent action is checked in this order: emergency stop, permission level, spending
        limit, then approval. Permission levels are observe, recommend, draft, approve, and
        execute, set per agent, per store, and per action. Publishing a listing, sending a
        message, refunding, or cancelling needs human approval unless a narrow automation policy
        is explicitly configured. Approvals are decided in the Approval Centre. An emergency stop
        blocks all execution at once.
      </p>

      <h2 className="mt-8 text-xl font-semibold">Billing</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Plans are defined by configurable limits: stores, agent executions, products monitored,
        orders processed, AI tokens, workflow executions, and storage. Prices are not set yet, so
        invoices total zero and no charge is ever recorded. Billing runs in Stripe test mode only,
        and live Stripe keys are refused by design. Usage is metered from stored counts, and
        hitting a limit returns a clear error instead of silently dropping data.
      </p>

      <h2 className="mt-8 text-xl font-semibold">Getting help</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Use the support page to submit a request and track its status. Refund, dispute, and legal
        requests are escalated at once and never auto-answered. There is no support team yet, so
        requests wait for an owner or admin of your organization to reply.
      </p>
    </div>
  );
}
