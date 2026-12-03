import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import ValidationForm from "./ValidationForm";

afterEach(() => {
  cleanup();
  delete window.__CONFIG__;
  vi.unstubAllGlobals();
});

test("shows streamed progress and the verdict from the runtime API", async () => {
  class TestStream extends EventTarget {
    close = vi.fn();
  }
  const stream = new TestStream();
  const connect = vi.fn(function () { return stream; });
  vi.stubGlobal("EventSource", connect);
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
    new Response(JSON.stringify({ run_id: "test-run" }), { status: 202 }),
  ));
  window.__CONFIG__ = { API_BASE_URL: "/test-api/" };

  render(<ValidationForm />);
  fireEvent.change(screen.getByLabelText("Your idea"), { target: { value: "A test idea" } });
  fireEvent.click(screen.getByRole("button", { name: "Validate" }));

  await waitFor(() => expect(connect).toHaveBeenCalledWith("/test-api/runs/test-run/events"));
  act(() => stream.dispatchEvent(new MessageEvent("run_started")));
  expect(screen.getByText("run_started")).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Verdict" })).toBeNull();

  act(() => {
    stream.dispatchEvent(new MessageEvent("verdict", { data: '{"data":{"verdict":"GO"}}' }));
    stream.dispatchEvent(new MessageEvent("done"));
  });
  expect(screen.getByText(/"verdict": "GO"/)).toBeTruthy();
  expect(screen.getByText("done")).toBeTruthy();
  expect(stream.close).toHaveBeenCalledOnce();
});
