import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Run } from "./api";
import { RunPanel } from "./RunPanel";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const run: Run = {
  run_id: 1,
  cap: 5,
  started_at: "2026-12-06T09:00:00+00:00",
  finished_at: null,
  summary: null,
  todos: [
    { number: 1, content: "CLM-1001: trip delay", status: "done" },
    { number: 2, content: "CLM-1002: baggage", status: "in_progress" },
    { number: 3, content: "CLM-1003: medical", status: "to_do" },
    { number: 4, content: "CLM-1004: passport", status: "left_for_handler" },
  ],
};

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
    "DoneCLM-1001: trip delay",
    "In progressCLM-1002: baggage",
    "To doCLM-1003: medical",
    "Left for a handlerCLM-1004: passport",
  ]);
  expect(screen.getByText(/capped at 5 claims\. Running\./)).toBeDefined();
});

it("shows the summary once the run is finished", async () => {
  stubApi({
    "/api/runs/latest": {
      ...run,
      finished_at: "2026-12-06T09:10:00+00:00",
      summary: "Four claims worked.",
    },
  });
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
  await screen.findByText("CLM-1002: baggage");
  expect(screen.getAllByText("Done")).toHaveLength(1);
  current = {
    ...run,
    todos: run.todos.map((todo) =>
      todo.number === 2 ? { ...todo, status: "done" } : todo,
    ),
  };
  await vi.advanceTimersByTimeAsync(2000);
  await waitFor(() => {
    expect(screen.getAllByText("Done")).toHaveLength(2);
  });
});

it("says when the run cannot be loaded", async () => {
  stubApi({});
  render(<RunPanel />);
  expect(await screen.findByText("The run could not be loaded.")).toBeDefined();
});
