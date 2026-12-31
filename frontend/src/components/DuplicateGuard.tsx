import { useRef, useState, type ReactNode } from "react";
import { api, ApiError } from "../lib/api";
import type { Duplicate, Expense } from "../lib/types";
import { dateLabel, inr } from "../lib/format";
import { ConfirmDialog } from "./ConfirmDialog";

/** The matches in a "this looks like a duplicate" answer, or null for any other error. */
function duplicatesIn(e: unknown): Duplicate[] | null {
  const data = e instanceof ApiError && e.status === 409 ? (e.data as { code?: string; duplicates?: Duplicate[] }) : null;
  return data?.code === "possible_duplicate" && data.duplicates?.length ? data.duplicates : null;
}

export const describe = (d: Duplicate) => `${d.merchant}, ${inr(d.amount)} on ${dateLabel(d.date)} is already in your ledger. ${d.message}`;

/** Saves an expense; when it looks like one that is already there, asks first. Resolves to null if the user says no. */
export function useSaveExpense(): { save: (body: object) => Promise<Expense | null>; dialog: ReactNode } {
  const [found, setFound] = useState<Duplicate[]>([]);
  const answer = useRef<((yes: boolean) => void) | null>(null);

  function reply(yes: boolean) {
    answer.current?.(yes);
    answer.current = null;
    setFound([]);
  }

  async function save(body: object) {
    try {
      return await api<Expense>("/api/expenses", { method: "POST", json: { ...body, check_duplicates: true } });
    } catch (e) {
      const matches = duplicatesIn(e);
      if (!matches) throw e;
      setFound(matches);
      const yes = await new Promise<boolean>((resolve) => { answer.current = resolve; });
      return yes ? api<Expense>("/api/expenses", { method: "POST", json: body }) : null;
    }
  }

  const dialog = (
    <ConfirmDialog calm open={found.length > 0} title="Is this a second purchase?" body={found[0] ? describe(found[0]) : ""}
      confirmLabel="Save anyway" cancelLabel="Don't save" onConfirm={() => reply(true)} onCancel={() => reply(false)} />
  );
  return { save, dialog };
}
