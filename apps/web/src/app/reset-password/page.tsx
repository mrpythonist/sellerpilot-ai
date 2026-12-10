"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function ResetPasswordInner() {
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");

  async function requestReset(event: React.FormEvent) {
    event.preventDefault();
    await fetch(`${API_URL}/api/v1/auth/request-password-reset`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    });
    setMessage("If an account exists for this email, a reset link has been sent.");
  }

  async function reset(event: React.FormEvent) {
    event.preventDefault();
    const response = await fetch(`${API_URL}/api/v1/auth/reset-password`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token, new_password: password }),
    });
    const body = await response.json().catch(() => ({}));
    setMessage(response.ok ? "Password has been reset. Log in with the new password." : body?.error?.message || "Reset failed.");
  }

  if (token) {
    return (
      <div className="max-w-md">
        <h1 className="text-2xl font-bold">Set a new password</h1>
        <form onSubmit={reset} className="mt-6 flex flex-col gap-4">
          <label className="flex flex-col gap-1">
            New password (at least 12 characters)
            <input className="rounded border px-3 py-2" type="password" required minLength={12} value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <button className="rounded bg-brand-600 px-4 py-2 text-white">Reset password</button>
        </form>
        {message ? <p className="mt-4">{message}</p> : null}
      </div>
    );
  }

  return (
    <div className="max-w-md">
      <h1 className="text-2xl font-bold">Reset your password</h1>
      <form onSubmit={requestReset} className="mt-6 flex flex-col gap-4">
        <label className="flex flex-col gap-1">
          Email
          <input className="rounded border px-3 py-2" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <button className="rounded bg-brand-600 px-4 py-2 text-white">Send reset link</button>
      </form>
      {message ? <p className="mt-4">{message}</p> : null}
    </div>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense>
      <ResetPasswordInner />
    </Suspense>
  );
}
