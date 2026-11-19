import { expect, it } from "vitest";
import { formatDate, formatTime, humanize, money } from "./format";

it("formats money in US dollars", () => {
  expect(money(1250)).toBe("$1,250.00");
  expect(money(0)).toBe("$0.00");
});

it("formats dates and times", () => {
  expect(formatDate("2026-06-24")).toBe("Jun 24, 2026");
  expect(formatDate("2026-11-19T06:47:27+00:00")).toBe("Nov 19, 2026");
  expect(formatTime("2026-11-19T06:47:27+00:00")).toMatch(/^Nov 19, \d+:47:27/);
});

it("turns codes into labels", () => {
  expect(humanize("emergency_medical")).toBe("Emergency medical");
});
