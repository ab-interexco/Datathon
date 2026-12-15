import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { ApiError, unlockEditing } from "../lib/api";
import { useT } from "../lib/i18n";

interface Props {
  /** Message from the API that led here (e.g. a refused write), shown as is. */
  message?: string;
  onClose: () => void;
  onUnlocked: () => void | Promise<void>;
}

/** "Unlock editing" dialog of the online demo (D-064): team passcode -> POST /api/unlock. */
export function UnlockDialog({ message, onClose, onUnlocked }: Props) {
  const { t, text, apiMsg } = useT();
  const [code, setCode] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const before = useRef<Element | null>(null);

  useEffect(() => {
    before.current = document.activeElement;
    inputRef.current?.focus();
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
      if (before.current instanceof HTMLElement) before.current.focus();
    };
  }, []);

  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
      return;
    }
    if (e.key !== "Tab") return;
    // keep the keyboard inside the dialog
    const items = Array.from(
      boxRef.current?.querySelectorAll<HTMLElement>("button:not([disabled]), input:not([disabled]), [href]") ?? [],
    );
    if (!items.length) return;
    const first = items[0]!;
    const last = items[items.length - 1]!;
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setError(null);
    if (!code.trim()) {
      setError(t("Please type the team passcode."));
      inputRef.current?.focus();
      return;
    }
    setBusy(true);
    try {
      await unlockEditing(code);
      await onUnlocked();
    } catch (err) {
      setError(err instanceof ApiError ? err.fields.passcode || err.message : text("genericError"));
      inputRef.current?.focus();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        ref={boxRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="unlock-title"
        aria-describedby="unlock-text"
        onKeyDown={onKey}
        className="flex w-full max-w-[460px] flex-col gap-4 rounded-panel border border-line bg-card p-7 shadow-xl"
      >
        <h2 id="unlock-title" className="m-0 text-[22px] font-extrabold">
          {t("Unlock editing")}
        </h2>
        <p id="unlock-text" className="m-0 text-[15px] leading-relaxed text-ink-body">
          {t("On the online demo anyone can look. To start a check, import a file or save a decision, type the team passcode.")}{" "}
          {t("Changes made online are temporary.")}
        </p>
        {message && (
          <p className="m-0 rounded-xl bg-chip px-4 py-3 text-sm" role="status">
            {apiMsg(message)}
          </p>
        )}
        <form onSubmit={submit} className="flex flex-col gap-3" noValidate>
          <label htmlFor="unlock-code" className="text-sm font-semibold">
            {t("Team passcode")}
          </label>
          <div className="flex gap-2">
            <input
              ref={inputRef}
              id="unlock-code"
              type={show ? "text" : "password"}
              autoComplete="current-password"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? "unlock-error" : undefined}
              className="min-h-[48px] min-w-0 flex-1 rounded-xl border border-field bg-card px-4 text-base"
            />
            <button
              type="button"
              className="btn-secondary min-h-[48px] px-4 text-sm"
              aria-pressed={show}
              onClick={() => setShow((v) => !v)}
            >
              {show ? t("Hide") : t("Show")}
            </button>
          </div>
          {error && (
            <p id="unlock-error" role="alert" className="m-0 text-sm font-semibold text-accent">
              {error}
            </p>
          )}
          <div className="flex flex-wrap gap-3 pt-1">
            <button type="submit" className="btn-primary" disabled={busy}>
              {busy ? t("Checking…") : t("Unlock editing")}
            </button>
            <button type="button" className="btn-secondary" onClick={onClose}>
              {t("Cancel")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
