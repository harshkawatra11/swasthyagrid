"use client";

import { KeyRound } from "lucide-react";
import useSWR from "swr";
import { fetchJson } from "@/lib/api/base";

export interface SpeechStatus {
  speech: { stt: string; tts: string }[];
  llm: string[];
  parser: string;
}

export function useSpeechStatus() {
  return useSWR<SpeechStatus>("/api/v1/register/status", (path: string) => fetchJson<SpeechStatus>(path), {
    shouldRetryOnError: false,
  });
}

/** Shown when the server has no speech key, before or during a session. */
export function SpeechKeyNotice({ keySet }: { keySet?: boolean }) {
  const { data } = useSpeechStatus();
  const missing = keySet === false || (keySet === undefined && data !== undefined && data.speech?.length === 0);
  if (!missing) return null;
  return (
    <p
      role="status"
      className="flex items-center gap-2 rounded-md border border-border-strong bg-surface-2 px-3 py-2 text-[12px] text-text"
    >
      <KeyRound size={14} className="shrink-0 text-muted" aria-hidden />
      Speech key not set: typed questions still work. Set GNANI_API_KEY or SARVAM_API_KEY on the server.
    </p>
  );
}
