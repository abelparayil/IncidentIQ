interface FieldProps {
  name: string;
  label: string;
  error?: string;
  /** Number of text rows; omit for a single-line input. */
  rows?: number;
}

export function Field({ name, label, error, rows }: FieldProps) {
  const props = {
    id: name,
    name,
    "aria-invalid": Boolean(error),
    "aria-describedby": error ? `${name}-error` : undefined,
  };
  return (
    <div className="field">
      <label htmlFor={name}>{label}</label>
      {rows ? <textarea rows={rows} {...props} /> : <input {...props} />}
      {error && (
        <p className="field-error" id={`${name}-error`}>
          {error}
        </p>
      )}
    </div>
  );
}
