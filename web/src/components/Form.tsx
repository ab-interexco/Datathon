import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";

/** Shared form pieces: a visible label on every field, the error under it (role=alert), 44 px targets. */

export const inputCls = (bad?: boolean) =>
  `min-h-[44px] w-full rounded-[10px] border bg-card px-3 py-2.5 text-base text-ink disabled:bg-page ${bad ? "border-accent" : "border-field"}`;

interface FieldProps {
  id: string;
  label: ReactNode;
  hint?: ReactNode;
  error?: string | null;
  className?: string;
}

function Wrap({ id, label, hint, error, className, children }: FieldProps & { children: ReactNode }) {
  return (
    <div className={`flex min-w-0 flex-col gap-1 ${className ?? ""}`}>
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      {children}
      {hint && !error && (
        <span id={`${id}-hint`} className="text-xs text-ink-muted">
          {hint}
        </span>
      )}
      {error && (
        <span id={`${id}-error`} role="alert" className="text-[13px] font-semibold text-accent">
          {error}
        </span>
      )}
    </div>
  );
}

const described = (id: string, hint?: ReactNode, error?: string | null) =>
  error ? `${id}-error` : hint ? `${id}-hint` : undefined;

export function TextField({
  id,
  label,
  hint,
  error,
  className,
  ...rest
}: FieldProps & Omit<InputHTMLAttributes<HTMLInputElement>, "id">) {
  return (
    <Wrap id={id} label={label} hint={hint} error={error} className={className}>
      <input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={described(id, hint, error)}
        className={inputCls(!!error)}
        {...rest}
      />
    </Wrap>
  );
}

export function TextArea({
  id,
  label,
  hint,
  error,
  className,
  ...rest
}: FieldProps & Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "id">) {
  return (
    <Wrap id={id} label={label} hint={hint} error={error} className={className}>
      <textarea
        id={id}
        rows={2}
        aria-invalid={error ? true : undefined}
        aria-describedby={described(id, hint, error)}
        className={inputCls(!!error)}
        {...rest}
      />
    </Wrap>
  );
}

export function SelectField({
  id,
  label,
  hint,
  error,
  className,
  children,
  ...rest
}: FieldProps & Omit<SelectHTMLAttributes<HTMLSelectElement>, "id">) {
  return (
    <Wrap id={id} label={label} hint={hint} error={error} className={className}>
      <select
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={described(id, hint, error)}
        className={inputCls(!!error)}
        {...rest}
      >
        {children}
      </select>
    </Wrap>
  );
}

/** Read the name the user typed last time (shared with the other screens). */
export function rememberedName(): string {
  try {
    return window.localStorage.getItem("aegis.reviewerId") ?? window.localStorage.getItem("aegis.runBy")?.replace(/^"|"$/g, "") ?? "";
  } catch {
    return "";
  }
}
export function rememberName(name: string) {
  try {
    window.localStorage.setItem("aegis.reviewerId", name);
  } catch {
    /* ignore */
  }
}
