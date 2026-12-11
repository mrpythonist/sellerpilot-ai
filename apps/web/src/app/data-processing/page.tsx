export default function DataProcessingPage() {
  return (
    <div>
      <div className="rounded border border-amber-400 bg-amber-50 p-4">
        <p className="font-semibold text-amber-800">DRAFT: requires lawyer review before use</p>
        <p className="mt-1 text-amber-800">
          These data processing disclosures are a draft written against what the product actually
          does today. They are not final, not reviewed by a lawyer, and not binding. Do not rely
          on them until a lawyer has reviewed them.
        </p>
      </div>
      <h1 className="mt-8 text-3xl font-bold">Data Processing Disclosures (Draft)</h1>
      <h2 className="mt-6 text-xl font-semibold">1. Roles</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        The seller is the controller of their store data. SellerPilot AI processes that data as a
        processor, only to provide the service the seller configured, and only within the
        seller&apos;s own organization.
      </p>
      <h2 className="mt-6 text-xl font-semibold">2. Sub-processors</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Marketplace APIs (eBay, Amazon SP-API, Shopify Admin API) receive only the data needed for
        the operations the seller authorized. Stripe processes payments in test mode only during
        development; no live Stripe key is configured. No language model provider is configured
        today, so no seller data is sent to a model provider. No email provider is configured;
        email uses a development outbox file and no real email is sent.
      </p>
      <h2 className="mt-6 text-xl font-semibold">3. Security</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Credentials are encrypted at rest with AES-256-GCM. Passwords use Argon2id hashing.
        Access uses short-lived JWT access tokens and rotating refresh tokens stored hashed.
        Tenant isolation is enforced in the API and by row level security in PostgreSQL. Audit
        logs record who did what, when, and with what result.
      </p>
      <h2 className="mt-6 text-xl font-semibold">4. Transfers and retention</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        No production host, region, or data residency is fixed yet; the production deployment,
        database, and backups are open items on the production readiness checklist. Data is kept
        while the organization exists and is deleted on the owner&apos;s request, with the deletion
        recorded in the audit log.
      </p>
    </div>
  );
}
