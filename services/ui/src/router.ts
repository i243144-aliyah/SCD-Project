/** Minimal hash-based router with param support — no external dependencies. */

import { useCallback, useSyncExternalStore } from "react";

function getHash(): string {
  return window.location.hash.slice(1) || "/";
}

const listeners = new Set<() => void>();

function subscribe(cb: () => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

window.addEventListener("hashchange", () => {
  for (const cb of listeners) cb();
});

export function useRoute(): string {
  return useSyncExternalStore(subscribe, getHash, getHash);
}

export function navigate(path: string): void {
  window.location.hash = path;
}

export function useNavigate(): (path: string) => void {
  return useCallback((path: string) => navigate(path), []);
}

export interface RouteMatch {
  path: string;
  params: Record<string, string>;
}

export function matchRoute(hash: string, pattern: string): Record<string, string> | null {
  const hashParts = hash.split("/").filter(Boolean);
  const patternParts = pattern.split("/").filter(Boolean);
  if (hashParts.length !== patternParts.length) return null;
  const params: Record<string, string> = {};
  for (let i = 0; i < patternParts.length; i++) {
    if (patternParts[i].startsWith(":")) {
      params[patternParts[i].slice(1)] = hashParts[i];
    } else if (patternParts[i] !== hashParts[i]) {
      return null;
    }
  }
  return params;
}
