import { forwardRef, useId } from "react";
import { cn } from "../../lib/utils";

interface FieldProps {
  label: string;
  error?: string;
  hint?: string;
  required?: boolean;
  children: React.ReactNode;
  htmlFor?: string;
}

export function Field({ label, error, hint, required, children, htmlFor }: FieldProps) {
  return (
    <div>
      <label className="label" htmlFor={htmlFor}>
        {label}
        {required && <span className="ml-0.5 text-rose-500">*</span>}
      </label>
      {children}
      {hint && !error && <p className="hint">{hint}</p>}
      {error && <p className="error-text">{error}</p>}
    </div>
  );
}

type InputProps = React.InputHTMLAttributes<HTMLInputElement> & { label?: string; error?: string; hint?: string };

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { label, error, hint, className, id, ...props },
  ref,
) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  return (
    <Field label={label ?? ""} error={error} hint={hint} required={props.required} htmlFor={inputId}>
      <input
        ref={ref}
        id={inputId}
        className={cn("input", error && "border-rose-300 focus:border-rose-400 focus:ring-rose-100", className)}
        {...props}
      />
    </Field>
  );
});

type TextareaProps = React.TextareaHTMLAttributes<HTMLTextAreaElement> & {
  label?: string;
  error?: string;
  hint?: string;
};

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(function Textarea(
  { label, error, hint, className, id, ...props },
  ref,
) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  return (
    <Field label={label ?? ""} error={error} hint={hint} required={props.required} htmlFor={inputId}>
      <textarea
        ref={ref}
        id={inputId}
        className={cn("input min-h-[120px] resize-y", error && "border-rose-300", className)}
        {...props}
      />
    </Field>
  );
});

type SelectProps = React.SelectHTMLAttributes<HTMLSelectElement> & { label?: string; error?: string; hint?: string };

export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  { label, error, hint, className, id, children, ...props },
  ref,
) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  return (
    <Field label={label ?? ""} error={error} hint={hint} required={props.required} htmlFor={inputId}>
      <select ref={ref} id={inputId} className={cn("input", className)} {...props}>
        {children}
      </select>
    </Field>
  );
});

export function Checkbox({
  label,
  description,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & { label: string; description?: string }) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-ink-200 bg-white p-3.5 transition hover:border-ink-300">
      <input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-ink-300 text-civic-700 focus:ring-civic-500" {...props} />
      <span>
        <span className="block text-sm font-medium text-ink-800">{label}</span>
        {description && <span className="mt-0.5 block text-xs text-ink-500">{description}</span>}
      </span>
    </label>
  );
}
