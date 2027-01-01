import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { ToastProvider } from "../components/Toast";
import { api } from "../lib/api";
import type { RecurringRule } from "../lib/types";
import Recurring from "./Recurring";

vi.mock("../lib/api", async (original) => ({ ...await original<typeof import("../lib/api")>(), api: vi.fn() }));
const call = vi.mocked(api);
const paused: RecurringRule = { id: "r1", merchant: "Gym", amount: 900, category: "Health", payment_mode: "UPI", notes: "",
  every: "month", next_date: "2020-01-31", active: false };

beforeEach(() => {
  call.mockReset();
  call.mockImplementation(async (_path: string, o?: { method?: string }) => (o?.method ? paused : [paused]));
  render(<MemoryRouter><ToastProvider><Recurring /></ToastProvider></MemoryRouter>);
});
const sent = (method: string) => call.mock.calls.map(([, o]) => o as { method?: string; json?: object }).filter((o) => o?.method === method).map((o) => o.json);

test("editing a paused one does not send its old date, which the server would refuse", async () => {
  fireEvent.click(await screen.findByRole("button", { name: "Edit Gym" }));
  fireEvent.change(screen.getByLabelText("Amount (₹)"), { target: { value: "950" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(sent("PATCH")).toHaveLength(1));
  expect(sent("PATCH")[0]).toMatchObject({ amount: 950, every: "month" });
  expect(sent("PATCH")[0]).not.toHaveProperty("next_date");
});

test("resume, and delete only after the question", async () => {
  fireEvent.click(await screen.findByRole("button", { name: "Resume Gym" }));
  await waitFor(() => expect(sent("PATCH")).toEqual([{ active: true }]));
  fireEvent.click(screen.getByRole("button", { name: "Delete Gym" }));
  expect(sent("DELETE")).toHaveLength(0);
});
