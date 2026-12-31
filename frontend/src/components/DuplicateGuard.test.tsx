import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useSaveExpense } from "./DuplicateGuard";

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const match = { id: "1", merchant: "DMart", amount: 512.5, date: "2026-11-05", reason: "similar", message: "The amount matches." };
const fetchMock = vi.fn();
let result: unknown;

function Harness() {
  const { save, dialog } = useSaveExpense();
  return <><button onClick={() => { save({ amount: 512.5 }).then((r) => { result = r; }, (e) => { result = e; }); }}>go</button>{dialog}</>;
}
const sent = (i: number) => JSON.parse(fetchMock.mock.calls[i][1].body);

describe("useSaveExpense", () => {
  beforeEach(() => {
    result = undefined;
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    HTMLDialogElement.prototype.showModal = function () { this.open = true; };
    HTMLDialogElement.prototype.close = function () { this.open = false; };
  });
  afterEach(() => vi.unstubAllGlobals());

  it("saves straight away when nothing matches", async () => {
    fetchMock.mockResolvedValueOnce(json(201, { id: "2" }));
    render(<Harness />);
    fireEvent.click(screen.getByText("go"));
    await waitFor(() => expect(result).toEqual({ id: "2" }));
    expect(sent(0).check_duplicates).toBe(true);
  });

  it("asks first, and saves only after a yes", async () => {
    fetchMock.mockResolvedValueOnce(json(409, { detail: "x", code: "possible_duplicate", duplicates: [match] }))
      .mockResolvedValueOnce(json(201, { id: "3" }));
    render(<Harness />);
    fireEvent.click(screen.getByText("go"));
    expect(await screen.findByText(/DMart, ₹512.50 on 05 Nov 2026 is already in your ledger/)).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText("Save anyway"));
    await waitFor(() => expect(result).toEqual({ id: "3" }));
    expect(sent(1).check_duplicates).toBeUndefined();
  });

  it("saves nothing after a no", async () => {
    fetchMock.mockResolvedValueOnce(json(409, { detail: "x", code: "possible_duplicate", duplicates: [match] }));
    render(<Harness />);
    fireEvent.click(screen.getByText("go"));
    fireEvent.click(await screen.findByText("Don't save"));
    await waitFor(() => expect(result).toBeNull());
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("passes on other conflicts, such as a receipt that is already saved", async () => {
    fetchMock.mockResolvedValueOnce(json(409, { detail: "This receipt is already saved" }));
    render(<Harness />);
    fireEvent.click(screen.getByText("go"));
    await waitFor(() => expect(result).toBeInstanceOf(Error));
  });
});
