"use client";

import { UserRound } from "lucide-react";
import { useAccount } from "./AppProviders";

export function AccountLink({ className }: { className?: string }) {
  const { data } = useAccount();
  return <><a href="/account" className={className} aria-label={data ? "Your account" : "Sign in or create an account"}>
    <UserRound size={16} /><span>{data ? "Account" : "Sign in"}</span>
  </a>{data?.permissions.includes("platform:manage") && <a className={className} href="/admin">Admin</a>}</>;
}
