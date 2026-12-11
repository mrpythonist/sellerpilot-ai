export default function PrivacyPage() {
  return (
    <div>
      <div className="rounded border border-amber-400 bg-amber-50 p-4">
        <p className="font-semibold text-amber-800">DRAFT: requires lawyer review before use</p>
        <p className="mt-1 text-amber-800">
          This privacy policy is a draft written against what the product actually collects and
          stores today. It is not final, not reviewed by a lawyer, and not binding. Do not rely
          on it until a lawyer has reviewed it.
        </p>
      </div>
      <h1 className="mt-8 text-3xl font-bold">Privacy Policy (Draft)</h1>
      <h2 className="mt-6 text-xl font-semibold">1. Data collected</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Account data: name, email address, and a hashed password. Organization data: organization
        name, members, and roles. Store data: provider, store identifiers, listings, products,
        inventory levels, orders, and supplier data synchronized or imported by the seller.
        Marketplace credentials are encrypted at rest with AES-256-GCM and are never logged.
      </p>
      <h2 className="mt-6 text-xl font-semibold">2. Data not collected</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Buyer personally identifying information is never requested from the Amazon SP-API. No
        payment card data is stored; payments go through Stripe. No data is collected by scraping,
        browser automation, or cookie extraction.
      </p>
      <h2 className="mt-6 text-xl font-semibold">3. How data is used</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Data is used to operate the seller&apos;s own stores: research, listing optimization,
        inventory and profit tracking, supplier monitoring, customer support drafts, and order
        operations. Data from one organization is never shown to another; tenant isolation is
        enforced in the API and by row level security in the database.
      </p>
      <h2 className="mt-6 text-xl font-semibold">4. AI processing</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Agent reasoning and draft text go through the configured language model provider. No
        language model provider is configured today, so agents run on a deterministic stub
        provider and no seller data leaves the system for model calls. Profit figures are never
        produced by a language model.
      </p>
      <h2 className="mt-6 text-xl font-semibold">5. Retention and deletion</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Audit logs are append-only. A seller can request export or deletion of their
        organization&apos;s data; deletion is an owner action and is recorded in the audit log.
      </p>
    </div>
  );
}
