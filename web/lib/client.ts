import { UI } from "./copy";
import { useQuery } from "@tanstack/react-query";
import type { Site } from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function apiUrl(path: string, params?: URLSearchParams | Record<string, string | undefined | null>): string {
  const query = new URLSearchParams();
  if (params) {
    const entries = params instanceof URLSearchParams ? Array.from(params.entries()) : Object.entries(params);
    for (const [k, v] of entries) if (v !== undefined && v !== null && v !== "") query.set(k, String(v));
  }
  return query.size ? path + (path.includes("?") ? "&" : "?") + query : path;
}

export async function request<T>(path: string, init?: RequestInit & { params?: URLSearchParams | Record<string, string | undefined | null> }): Promise<T> {
  const { params, ...rest } = init ?? {};
  let res: Response;
  try {
    res = await fetch(apiUrl(path, params), {
      ...rest,
      headers: { ...(rest.body ? { "Content-Type": "application/json" } : {}), ...rest.headers },
    });
  } catch {
    throw new ApiError(0, UI.serverUnreachable);
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      if (j?.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {}
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function useSites() {
  return useQuery({ queryKey: ["sites"], queryFn: () => request<Site[]>("/api/sites"), staleTime: 60_000 });
}
