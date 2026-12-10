"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  formatMoney,
  type FeeRule,
  type Organization,
  type Product,
  type ProfitCalculation,
} from "@/lib/api";

function toMinor(value: string): number | null {
  if (value.trim() === "") return null;
  const parsed = parseFloat(value);
  return Number.isNaN(parsed) ? null : Math.round(parsed * 100);
}

export default function ProfitPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [history, setHistory] = useState<ProfitCalculation[]>([]);
  const [feeRules, setFeeRules] = useState<FeeRule[]>([]);
  const [taxRateBps, setTaxRateBps] = useState(0);
  const [taxConfigured, setTaxConfigured] = useState(false);
  const [result, setResult] = useState<ProfitCalculation | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [productId, setProductId] = useState("");
  const [sellingPrice, setSellingPrice] = useState("");
  const [productCost, setProductCost] = useState("");
  const [marketplaceFee, setMarketplaceFee] = useState("");
  const [paymentFee, setPaymentFee] = useState("");
  const [shipping, setShipping] = useState("");
  const [fulfilment, setFulfilment] = useState("");
  const [packaging, setPackaging] = useState("");
  const [tax, setTax] = useState("");
  const [advertising, setAdvertising] = useState("");
  const [returnAllowance, setReturnAllowance] = useState("");
  const [provider, setProvider] = useState("");
  const [feeProvider, setFeeProvider] = useState("ebay");
  const [feeType, setFeeType] = useState("marketplace");
  const [feeName, setFeeName] = useState("");
  const [feePercent, setFeePercent] = useState("");
  const [feeFlat, setFeeFlat] = useState("");
  const [newTaxRate, setNewTaxRate] = useState("");
  const [fromCurrency, setFromCurrency] = useState("EUR");
  const [toCurrency, setToCurrency] = useState("USD");
  const [fxRate, setFxRate] = useState("");
  const [fxAmount, setFxAmount] = useState("");
  const [fxResult, setFxResult] = useState("");

  async function load(orgId: string) {
    const page = await api.listProducts(orgId, { limit: "100" });
    setProducts(page.data);
    if (page.data.length > 0 && !productId) setProductId(page.data[0].id);
    const historyPage = await api.profitHistory(orgId);
    setHistory(historyPage.data);
    setFeeRules(await api.listFeeRules(orgId));
    const tax = await api.getTaxConfig(orgId);
    setTaxRateBps(tax.rate_bps);
    setTaxConfigured(tax.configured);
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
        setError(err instanceof Error ? err.message : "Could not load profit data.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function calculate(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0 || !productId) return;
    const payload: Record<string, number | string | null> = {
      product_id: productId,
      selling_price_minor: toMinor(sellingPrice) ?? 0,
      product_cost_minor: toMinor(productCost) ?? 0,
      marketplace_fee_minor: toMinor(marketplaceFee),
      payment_fee_minor: toMinor(paymentFee),
      shipping_minor: toMinor(shipping),
      fulfilment_minor: toMinor(fulfilment),
      packaging_minor: toMinor(packaging),
      tax_minor: toMinor(tax),
      advertising_minor: toMinor(advertising),
      return_allowance_minor: toMinor(returnAllowance),
    };
    if (provider) payload.provider = provider;
    try {
      const calc = await api.calculateProfit(organizations[0].id, payload);
      setResult(calc);
      const historyPage = await api.profitHistory(organizations[0].id);
      setHistory(historyPage.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Calculation failed.");
    }
  }

  async function addFeeRule(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    try {
      const rule = await api.createFeeRule(organizations[0].id, {
        provider: feeProvider,
        fee_type: feeType,
        name: feeName,
        percent_bps: feePercent ? Math.round(parseFloat(feePercent) * 100) : 0,
        flat_minor: toMinor(feeFlat) ?? 0,
      });
      setFeeRules([...feeRules, rule]);
      setFeeName("");
      setFeePercent("");
      setFeeFlat("");
      setNotice("Fee rule saved. It applies when a calculation names the same provider and no explicit fee is given.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the fee rule.");
    }
  }

  async function saveTax(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    try {
      const tax = await api.setTaxConfig(organizations[0].id, Math.round(parseFloat(newTaxRate) * 100));
      setTaxRateBps(tax.rate_bps);
      setTaxConfigured(true);
      setNotice("Tax configuration saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the tax configuration.");
    }
  }

  async function saveRate(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    try {
      await api.createCurrencyRate(organizations[0].id, fromCurrency, toCurrency, fxRate);
      setNotice(`Exchange rate ${fromCurrency} to ${toCurrency} saved.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the exchange rate.");
    }
  }

  async function convert(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    try {
      const converted = await api.convertCurrency(organizations[0].id, toMinor(fxAmount) ?? 0, fromCurrency, toCurrency);
      setFxResult(`${formatMoney(converted.amount_minor, converted.currency_code)} at rate ${converted.rate}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Conversion is unavailable: no stored rate for this pair.");
    }
  }

  if (loading) return <p>Loading...</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold">Profit intelligence</h1>
      <p className="mt-2 text-slate-600">
        Every figure is a deterministic calculation from the inputs below, with the formula version and assumptions
        stored alongside it. No language model invents a profit figure. Amounts are entered in major currency units
        and stored in integer minor units.
      </p>
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Calculate profit</h2>
        {products.length === 0 ? (
          <p className="mt-2 text-slate-600">Add a product first, then calculate its profit.</p>
        ) : (
          <form onSubmit={calculate} className="mt-2 flex flex-wrap gap-2">
            <select className="rounded border px-3 py-2" value={productId} onChange={(e) => setProductId(e.target.value)}>
              {products.map((product) => (
                <option key={product.id} value={product.id}>
                  {product.name}
                </option>
              ))}
            </select>
            <input className="rounded border px-3 py-2" placeholder="Selling price" value={sellingPrice} onChange={(e) => setSellingPrice(e.target.value)} required />
            <input className="rounded border px-3 py-2" placeholder="Product cost" value={productCost} onChange={(e) => setProductCost(e.target.value)} required />
            <input className="rounded border px-3 py-2" placeholder="Marketplace fee" value={marketplaceFee} onChange={(e) => setMarketplaceFee(e.target.value)} />
            <input className="rounded border px-3 py-2" placeholder="Payment fee" value={paymentFee} onChange={(e) => setPaymentFee(e.target.value)} />
            <input className="rounded border px-3 py-2" placeholder="Shipping" value={shipping} onChange={(e) => setShipping(e.target.value)} />
            <input className="rounded border px-3 py-2" placeholder="Fulfilment" value={fulfilment} onChange={(e) => setFulfilment(e.target.value)} />
            <input className="rounded border px-3 py-2" placeholder="Packaging" value={packaging} onChange={(e) => setPackaging(e.target.value)} />
            <input className="rounded border px-3 py-2" placeholder="Tax" value={tax} onChange={(e) => setTax(e.target.value)} />
            <input className="rounded border px-3 py-2" placeholder="Advertising" value={advertising} onChange={(e) => setAdvertising(e.target.value)} />
            <input className="rounded border px-3 py-2" placeholder="Return allowance" value={returnAllowance} onChange={(e) => setReturnAllowance(e.target.value)} />
            <input className="rounded border px-3 py-2" placeholder="Provider for fee rules (optional)" value={provider} onChange={(e) => setProvider(e.target.value)} />
            <button className="rounded bg-brand-600 px-4 py-2 text-white">Calculate</button>
          </form>
        )}
      </section>

      {result ? (
        <section className="mt-6 rounded border p-4">
          <h2 className="text-lg font-semibold">Result (formula v{result.formula_version})</h2>
          <p className="mt-2 text-sm">
            Gross profit {formatMoney(result.gross_profit_minor, result.currency_code)} - net contribution{" "}
            {formatMoney(result.net_contribution_minor, result.currency_code)} - total cost{" "}
            {formatMoney(result.total_cost_minor, result.currency_code)} - margin{" "}
            {result.margin_percent === null ? "n/a" : `${result.margin_percent.toFixed(2)}%`} - ROI{" "}
            {result.roi_percent === null ? "n/a" : `${result.roi_percent.toFixed(2)}%`} - break-even{" "}
            {result.break_even_price_minor === null ? "unavailable" : formatMoney(result.break_even_price_minor, result.currency_code)}{" "}
            - minimum selling price{" "}
            {result.minimum_selling_price_minor === null ? "unavailable" : formatMoney(result.minimum_selling_price_minor, result.currency_code)}
            .
          </p>
          {result.assumptions.length > 0 ? (
            <div className="mt-2">
              <h3 className="font-semibold">Assumptions</h3>
              <ul className="mt-1 list-disc pl-5 text-sm text-slate-600">
                {result.assumptions.map((assumption) => (
                  <li key={assumption}>{assumption}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <p className="mt-2 text-sm text-slate-600">
            Inputs: {Object.entries(result.inputs)
              .filter(([, value]) => value !== null && value !== undefined)
              .map(([key, value]) => `${key} ${value}`)
              .join(", ")}
            . Calculated by {result.calculated_by} at {new Date(result.calculated_at).toLocaleString()}.
          </p>
        </section>
      ) : null}

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Calculation history ({history.length})</h2>
        {history.length === 0 ? (
          <p className="mt-2 text-slate-600">No calculations yet.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {history.slice(0, 10).map((calc) => (
              <li key={calc.id} className="rounded border p-3">
                Net {formatMoney(calc.net_contribution_minor, calc.currency_code)} on selling price{" "}
                {formatMoney(calc.selling_price_minor, calc.currency_code)} - margin{" "}
                {calc.margin_percent === null ? "n/a" : `${calc.margin_percent.toFixed(2)}%`} - formula v
                {calc.formula_version} - {new Date(calc.calculated_at).toLocaleString()}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Fee rules ({feeRules.length})</h2>
        <form onSubmit={addFeeRule} className="mt-2 flex flex-wrap gap-2">
          <select className="rounded border px-3 py-2" value={feeProvider} onChange={(e) => setFeeProvider(e.target.value)}>
            <option value="ebay">eBay</option>
            <option value="amazon">Amazon</option>
            <option value="shopify">Shopify</option>
          </select>
          <select className="rounded border px-3 py-2" value={feeType} onChange={(e) => setFeeType(e.target.value)}>
            <option value="marketplace">Marketplace</option>
            <option value="payment">Payment</option>
          </select>
          <input className="rounded border px-3 py-2" placeholder="Rule name" value={feeName} onChange={(e) => setFeeName(e.target.value)} required />
          <input className="rounded border px-3 py-2" placeholder="Percent, e.g. 13" value={feePercent} onChange={(e) => setFeePercent(e.target.value)} />
          <input className="rounded border px-3 py-2" placeholder="Flat amount, e.g. 0.30" value={feeFlat} onChange={(e) => setFeeFlat(e.target.value)} />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Add fee rule</button>
        </form>
        {feeRules.length === 0 ? (
          <p className="mt-2 text-slate-600">No fee rules configured. No fee rate is assumed: without a rule or an explicit fee, the fee is zero and recorded as an assumption.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {feeRules.map((rule) => (
              <li key={rule.id} className="rounded border p-3">
                {rule.name} - {rule.provider} {rule.fee_type} - {(rule.percent_bps / 100).toFixed(2)}% plus{" "}
                {formatMoney(rule.flat_minor, rule.currency_code)}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Tax configuration</h2>
        <p className="mt-2 text-sm text-slate-600">
          {taxConfigured ? `Current tax rate ${(taxRateBps / 100).toFixed(2)}%.` : "No tax rate configured. Tax is zero unless an explicit tax amount is given."}
        </p>
        <form onSubmit={saveTax} className="mt-2 flex flex-wrap gap-2">
          <input className="rounded border px-3 py-2" placeholder="Tax rate percent, e.g. 5" value={newTaxRate} onChange={(e) => setNewTaxRate(e.target.value)} required />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Save tax rate</button>
        </form>
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Currency conversion</h2>
        <p className="mt-2 text-sm text-slate-600">
          Conversion uses a stored rate only. Without a stored rate the conversion is unavailable, never estimated.
        </p>
        <form onSubmit={saveRate} className="mt-2 flex flex-wrap gap-2">
          <input className="rounded border px-3 py-2" placeholder="From, e.g. EUR" value={fromCurrency} onChange={(e) => setFromCurrency(e.target.value)} required />
          <input className="rounded border px-3 py-2" placeholder="To, e.g. USD" value={toCurrency} onChange={(e) => setToCurrency(e.target.value)} required />
          <input className="rounded border px-3 py-2" placeholder="Rate, e.g. 1.08" value={fxRate} onChange={(e) => setFxRate(e.target.value)} required />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Save rate</button>
        </form>
        <form onSubmit={convert} className="mt-2 flex flex-wrap gap-2">
          <input className="rounded border px-3 py-2" placeholder="Amount, e.g. 100" value={fxAmount} onChange={(e) => setFxAmount(e.target.value)} required />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Convert</button>
          {fxResult ? <span className="self-center text-sm">{fxResult}</span> : null}
        </form>
      </section>
    </div>
  );
}
