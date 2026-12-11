export default function TermsPage() {
  return (
    <div>
      <div className="rounded border border-amber-400 bg-amber-50 p-4">
        <p className="font-semibold text-amber-800">DRAFT: requires lawyer review before use</p>
        <p className="mt-1 text-amber-800">
          This terms of service is a draft written against what the product actually does today.
          It is not final, not reviewed by a lawyer, and not binding. Do not rely on it until a
          lawyer has reviewed it.
        </p>
      </div>
      <h1 className="mt-8 text-3xl font-bold">Terms of Service (Draft)</h1>
      <h2 className="mt-6 text-xl font-semibold">1. What SellerPilot AI is</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        SellerPilot AI is an agentic ecommerce operations platform for sellers on eBay, Amazon,
        and Shopify. It connects stores through official marketplace APIs and CSV import, runs
        eight agents that research products, optimize listings, track inventory and profit, and
        act only with seller approval.
      </p>
      <h2 className="mt-6 text-xl font-semibold">2. What the product does not do</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        The product does not scrape marketplaces, automate marketplace logins, extract cookies or
        sessions, or rotate proxies. It does not claim private competitor data, exact seven-day
        sold counts the APIs do not provide, or profit figures invented by a language model.
        Profit is calculated deterministically from stored data.
      </p>
      <h2 className="mt-6 text-xl font-semibold">3. Approvals and responsibility</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Publishing a listing, sending a message, refunding, cancelling, or changing an order needs
        human approval unless a narrow automation policy is explicitly configured. The seller
        remains responsible for what is published or sent from their stores, including prices and
        listing content.
      </p>
      <h2 className="mt-6 text-xl font-semibold">4. Plans and billing</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        Plans are defined by configurable limits. Prices are not set yet; no charge is made until
        prices are announced. Billing runs in Stripe test mode only during development.
      </p>
      <h2 className="mt-6 text-xl font-semibold">5. Availability</h2>
      <p className="mt-2 max-w-2xl text-slate-600">
        The product is in development, preparing for a closed beta. No uptime, support response
        time, or service level is promised in this draft.
      </p>
    </div>
  );
}
