import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { ReadingPanel } from "./ReadingPanel";

afterEach(cleanup);

it("lists the sections the agent read", () => {
  render(
    <ReadingPanel
      sectionsRead={[
        {
          document: "claims_manual",
          number: "7",
          title: "Interpretation notes",
          read_at: "2026-12-06T09:00:00+00:00",
        },
        {
          document: "policy_wording",
          number: "5",
          title: "Baggage and Personal Effects",
          read_at: "2026-12-06T09:00:01+00:00",
        },
      ]}
    />,
  );
  expect(
    screen.getByText("Claims manual, 7. Interpretation notes"),
  ).toBeDefined();
  expect(
    screen.getByText("Policy wording, 5. Baggage and Personal Effects"),
  ).toBeDefined();
});

it("says when nothing has been read", () => {
  render(<ReadingPanel sectionsRead={[]} />);
  expect(screen.getByText("Nothing read yet.")).toBeDefined();
});
