import { act, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { WakeBanner } from "./WakeBanner";

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

it("explains the wait after 3 seconds and disappears when the server answers", async () => {
  vi.useFakeTimers();
  let up = false;
  vi.stubGlobal("fetch", vi.fn(async () => {
    if (!up) throw new TypeError("asleep");
    return new Response("{}", { headers: { "Content-Type": "application/json" } });
  }));
  render(<WakeBanner />);
  await act(() => vi.advanceTimersByTimeAsync(2500));
  expect(screen.queryByRole("status")).not.toBeInTheDocument(); // a warm server shows nothing
  await act(() => vi.advanceTimersByTimeAsync(1000));
  expect(screen.getByRole("status")).toHaveTextContent("Waking up the free server, this can take up to a minute…");
  up = true;
  await act(() => vi.advanceTimersByTimeAsync(3500));
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});
