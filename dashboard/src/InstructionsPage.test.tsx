import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { InstructionsPage } from "./InstructionsPage";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the agent's instructions, read only", async () => {
  stubApi({ "/api/instructions/claim": "# UnderCover Agent instructions" });
  render(<InstructionsPage />);
  expect(
    await screen.findByText("# UnderCover Agent instructions"),
  ).toBeDefined();
  expect(screen.getByText(/Read only/)).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
});

it("says when the instructions cannot be loaded", async () => {
  stubApi({});
  render(<InstructionsPage />);
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The instructions could not be loaded.",
  );
});
