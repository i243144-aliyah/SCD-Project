import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  delete window.__CONFIG__;
  vi.unstubAllGlobals();
});

test("shows the readiness response from the runtime API URL", async () => {
  window.__CONFIG__ = { API_BASE_URL: "/gateway-test/" };
  const fetchReady = vi.fn().mockResolvedValue(
    new Response(JSON.stringify({ status: "ready" }), { status: 200 }),
  );
  vi.stubGlobal("fetch", fetchReady);

  render(<App />);

  expect(screen.getByRole("heading", { name: "Idea Validator" })).toBeTruthy();
  expect(await screen.findByText("Gateway ready")).toBeTruthy();
  expect(fetchReady).toHaveBeenCalledWith("/gateway-test/ready", {
    signal: expect.any(AbortSignal),
  });
});
