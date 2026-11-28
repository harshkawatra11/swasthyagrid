import "@testing-library/jest-dom/vitest";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { DraftCard, parserLabel } from "./DraftCard";
import { balanceAfter, writableLines, type RegisterDraft, type RegisterLine } from "./lib";

const line = (over: Partial<RegisterLine> = {}): RegisterLine => ({
  medicine_name: "Paracetamol",
  received: 120,
  issued: 30,
  wasted: 0,
  unit: "strip of 10 tablets",
  raw_span: "paracetamol 120 aaye 30 diye",
  confidence: 0.9,
  note: null,
  before: 60,
  after: 150,
  ...over,
});

const unknown = line({
  medicine_name: null,
  received: 20,
  issued: 0,
  raw_span: "azithromycin 20 aaye",
  note: "not in catalogue: azithromycin",
  before: null,
  after: null,
});

const draft: RegisterDraft = {
  draft_id: "d1",
  facility_id: "kota_phc_4",
  facility_name: "PHC Kota-4",
  lines: [line(), unknown],
  transcript: "Paracetamol ke 120 strip aaye, 30 diye",
  language: "hi-IN",
  parser: "rules",
  read_back: [],
};

function Harness({ onConfirm = vi.fn(), onDiscard = vi.fn(), initial = draft.lines }) {
  const [lines, setLines] = useState(initial);
  return <DraftCard draft={draft} lines={lines} busy={false} onChange={setLines} onConfirm={onConfirm} onDiscard={onDiscard} />;
}

afterEach(cleanup);

describe("DraftCard", () => {
  it("shows the heard sentence, balances, the parser and flags an unknown medicine", () => {
    render(<Harness />);
    expect(screen.getByText("Draft for PHC Kota-4")).toBeInTheDocument();
    expect(screen.getByText("Parsed by the built-in rules")).toBeInTheDocument();
    expect(screen.getByText("60")).toBeInTheDocument();
    expect(screen.getByText("150")).toBeInTheDocument();
    expect(screen.getByText("not in catalogue: azithromycin")).toBeInTheDocument();
    expect(screen.getByLabelText("Received for azithromycin 20 aaye")).toBeDisabled();
  });

  it("recomputes the new balance when a quantity is edited", () => {
    render(<Harness />);
    fireEvent.change(screen.getByLabelText("Issued for Paracetamol"), { target: { value: "80" } });
    expect(screen.getByText("100")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Issued for Paracetamol"), { target: { value: "900" } });
    expect(screen.getByText("0")).toBeInTheDocument();
  });

  it("confirms and discards", () => {
    const onConfirm = vi.fn();
    const onDiscard = vi.fn();
    render(<Harness onConfirm={onConfirm} onDiscard={onDiscard} />);
    fireEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
    fireEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(onConfirm).toHaveBeenCalledOnce();
    expect(onDiscard).toHaveBeenCalledOnce();
  });

  it("cannot confirm when nothing is writable", () => {
    render(<Harness initial={[unknown]} />);
    expect(screen.getByRole("button", { name: "Confirm and save" })).toBeDisabled();
  });
});

describe("register helpers", () => {
  it("floors the balance at zero and keeps unknown balances empty", () => {
    expect(balanceAfter(line({ issued: 500 }))).toBe(0);
    expect(balanceAfter(unknown)).toBeNull();
  });

  it("writes only catalogue lines with a quantity", () => {
    expect(writableLines([line(), unknown, line({ received: 0, issued: 0 })])).toHaveLength(1);
  });

  it("names the model when it parsed the entry", () => {
    expect(parserLabel("llm:Sarvam 105B (fallback)")).toBe("Parsed by Sarvam 105B (fallback)");
  });
});
