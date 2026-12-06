import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { InstructionsPage } from "./InstructionsPage";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows both sets of instructions, read only", async () => {
  stubApi({
    "/api/instructions/queue": "# Running the queue instructions",
    "/api/instructions/claim": "# Working a claim instructions",
  });
  render(<InstructionsPage />);
  const queue = screen.getByRole("region", { name: "Running the queue" });
  const claim = screen.getByRole("region", { name: "Working a claim" });
  expect(
    await within(queue).findByText("# Running the queue instructions"),
  ).toBeDefined();
  expect(
    await within(claim).findByText("# Working a claim instructions"),
  ).toBeDefined();
  expect(screen.getByText(/Read only/)).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
});

it("says when instructions cannot be loaded", async () => {
  stubApi({ "/api/instructions/claim": "# Working a claim instructions" });
  render(<InstructionsPage />);
  const queue = screen.getByRole("region", { name: "Running the queue" });
  expect((await within(queue).findByRole("alert")).textContent).toBe(
    "These instructions could not be loaded.",
  );
});
