import { act, fireEvent, render, screen } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { ToastProvider } from "../components/Toast";
import Expenses from "./Expenses";

vi.mock("../lib/api", async (original) => ({
  ...await original<typeof import("../lib/api")>(),
  api: vi.fn(async (path: string) => path.includes("/merchants") ? [{ merchant: "Uber", count: 1 }]
    : path.includes("recent") ? [] : { items: [], total: 0, total_amount: 0, page: 1, limit: 25, pages: 1 }),
}));

beforeEach(() => window.history.replaceState(null, "", "/app/expenses?merchant=Uber&category=Travel"));

test("two quick filter changes both count, even before the page has drawn the first", async () => {
  render(<BrowserRouter><ToastProvider><Expenses /></ToastProvider></BrowserRouter>);
  const clear = await screen.findByRole("button", { name: "Clear filters" });
  const month = screen.getByRole("combobox", { name: "Month" });
  await act(async () => {
    fireEvent.click(clear);
    fireEvent.change(month, { target: { value: "all" } });
  });
  expect(window.location.search).toBe("?month=all");
});
