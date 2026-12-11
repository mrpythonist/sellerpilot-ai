# Getting started with SellerPilot AI

SellerPilot AI is an agentic ecommerce operations platform for sellers on eBay, Amazon, and
Shopify. Eight agents watch connected stores, find problems and opportunities, prepare decisions,
and carry out only the actions a seller has authorised. Every step follows the same cycle:
observe, analyze, decide, approve, execute, verify, report.

## The five onboarding steps

1. **Account.** Create an account and verify your email address. Login stays blocked until the
   email is verified.
2. **Organization.** Create an organization. The creator becomes its owner. Organizations are
   the tenant boundary: every store, product, order, agent run, and decision belongs to exactly
   one organization, and members of another organization cannot see it.
3. **Store.** Add a store. See [connecting-a-store.md](connecting-a-store.md).
4. **Plan.** Choose a plan. Plans are defined by configurable limits only; prices are not set
   yet, so no charge is made.
5. **First agent run.** Run an agent from the agents page. Until an LLM key is configured,
   agents run on a deterministic stub provider and no live model call is made.

The onboarding page shows these five steps and completes each one only when the stored record
behind it exists. A step is never marked complete from a button press alone.

## Roles

Owner, admin, manager, operator, viewer. Owners and admins manage members and plans. Managers
run agents and approve workflow actions. Operators run agents and submit support requests.
Viewers read only. The API enforces roles; hiding a button in the frontend is not a security
control.

## Where to go next

- Stores: `/stores`
- Agents: `/agents`
- Approval Centre: `/approvals`
- Automations: `/automations`
- Billing and usage: `/billing`
- Support: `/support`
- Help: `/help`
