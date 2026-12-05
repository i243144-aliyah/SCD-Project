import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import ApprovalModal from "./ApprovalModal";

afterEach(cleanup);

test("shows estimate and calls approve", () => {
  const approve = vi.fn();
  const decline = vi.fn();
  render(<ApprovalModal estimate="$0.05" onApprove={approve} onDecline={decline} />);
  expect(screen.getByText("$0.05")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Approve" }));
  expect(approve).toHaveBeenCalledOnce();
});

test("calls decline", () => {
  const approve = vi.fn();
  const decline = vi.fn();
  render(<ApprovalModal estimate="$0.10" onApprove={approve} onDecline={decline} />);
  fireEvent.click(screen.getByRole("button", { name: "Decline" }));
  expect(decline).toHaveBeenCalledOnce();
});
