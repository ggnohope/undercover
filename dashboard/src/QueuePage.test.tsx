import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { QueuePage } from "./QueuePage";
import { queueClaims, stubApi } from "./testing";
import { QUEUE_MS } from "./usePolled";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("lists the claims with their status, decision and payout", async () => {
  stubApi({ "/api/claims": queueClaims, "/api/runs/latest": null });
  render(<QueuePage />);
  const row = (await screen.findByText("CLM-1002")).closest("tr");
  if (!row) throw new Error("CLM-1002 has no row");
  expect(within(row).getByText("Tom Becker")).toBeDefined();
  expect(within(row).getByText("Baggage")).toBeDefined();
  expect(within(row).getAllByText("$1,150.00")).toHaveLength(2);
  expect(within(row).getByText("Jul 2, 2026")).toBeDefined();
  expect(within(row).getByText("Waiting for sign-off")).toBeDefined();
  expect(within(row).getByText("Approved")).toBeDefined();
  expect(screen.getByText("Emergency medical")).toBeDefined();
  expect(screen.getByText("3 claims, refreshed every 5 seconds")).toBeDefined();
});

it("counts the claims in each status", async () => {
  stubApi({ "/api/claims": queueClaims, "/api/runs/latest": null });
  render(<QueuePage />);
  expect((await screen.findByTestId("count-waiting")).textContent).toBe("1");
  expect(screen.getByTestId("count-in_progress").textContent).toBe("0");
  expect(screen.getByTestId("count-awaiting_sign_off").textContent).toBe("1");
  expect(screen.getByTestId("count-decided").textContent).toBe("1");
});

it("links each claim to its page", async () => {
  stubApi({ "/api/claims": queueClaims, "/api/runs/latest": null });
  render(<QueuePage />);
  const link = await screen.findByRole("link", { name: "CLM-1001" });
  expect(link.getAttribute("href")).toBe("#/claims/CLM-1001");
});

it("refreshes the queue every 5 seconds", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = stubApi({
    "/api/claims": queueClaims,
    "/api/runs/latest": null,
  });
  const claimsCalls = () =>
    fetchMock.mock.calls.filter(([path]) => path === "/api/claims").length;
  render(<QueuePage />);
  await screen.findByText("CLM-1001");
  expect(claimsCalls()).toBe(1);
  await vi.advanceTimersByTimeAsync(QUEUE_MS);
  expect(claimsCalls()).toBe(2);
});

it("shows the current run above the claims", async () => {
  stubApi({ "/api/claims": queueClaims, "/api/runs/latest": null });
  render(<QueuePage />);
  expect(
    await screen.findByRole("region", { name: "Current run" }),
  ).toBeDefined();
  expect(await screen.findByText("No run yet.")).toBeDefined();
});

it("says when the claims cannot be loaded", async () => {
  stubApi({});
  render(<QueuePage />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "The claims could not be loaded.",
  );
});
