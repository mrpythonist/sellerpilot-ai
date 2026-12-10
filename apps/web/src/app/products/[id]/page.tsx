"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  api,
  formatMoney,
  type DuplicateCandidate,
  type Organization,
  type ProductDetail,
  type SupplierMatch,
} from "@/lib/api";

export default function ProductDetailPage() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const productId = params.id;
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [duplicates, setDuplicates] = useState<DuplicateCandidate[]>([]);
  const [matches, setMatches] = useState<SupplierMatch[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [variantName, setVariantName] = useState("");
  const [variantSku, setVariantSku] = useState("");
  const [variantPrice, setVariantPrice] = useState("");
  const [imageUrl, setImageUrl] = useState("");

  async function load(orgId: string) {
    setProduct(await api.getProduct(orgId, productId));
    setDuplicates(await api.listDuplicates(orgId, productId));
    setMatches(await api.listSupplierMatches(orgId, productId));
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
        setError(err instanceof Error ? err.message : "Could not load the product.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router, productId]);

  async function merge(duplicateId: string) {
    if (organizations.length === 0) return;
    try {
      await api.mergeProduct(organizations[0].id, productId, duplicateId);
      setNotice("Duplicate merged into this product.");
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Merge failed.");
    }
  }

  async function addVariant(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    try {
      await api.createVariant(organizations[0].id, productId, {
        name: variantName,
        sku: variantSku || undefined,
        price_minor: variantPrice ? Math.round(parseFloat(variantPrice) * 100) : undefined,
      });
      setVariantName("");
      setVariantSku("");
      setVariantPrice("");
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add the variant.");
    }
  }

  async function addImage(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    try {
      await api.addProductImage(organizations[0].id, productId, imageUrl);
      setImageUrl("");
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add the image.");
    }
  }

  async function uploadImage(event: React.FormEvent) {
    event.preventDefault();
    if (organizations.length === 0) return;
    const input = document.getElementById("image-file") as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (!file) {
      setError("Choose an image file first.");
      return;
    }
    try {
      const result = await api.uploadProductImage(organizations[0].id, productId, file);
      setNotice(
        result.hashable
          ? "Image uploaded and hashed for similarity matching."
          : "Image uploaded, but it could not be hashed, so similarity matching is unavailable for it.",
      );
      await load(organizations[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    }
  }

  if (loading) return <p>Loading...</p>;
  if (!product) return <p>Product not found.</p>;

  return (
    <div>
      <a className="text-brand-600 underline" href="/products">
        Back to products
      </a>
      <h1 className="mt-2 text-2xl font-bold">{product.name}</h1>
      <p className="mt-2 text-slate-600">
        {product.description || "No description stored."}
        {product.sku ? ` SKU ${product.sku}.` : ""}
        {product.brand ? ` Brand ${product.brand}.` : ""}
        {product.category ? ` Category ${product.category}.` : ""}
        {product.gtin ? ` GTIN ${product.gtin}.` : ""}
        {` Status ${product.status}.`}
      </p>
      {notice ? <p className="mt-4 text-sm text-green-700">{notice}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-600">{error}</p> : null}

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Duplicate candidates ({duplicates.length})</h2>
        {duplicates.length === 0 ? (
          <p className="mt-2 text-slate-600">No duplicate candidates found for this product.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {duplicates.map((candidate) => (
              <li key={candidate.product_id} className="rounded border p-3">
                {candidate.name} - {candidate.reason} (score {candidate.score})
                <button
                  className="ml-3 rounded bg-brand-600 px-3 py-1 text-white"
                  onClick={() => merge(candidate.product_id)}
                >
                  Merge into this product
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Variants ({product.variants.length})</h2>
        <form onSubmit={addVariant} className="mt-2 flex flex-wrap gap-2">
          <input className="rounded border px-3 py-2" placeholder="Variant name" value={variantName} onChange={(e) => setVariantName(e.target.value)} required />
          <input className="rounded border px-3 py-2" placeholder="SKU (optional)" value={variantSku} onChange={(e) => setVariantSku(e.target.value)} />
          <input className="rounded border px-3 py-2" placeholder="Price, e.g. 19.99" value={variantPrice} onChange={(e) => setVariantPrice(e.target.value)} />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Add variant</button>
        </form>
        {product.variants.length === 0 ? (
          <p className="mt-2 text-slate-600">No variants yet.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {product.variants.map((variant) => (
              <li key={variant.id} className="rounded border p-3">
                {variant.name}
                {variant.sku ? ` - SKU ${variant.sku}` : ""}
                {variant.price_minor !== null ? ` - ${formatMoney(variant.price_minor, variant.currency_code)}` : ""}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Images ({product.images.length})</h2>
        <form onSubmit={addImage} className="mt-2 flex flex-wrap gap-2">
          <input className="rounded border px-3 py-2" placeholder="Image URL" value={imageUrl} onChange={(e) => setImageUrl(e.target.value)} required />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Add image URL</button>
        </form>
        <form onSubmit={uploadImage} className="mt-2 flex flex-wrap gap-2">
          <input id="image-file" type="file" accept="image/*" className="rounded border px-3 py-2" />
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Upload image</button>
        </form>
        <p className="mt-2 text-sm text-slate-600">
          Uploaded images are hashed with a deterministic average hash for similarity matching. Image uploads are
          limited to 5 MB.
        </p>
        {product.images.length === 0 ? (
          <p className="mt-2 text-slate-600">No images yet.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {product.images.map((image) => (
              <li key={image.id} className="rounded border p-3">
                {image.url || image.file_name || "Stored image"}
                {image.average_hash ? ` - hash ${image.average_hash}` : " - not hashed"}
                {image.is_primary ? " - primary" : ""}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Supplier matches ({matches.length})</h2>
        {matches.length === 0 ? (
          <p className="mt-2 text-slate-600">
            No supplier matches. Matches are computed from stored supplier records by GTIN, SKU, or title similarity.
          </p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {matches.map((match) => (
              <li key={`${match.supplier_id}-${match.supplier_product_id}`} className="rounded border p-3">
                {match.supplier_product_name} - {match.match_type} (confidence {match.match_confidence})
                {match.price_minor !== null ? ` - ${formatMoney(match.price_minor, match.currency_code)}` : ""}
                {match.stock_quantity !== null ? ` - stock ${match.stock_quantity}` : ""}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Inventory</h2>
        {product.inventory.length === 0 ? (
          <p className="mt-2 text-slate-600">No inventory levels stored for this product.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {product.inventory.map((level) => (
              <li key={level.store_id} className="rounded border p-3">
                Store {level.store_id.slice(0, 8)} - on hand {level.quantity_on_hand}, available{" "}
                {level.quantity_available}, reserved {level.quantity_reserved}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Change history ({product.history.length})</h2>
        {product.history.length === 0 ? (
          <p className="mt-2 text-slate-600">No changes recorded yet.</p>
        ) : (
          <ul className="mt-2 space-y-2 text-sm">
            {product.history.map((row, index) => (
              <li key={index} className="rounded border p-3">
                {row.field_name}: {row.old_value || "empty"} to {row.new_value || "empty"} ({row.source},{" "}
                {new Date(row.created_at).toLocaleString()})
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
