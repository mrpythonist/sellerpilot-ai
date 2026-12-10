"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";

function VerifyEmailInner() {
  const params = useSearchParams();
  const [message, setMessage] = useState("Verifying...");
  useEffect(() => {
    const token = params.get("token") || "";
    if (!token) {
      setMessage("No verification token was provided.");
      return;
    }
    api
      .verifyEmail(token)
      .then(() => setMessage("Your email is verified. You can now log in."))
      .catch((err) => setMessage(err instanceof Error ? err.message : "Verification failed."));
  }, [params]);
  return (
    <div className="max-w-md">
      <h1 className="text-2xl font-bold">Email verification</h1>
      <p className="mt-4">{message}</p>
      <p className="mt-4">
        <a className="underline" href="/login">Log in</a>
      </p>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense>
      <VerifyEmailInner />
    </Suspense>
  );
}
