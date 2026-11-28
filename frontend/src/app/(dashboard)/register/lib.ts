import useSWR from "swr";
import { fetchJson } from "@/lib/api/base";
import type { CommitResult, RegisterDraft, RegisterLine } from "@/lib/voice/protocol";

export type { CommitResult, RegisterDraft, RegisterLine };

const BASE = "/api/v1/register";
/** A model parse can take longer than a plain read. */
const TIMEOUT_MS = 20000;

export const draftFromText = (facilityId: string, transcript: string) =>
  fetchJson<RegisterDraft>(`${BASE}/draft`, {
    method: "POST",
    body: JSON.stringify({ facility_id: facilityId, transcript }),
    timeoutMs: TIMEOUT_MS,
  });

export const commitDraft = (draftId: string, lines: RegisterLine[]) =>
  fetchJson<CommitResult>(`${BASE}/commit`, {
    method: "POST",
    body: JSON.stringify({ draft_id: draftId, lines }),
    timeoutMs: TIMEOUT_MS,
  });

export function useRegisterHistory(facilityId: string | undefined) {
  return useSWR<{ entries: CommitResult[] }>(
    facilityId ? `${BASE}/history?facility_id=${encodeURIComponent(facilityId)}` : null,
    (path: string) => fetchJson<{ entries: CommitResult[] }>(path),
  );
}

export function balanceAfter(line: RegisterLine): number | null {
  if (line.before === null) return null;
  return Math.max(0, line.before + line.received - line.issued - line.wasted);
}

/** Only catalogue lines with a quantity are written. */
export function writableLines(lines: RegisterLine[]): RegisterLine[] {
  return lines.filter((l) => l.medicine_name && (l.received || l.issued || l.wasted));
}

export function setQuantity(
  lines: RegisterLine[],
  index: number,
  field: "received" | "issued" | "wasted",
  raw: string,
): RegisterLine[] {
  const value = Math.min(100000, Math.max(0, Math.trunc(Number(raw)) || 0));
  return lines.map((l, i) => {
    if (i !== index) return l;
    const next = { ...l, [field]: value };
    return { ...next, after: balanceAfter(next) };
  });
}
