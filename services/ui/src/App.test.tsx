import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  delete window.__CONFIG__;
  vi.unstubAllGlobals();
  window.location.hash = "";
  sessionStorage.clear();
});

test("renders login page when not authenticated", () => {
  window.location.hash = "";
  render(<App />);
  expect(screen.getByRole("heading", { name: "Idea Validator" })).toBeTruthy();
});

test("redirects to login when not authenticated and hash is set", () => {
  window.location.hash = "#/profile";
  render(<App />);
  expect(window.location.hash).toBe("#/");
});
