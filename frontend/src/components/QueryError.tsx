export function QueryError({ error, onRetry }: { error: Error; onRetry: () => void }) {
  return (
    <div className="alert" role="alert">
      <p>{error.message}</p>
      <button type="button" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}
