"use client";

import { AlertTriangle, Check, X } from "lucide-react";
import { balanceAfter, setQuantity, writableLines, type RegisterDraft, type RegisterLine } from "./lib";

const FIELDS = [
  { key: "received", label: "Received" },
  { key: "issued", label: "Issued" },
  { key: "wasted", label: "Wasted" },
] as const;

export function parserLabel(parser: string): string {
  return parser.startsWith("llm:") ? `Parsed by ${parser.slice(4)}` : "Parsed by the built-in rules";
}

export function DraftCard({
  draft,
  lines,
  busy,
  onChange,
  onConfirm,
  onDiscard,
}: {
  draft: RegisterDraft;
  lines: RegisterLine[];
  busy: boolean;
  onChange: (lines: RegisterLine[]) => void;
  onConfirm: () => void;
  onDiscard: () => void;
}) {
  const writable = writableLines(lines).length;
  return (
    <section aria-label="Draft entry" className="rounded-md border border-border-strong bg-surface-1">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-2">
        <h2 className="text-[14px] font-semibold text-text">Draft for {draft.facility_name}</h2>
        <span className="text-[12px] text-muted">{parserLabel(draft.parser)}</span>
      </header>
      <p className="px-4 pt-2 text-[12px] text-muted">Heard: “{draft.transcript}”</p>
      {lines.length === 0 ? (
        <p className="px-4 py-4 text-[13px] text-text">No stock lines were heard. Say the entry again.</p>
      ) : (
        <div className="overflow-x-auto px-4 py-2">
          <table className="w-full text-[13px] text-text">
            <thead>
              <tr className="text-left text-[11px] uppercase tracking-wide text-muted">
                <th className="py-1 pr-2 font-medium">Medicine</th>
                {FIELDS.map((f) => (
                  <th key={f.key} className="px-1 font-medium">
                    {f.label}
                  </th>
                ))}
                <th className="px-2 text-right font-medium">Before</th>
                <th className="pl-2 text-right font-medium">After</th>
              </tr>
            </thead>
            <tbody>
              {lines.map((line, i) => {
                const unknown = line.medicine_name === null;
                const name = line.medicine_name ?? line.raw_span;
                return (
                  <tr key={`${draft.draft_id}-${i}`} className="border-t border-border align-top">
                    <td className="py-1.5 pr-2">
                      <span className={unknown ? "font-semibold text-risk-critical" : "font-medium"}>{name}</span>
                      {line.unit && <span className="block text-[11px] text-faint">{line.unit}</span>}
                      {line.note && (
                        <span className="flex items-center gap-1 text-[11px] text-risk-critical">
                          <AlertTriangle size={11} aria-hidden />
                          {line.note}
                        </span>
                      )}
                    </td>
                    {FIELDS.map((f) => (
                      <td key={f.key} className="px-1 py-1.5">
                        <input
                          type="number"
                          min={0}
                          inputMode="numeric"
                          aria-label={`${f.label} for ${name}`}
                          disabled={unknown}
                          value={line[f.key]}
                          onChange={(e) => onChange(setQuantity(lines, i, f.key, e.target.value))}
                          className="num h-8 w-20 rounded-md border border-border bg-surface-2 px-2 text-right disabled:opacity-40"
                        />
                      </td>
                    ))}
                    <td className="num px-2 py-1.5 text-right text-muted">{line.before ?? "-"}</td>
                    <td className="num py-1.5 pl-2 text-right font-semibold">{balanceAfter(line) ?? "-"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <footer className="flex flex-wrap items-center gap-2 border-t border-border px-4 py-2">
        <button
          type="button"
          onClick={onConfirm}
          disabled={busy || writable === 0}
          className="inline-flex h-10 items-center gap-2 rounded-md bg-brand px-4 text-[13px] font-semibold text-bg disabled:opacity-40"
        >
          <Check size={15} aria-hidden />
          {busy ? "Saving" : "Confirm and save"}
        </button>
        <button
          type="button"
          onClick={onDiscard}
          disabled={busy}
          className="inline-flex h-10 items-center gap-2 rounded-md border border-border px-4 text-[13px] text-text hover:bg-surface-2"
        >
          <X size={15} aria-hidden />
          Discard
        </button>
        <span className="text-[12px] text-muted">Nothing is written until you confirm. You can also say “haan, confirm”.</span>
      </footer>
    </section>
  );
}
