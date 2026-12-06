import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { RunPanel } from "./RunPanel";
import { finishedRun, run, stubApi } from "./testing";
import { FOLLOW_WORK_MS } from "./usePolled";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("says when there is no run yet", async () => {
  stubApi({ "/api/runs/latest": null });
  render(<RunPanel />);
  expect(await screen.findByText("No run yet.")).toBeDefined();
});

it("shows the to-do list with each item's status", async () => {
  stubApi({ "/api/runs/latest": run });
  render(<RunPanel />);
  const list = await screen.findByRole("list", { name: "To-do list" });
  const items = within(list).getAllByRole("listitem");
  expect(items.map((item) => item.textContent)).toEqual([
    "DoneCLM-1001: trip delay, $420.00",
    "In progressCLM-1002: baggage, $1,150.00",
    "To doCLM-1003: emergency medical, $3,800.00",
    "Left for a handlerCLM-1004: passport, $250.00",
  ]);
  expect(screen.getByText(/capped at 5 claims\. Running\./)).toBeDefined();
});

it("shows the summary once the run is finished", async () => {
  stubApi({ "/api/runs/latest": finishedRun });
  render(<RunPanel />);
  expect(await screen.findByText("Four claims worked.")).toBeDefined();
  expect(screen.getByText(/Finished/)).toBeDefined();
});

it("says while the agent is still planning", async () => {
  stubApi({ "/api/runs/latest": { ...run, todos: [] } });
  render(<RunPanel />);
  expect(
    await screen.findByText("The agent is planning its to-do list."),
  ).toBeDefined();
});

it("ticks items off as the agent works", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let current = run;
  stubApi({ "/api/runs/latest": () => current });
  render(<RunPanel />);
  await screen.findByText("CLM-1002: baggage, $1,150.00");
  expect(screen.getAllByText("Done")).toHaveLength(1);
  current = {
    ...run,
    todos: run.todos.map((todo) =>
      todo.number === 2 ? { ...todo, status: "done" } : todo,
    ),
  };
  await vi.advanceTimersByTimeAsync(FOLLOW_WORK_MS);
  await waitFor(() => {
    expect(screen.getAllByText("Done")).toHaveLength(2);
  });
});

it("says when the run cannot be loaded", async () => {
  stubApi({});
  render(<RunPanel />);
  expect(await screen.findByText("The run could not be loaded.")).toBeDefined();
});
