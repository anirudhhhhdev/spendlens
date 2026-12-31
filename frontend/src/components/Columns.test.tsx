import { beforeAll, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { Columns } from "./Columns";
import { niceScale } from "../lib/scale";
import { detailsToBody, detailsToDraft } from "../lib/draft";

beforeAll(() => { vi.stubGlobal("ResizeObserver", class { observe() { /* fixed size */ } disconnect() { /* nothing */ } }); });

const data = [["2026-10", 1200, 3], ["2026-11", 0, 0], ["2026-12", 450.5, 1]].map(([key, total, count]) =>
  ({ key: String(key), tick: String(key), label: `Month ${key}`, total: Number(total), count: Number(count) }));

it("reads and opens columns with the keyboard", () => {
  const pick = vi.fn();
  render(<Columns data={data} label="Spending by month" onPick={pick} />);
  const chart = screen.getByRole("group");
  fireEvent.keyDown(chart, { key: "End" });
  expect(screen.getByText("Month 2026-12: ₹450.50, 1 purchases")).toBeTruthy();
  fireEvent.keyDown(chart, { key: "Enter" });
  expect(pick).toHaveBeenCalledWith(data[2]);
  fireEvent.keyDown(chart, { key: "ArrowLeft" });
  fireEvent.keyDown(chart, { key: "Enter" }); // an empty month opens nothing
  expect(pick).toHaveBeenCalledTimes(1);
});

it("draws no bar for zero", () => {
  const { container } = render(<Columns data={data} label="x" onPick={() => undefined} />);
  expect(container.querySelectorAll("path")).toHaveLength(2);
});

it("covers the largest value with round steps", () => {
  expect(niceScale(36_000)).toEqual({ max: 40_000, ticks: [0, 10_000, 20_000, 30_000, 40_000] });
  expect(niceScale(0).max).toBeGreaterThan(0);
});

it("bill details survive the form unchanged, and empty ones are left out", () => {
  const details = { bill_no: "A-1", cgst: 7.36, round_off: -0.22 };
  expect(detailsToBody(detailsToDraft(details))).toEqual(details);
  expect(detailsToBody({ gstin: "  ", sgst: "", cgst: "abc" })).toEqual({});
});
