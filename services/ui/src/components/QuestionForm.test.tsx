import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import QuestionForm from "./QuestionForm";

afterEach(cleanup);

test("displays question and submits answer", () => {
  const onSubmit = vi.fn();
  render(<QuestionForm question="What platform?" onSubmit={onSubmit} />);
  expect(screen.getByText("What platform?")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Your answer"), { target: { value: "Web app" } });
  fireEvent.click(screen.getByRole("button", { name: "Submit answer" }));
  expect(onSubmit).toHaveBeenCalledWith("Web app");
});

test("submit disabled when empty", () => {
  render(<QuestionForm question="What platform?" onSubmit={() => {}} />);
  expect(screen.getByRole("button", { name: "Submit answer" }).hasAttribute("disabled")).toBe(true);
});
