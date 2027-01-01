import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import App from "../App";
import { api } from "../lib/api";
import { AuthProvider } from "../lib/auth";

vi.mock("../lib/api", async (original) => ({ ...await original<typeof import("../lib/api")>(), api: vi.fn() }));
const call = vi.mocked(api);
let available = true;

beforeEach(() => {
  available = true;
  call.mockReset();
  call.mockImplementation(async (path: string) =>
    path === "/api/auth/options" ? { password_reset: available } : path === "/api/auth/forgot-password" ? { ok: true, valid_minutes: 30 } : { ok: true });
});

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<BrowserRouter><AuthProvider><App /></AuthProvider></BrowserRouter>);
}
const sentTo = (path: string) => call.mock.calls.filter(([p]) => p === path).map(([, o]) => (o as { json: unknown }).json);

test("from sign in to the emailed link, keeping the typed email", async () => {
  open("/login");
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "asha@example.com" } });
  fireEvent.click(await screen.findByRole("link", { name: "Forgot your password?" }));
  fireEvent.click(await screen.findByRole("button", { name: "Email me a link" }));
  expect(await screen.findByRole("heading", { name: "Check your email" })).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("If asha@example.com has an account");
  expect(sentTo("/api/auth/forgot-password")).toEqual([{ email: "asha@example.com" }]);
});

test("the sign-in page says so when reset is not available", async () => {
  available = false;
  open("/login");
  expect(await screen.findByText(/no password reset by email yet/)).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Forgot your password?" })).toBeNull();
});

test("the emailed link: token leaves the address bar, passwords must match, then back to sign in", async () => {
  open("/reset-password#token=abc123");
  const first = await screen.findByLabelText(/^New password/);
  await waitFor(() => expect(window.location.href).not.toContain("abc123"));
  const again = screen.getByLabelText("The same password again");
  fireEvent.change(first, { target: { value: "newpass123" } });
  fireEvent.change(again, { target: { value: "newpass124" } });
  fireEvent.click(screen.getByRole("button", { name: "Save new password" }));
  expect(screen.getByRole("alert")).toHaveTextContent("not the same");
  expect(sentTo("/api/auth/reset-password")).toEqual([]);
  fireEvent.change(again, { target: { value: "newpass123" } });
  fireEvent.click(screen.getByRole("button", { name: "Save new password" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Your password is changed");
  expect(sentTo("/api/auth/reset-password")).toEqual([{ token: "abc123", new_password: "newpass123" }]);
});

test("a link without its token explains itself", async () => {
  open("/reset-password");
  expect(await screen.findByText(/This link is not complete/)).toBeInTheDocument();
});
