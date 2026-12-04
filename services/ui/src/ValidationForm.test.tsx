import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import ValidationForm from "./ValidationForm";

afterEach(() => {
  cleanup();
  delete window.__CONFIG__;
  vi.unstubAllGlobals();
});

test("signs in and renders authenticated SSE from the runtime API", async () => {
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode("event: run_started\n\nevent: ver"));
      controller.enqueue(encoder.encode('dict\ndata: {"data":{"verdict":"GO"}}\n\nevent: done\n\n'));
      controller.close();
    },
  });
  const fetch = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: "test-token" })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ profile_version: 1 })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ run_id: "test-run" }), { status: 202 }))
    .mockResolvedValueOnce(new Response(stream));
  vi.stubGlobal("fetch", fetch);
  window.__CONFIG__ = { API_BASE_URL: "/test-api/" };

  render(<ValidationForm />);
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "student@example.com" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "test-password" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  fireEvent.change(await screen.findByLabelText("Title"), { target: { value: "Test" } });
  fireEvent.change(screen.getByLabelText("Your idea"), { target: { value: "A test idea" } });
  fireEvent.click(screen.getByRole("button", { name: "Validate" }));

  expect(await screen.findByText(/"verdict": "GO"/)).toBeTruthy();
  expect(screen.getByText("run_started")).toBeTruthy();
  expect(screen.getByText("done")).toBeTruthy();
  expect(fetch).toHaveBeenCalledWith("/test-api/runs/test-run/events", expect.objectContaining({
    headers: { Authorization: "Bearer test-token", Accept: "text/event-stream" },
  }));
});
