"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Mic } from "lucide-react";
import { useSWRConfig } from "swr";
import { Select } from "@/components/ds/Select";
import { useSpeechStatus } from "@/components/voice/SpeechKeyNotice";
import { useFacilities } from "@/lib/api/hooks";
import { VoiceClient } from "@/lib/voice/client";
import { DraftCard } from "./DraftCard";
import {
  commitDraft,
  draftFromText,
  useRegisterHistory,
  type CommitResult,
  type RegisterDraft,
  type RegisterLine,
} from "./lib";

const EXAMPLES = [
  "Paracetamol ke 120 strip aaye, 30 diye",
  "ORS 40 sachet received, 25 issued, 3 expired",
  "Metformin ke 50 strip aaye, 20 diye",
];

export function RegisterView() {
  const [client] = useState(() => new VoiceClient());
  const voice = useSyncExternalStore(client.subscribe, client.getSnapshot, client.getSnapshot);
  const facilities = useFacilities("all");
  // PHCs and CHCs both keep a register; PHCs are listed first, so one is the default.
  const centres = [...(facilities.data?.facilities ?? [])].sort((a, b) => Number(b.type === "PHC") - Number(a.type === "PHC"));
  const [picked, setPicked] = useState<string>("");
  const facilityId = picked || centres[0]?.id || "";
  const status = useSpeechStatus();
  const history = useRegisterHistory(facilityId);
  const { mutate } = useSWRConfig();

  const [typed, setTyped] = useState("");
  const [draft, setDraft] = useState<RegisterDraft | null>(null);
  const [lines, setLines] = useState<RegisterLine[]>([]);
  const [saved, setSaved] = useState<CommitResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const held = useRef(false);
  // The socket state keeps its last draft and result, so each is applied only once.
  const seen = useRef<{ draft?: string; result?: string }>({});

  useEffect(() => () => client.stop(), [client]);

  const show = (next: RegisterDraft | null) => {
    setDraft(next);
    setLines(next?.lines ?? []);
  };

  const afterSave = (result: CommitResult) => {
    setSaved(result);
    show(null);
    // Stock, risk and recommendations changed: refresh every cached view.
    void mutate(() => true);
  };

  // Drafts and spoken confirmations arrive on the voice socket.
  useEffect(
    () =>
      client.subscribe(() => {
        const { registerDraft, registerResult } = client.getSnapshot();
        if (registerDraft && registerDraft.draft_id !== seen.current.draft) {
          seen.current.draft = registerDraft.draft_id;
          setDraft(registerDraft);
          setLines(registerDraft.lines);
          setSaved(null);
        }
        if (registerResult && registerResult.draft_id !== seen.current.result) {
          seen.current.result = registerResult.draft_id;
          setDraft(null);
          setSaved(registerResult);
          void mutate(() => true);
        }
      }),
    [client, mutate],
  );

  async function micDown() {
    if (!facilityId) return;
    held.current = true;
    const { status: link } = client.getSnapshot();
    if (link !== "connected" && link !== "connecting") {
      client.stop();
      await client.start({ register: facilityId, mode: "ptt", language: "auto" });
    }
    if (held.current) client.pttDown();
  }

  function micUp() {
    held.current = false;
    client.pttUp();
  }

  async function sendTyped(text: string) {
    if (!text.trim() || !facilityId) return;
    setBusy(true);
    setError(null);
    try {
      const next = await draftFromText(facilityId, text.trim());
      setSaved(null);
      show(next);
      setTyped("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not read that entry");
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (!draft) return;
    setBusy(true);
    setError(null);
    try {
      afterSave(await commitDraft(draft.draft_id, lines));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save the entry");
    } finally {
      setBusy(false);
    }
  }

  const speech = status.data?.speech ?? [];
  const live = [...voice.lines].reverse().find((l) => l.speaker === "officer")?.text;
  const message = error ?? voice.errorMessage;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="eyebrow">Command</p>
          <h1 className="text-[18px] font-semibold leading-tight text-text">Voice register</h1>
          <p className="text-[13px] text-muted">Speak the day’s stock register in Hindi, Hinglish or English.</p>
        </div>
        <Select
          ariaLabel="Facility"
          value={facilityId}
          placeholder="Choose a PHC or CHC"
          onValueChange={(id) => {
            client.stop();
            show(null);
            setSaved(null);
            setPicked(id);
          }}
          options={centres.map((f) => ({ value: f.id, label: f.name }))}
        />
      </div>

      <p role="status" className="rounded-md border border-border bg-surface-1 px-3 py-2 text-[12px] text-text">
        {!status.data
          ? status.error
            ? "The backend is not reachable."
            : "Checking providers"
          : speech.length === 0
            ? "Speech key not set: typed entries still work."
            : `Speech: ${voice.stack?.stt ?? speech[0].stt}${speech.length > 1 ? " (Sarvam fallback ready)" : ""}.`}
        {status.data && ` Parser: ${status.data.llm.length ? `${status.data.llm[0]}, rules as fallback` : "built-in rules (no model key set)"}.`}
      </p>

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
        <div className="flex flex-col gap-3 lg:col-span-4">
          <div className="flex flex-col items-center gap-2 rounded-md border border-border bg-surface-1 p-4">
            <button
              type="button"
              aria-label="Hold to speak the register"
              disabled={!facilityId || (status.data !== undefined && speech.length === 0)}
              onPointerDown={() => void micDown()}
              onPointerUp={micUp}
              onPointerLeave={micUp}
              onKeyDown={(e) => {
                if (e.key === " " && !e.repeat) void micDown();
              }}
              onKeyUp={(e) => {
                if (e.key === " ") micUp();
              }}
              className="flex h-28 w-28 select-none items-center justify-center rounded-full bg-brand text-bg active:scale-95 disabled:opacity-40"
              style={{ touchAction: "none" }}
            >
              <Mic size={44} aria-hidden />
            </button>
            <p className="text-[13px] font-medium text-text">Hold to talk</p>
            <p aria-live="polite" className="min-h-5 text-center text-[13px] text-muted">
              {voice.caption ?? live ?? (voice.status === "connected" ? "Listening when held" : "")}
            </p>
          </div>

          <form
            className="rounded-md border border-border bg-surface-1 p-3"
            onSubmit={(e) => {
              e.preventDefault();
              void sendTyped(typed);
            }}
          >
            <label htmlFor="register-text" className="eyebrow">
              Or type the same sentence
            </label>
            <div className="mt-1 flex gap-2">
              <input
                id="register-text"
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                placeholder={EXAMPLES[0]}
                className="h-9 min-w-0 flex-1 rounded-md border border-border bg-surface-2 px-2 text-[13px] text-text"
              />
              <button
                type="submit"
                disabled={busy || !typed.trim() || !facilityId}
                className="h-9 rounded-md border border-border px-3 text-[13px] text-text hover:bg-surface-2 disabled:opacity-40"
              >
                Read it
              </button>
            </div>
            <ul className="mt-2 flex flex-col gap-1">
              {EXAMPLES.map((x) => (
                <li key={x}>
                  <button type="button" onClick={() => setTyped(x)} className="text-left text-[12px] text-muted hover:text-text">
                    “{x}”
                  </button>
                </li>
              ))}
            </ul>
          </form>
        </div>

        <div className="flex flex-col gap-3 lg:col-span-8">
          {message && (
            <p role="alert" className="rounded-md border border-border-strong bg-surface-2 px-3 py-2 text-[12px] text-text">
              {message}
            </p>
          )}
          {draft && (
            <DraftCard
              draft={draft}
              lines={lines}
              busy={busy}
              onChange={(next) => {
                setLines(next);
                client.sendRegisterLines(draft.draft_id, next);
              }}
              onConfirm={() => void confirm()}
              onDiscard={() => {
                client.sendRegisterDiscard(draft.draft_id);
                show(null);
              }}
            />
          )}
          {saved && (
            <p role="status" className="rounded-md border border-border-strong bg-surface-1 px-4 py-3 text-[13px] text-text">
              Saved for {saved.facility_name}. Facility risk: <strong>{saved.risk_before}</strong> to{" "}
              <strong>{saved.risk_after}</strong>. The Command Centre now shows the new balances.
            </p>
          )}

          <section aria-label="Today's entries" className="rounded-md border border-border bg-surface-1">
            <h2 className="border-b border-border px-4 py-2 text-[14px] font-semibold text-text">Today’s entries</h2>
            {history.data?.entries.length ? (
              <ul className="max-h-72 overflow-y-auto">
                {history.data.entries.map((entry) => (
                  <li key={entry.draft_id} className="border-b border-border px-4 py-2 text-[12px] text-text last:border-0">
                    {entry.lines.map((l) => (
                      <span key={l.medicine_name} className="mr-4 inline-block">
                        <strong>{l.medicine_name}</strong> {l.before} to {l.after}
                      </span>
                    ))}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-4 py-4 text-[12px] text-muted">No entries yet for this facility.</p>
            )}
          </section>
        </div>
      </div>
      <p className="text-[11px] text-muted">Stock figures are simulated demo data.</p>
    </div>
  );
}
