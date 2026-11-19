import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { queueClaims, stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function navigate(hash: string) {
  act(() => {
    window.location.hash = hash;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
}

it("shows the queue first", async () => {
  stubApi({ "/api/claims": queueClaims });
  render(<App />);
  expect(screen.getByRole("heading", { name: "Claims queue" })).toBeDefined();
  expect(await screen.findByText("CLM-1001")).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Queue" }).getAttribute("aria-current"),
  ).toBe("page");
});

it("moves between pages with the links", async () => {
  stubApi({
    "/api/claims": queueClaims,
    "/api/instructions": "Decide claims.",
  });
  render(<App />);
  navigate("#/instructions");
  expect(
    screen.getByRole("heading", { name: "Agent instructions" }),
  ).toBeDefined();
  expect(await screen.findByText("Decide claims.")).toBeDefined();
  navigate("#/");
  expect(screen.getByRole("heading", { name: "Claims queue" })).toBeDefined();
});
