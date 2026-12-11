"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type Organization, type SupportRequest } from "@/lib/api";

const CATEGORIES = ["billing", "account", "store_connection", "agents", "bug", "feature", "refund", "dispute", "legal", "other"];

export default function SupportPage() {
  const router = useRouter();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [requests, setRequests] = useState<SupportRequest[]>([]);
  const [selected, setSelected] = useState<SupportRequest | null>(null);
  const [subject, setSubject] = useState("");
  const [category, setCategory] = useState("bug");
  const [body, setBody] = useState("");
  const [replyBody, setReplyBody] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(orgId: string) {
    const items = await api.listSupportRequests(orgId);
    setRequests(items);
    if (selected) {
      const updated = items.find((item) => item.id === selected.id);
      if (updated) setSelected(updated);
    }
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
        setError(err instanceof Error ? err.message : "Could not load support requests.");
        setLoading(false);
        if (err instanceof Error && err.message.toLowerCase().includes("token")) {
          router.push("/login");
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function submit() {
    if (organizations.length === 0) return;
    setError("");
    setNotice("");
    try {
      const created = await api.createSupportRequest(organizations[0].id, subject, category, body);
      setRequests([created, ...requests]);
      setSubject("");
      setBody("");
      setNotice(
        created.status === "escalated"
          ? "Your request was escalated at once because refund, dispute, and legal cases are sensitive. It will not be auto-answered."
          : "Your request was submitted.",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit the request.");
    }
  }

  async function reply() {
    if (organizations.length === 0 || !selected) return;
    setError("");
    try {
      const updated = await api.replySupportRequest(organizations[0].id, selected.id, replyBody);
      setSelected(updated);
      setRequests(requests.map((item) => (item.id === updated.id ? updated : item)));
      setReplyBody("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send the reply.");
    }
  }

  if (loading) return <p>Loading support...</p>;
  if (organizations.length === 0) {
    return (
      <div>
        <h1 className="text-3xl font-bold">Support</h1>
        <p className="mt-4 max-w-2xl text-slate-600">Create an organization first, then submit a support request.</p>
      </div>
    );
  }

  return (
    <div>
      <h1 className="text-3xl font-bold">Support</h1>
      <p className="mt-4 max-w-2xl text-slate-600">
        Submit a support request and track its status. Refund, dispute, and legal requests are
        escalated at once and never auto-answered. There is no support team yet, so requests wait
        for an owner or admin of your organization to reply; this page is the record, not a
        promise of a response time.
      </p>
      {error && <p className="mt-4 text-red-600">{error}</p>}
      {notice && <p className="mt-4 text-green-700">{notice}</p>}
      <div className="mt-6 max-w-2xl">
        <h2 className="text-xl font-semibold">New request</h2>
        <label className="mt-3 block">
          <span className="text-sm text-slate-600">Subject</span>
          <input className="mt-1 w-full rounded border px-2 py-1" value={subject} onChange={(e) => setSubject(e.target.value)} />
        </label>
        <label className="mt-3 block">
          <span className="text-sm text-slate-600">Category</span>
          <select className="mt-1 w-full rounded border px-2 py-1" value={category} onChange={(e) => setCategory(e.target.value)}>
            {CATEGORIES.map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </select>
        </label>
        <label className="mt-3 block">
          <span className="text-sm text-slate-600">What happened</span>
          <textarea className="mt-1 w-full rounded border px-2 py-1" rows={4} value={body} onChange={(e) => setBody(e.target.value)} />
        </label>
        <button className="mt-3 rounded bg-brand-600 px-4 py-2 text-white" onClick={submit} disabled={!subject.trim()}>
          Submit request
        </button>
      </div>
      <h2 className="mt-10 text-xl font-semibold">Your requests</h2>
      {requests.length === 0 && <p className="mt-3 text-slate-600">No support requests yet.</p>}
      <ul className="mt-3 max-w-2xl space-y-3">
        {requests.map((item) => (
          <li key={item.id} className="rounded border p-4">
            <button className="text-left font-semibold text-brand-600 underline" onClick={() => setSelected(item)}>
              {item.subject}
            </button>
            <p className="mt-1 text-slate-600">
              {item.category} - {item.status} - priority {item.priority}
            </p>
          </li>
        ))}
      </ul>
      {selected && (
        <div className="mt-6 max-w-2xl rounded border p-4">
          <h3 className="font-semibold">{selected.subject}</h3>
          <p className="mt-2 text-slate-600">{selected.body}</p>
          <div className="mt-4 space-y-2">
            {selected.replies.map((reply) => (
              <p key={reply.id} className="rounded bg-slate-50 p-2 text-slate-600">
                {reply.is_staff ? "Staff: " : "You: "}{reply.body}
              </p>
            ))}
          </div>
          <label className="mt-4 block">
            <span className="text-sm text-slate-600">Reply</span>
            <textarea className="mt-1 w-full rounded border px-2 py-1" rows={3} value={replyBody} onChange={(e) => setReplyBody(e.target.value)} />
          </label>
          <button className="mt-2 rounded bg-brand-600 px-3 py-1 text-white" onClick={reply} disabled={!replyBody.trim()}>
            Send reply
          </button>
        </div>
      )}
    </div>
  );
}
