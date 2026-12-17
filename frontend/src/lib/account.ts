"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

export const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export type Account = { id: string; email: string; role: string; permissions: string[] };
export type Profile = { id: string; display_name: string; avatar: "orbit" | "comet" | "nova" | "eclipse";
  languages: string[]; genres: string[]; age_limit: "all" | "teen" | "adult"; has_pin: boolean };
export type DeviceSession = { id: string; device: string; created_at: string; expires_at: string; current: boolean };

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function rawRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const response = await fetch(`${api}/api/v1${path}`, { ...options, headers, credentials: "include", cache: "no-store" });
  if (!response.ok) {
    let message = "The request could not be completed.";
    try {
      const body = await response.json() as { detail?: unknown };
      if (typeof body.detail === "string") message = body.detail;
    } catch { /* Keep the generic error for non-JSON responses. */ }
    throw new ApiError(response.status, message);
  }
  return response.json() as Promise<T>;
}

let pendingRefresh: Promise<Account | null> | null = null;

export async function sessionAccount(): Promise<Account | null> {
  try { return await rawRequest<Account>("/auth/me"); }
  catch (error) { if (!(error instanceof ApiError) || error.status !== 401) throw error; }
  if (pendingRefresh) return pendingRefresh;
  const rotate = async () => {
    // Another tab may have already rotated the cookies while this tab waited.
    try { return await rawRequest<Account>("/auth/me"); }
    catch (error) { if (!(error instanceof ApiError) || error.status !== 401) throw error; }
    try { return await rawRequest<Account>("/auth/refresh", { method: "POST" }); }
    catch (error) { if (error instanceof ApiError && error.status === 401) return null; throw error; }
  };
  pendingRefresh = Promise.resolve(typeof navigator !== "undefined" && navigator.locks
    ? navigator.locks.request("cinevora-session-refresh", rotate) : rotate()).finally(() => { pendingRefresh = null; });
  return pendingRefresh;
}

export async function accountRequest<T>(path: string, options: RequestInit = {}, authenticated = true): Promise<T> {
  try { return await rawRequest<T>(path, options); }
  catch (error) {
    if (!authenticated || !(error instanceof ApiError) || error.status !== 401 || !(await sessionAccount())) throw error;
    return rawRequest<T>(path, options);
  }
}

export const jsonRequest = (method: string, data?: unknown): RequestInit => ({ method, ...(data === undefined ? {} : { body: JSON.stringify(data) }) });
export const accountKey = ["account"] as const;

type Selection = { accountId: string | null; profileId: string | null; hydrated: boolean;
  select: (accountId: string, profileId: string) => void; clear: () => void; markHydrated: () => void };
export const useProfileSelection = create<Selection>()(persist((set) => ({
  accountId: null, profileId: null, hydrated: false,
  select: (accountId, profileId) => set({ accountId, profileId }),
  clear: () => set({ accountId: null, profileId: null }),
  markHydrated: () => set({ hydrated: true }),
}), { name: "cinevora:profile-selection", partialize: ({ accountId, profileId }) => ({ accountId, profileId, hydrated: false }),
  onRehydrateStorage: () => (state) => state?.markHydrated() }));
