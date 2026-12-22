# Error handling

- **No swallowed errors.** An empty `catch`, a bare `except: pass` or a default value that hides a failure needs a comment that says why it is safe.
- **Fail early and loudly** on states the code cannot handle, rather than continuing with bad data.
- **Errors carry context:** what was being done and with which input (without secrets), so the log line is enough to start debugging.
- **Users see a clear message, not internals.** No stack traces, raw exception text or internal identifiers in user-facing output; log the detail instead.
- **Handle errors where you can act on them.** Catch to retry, fall back or add context; otherwise let them propagate.
- **Retries are bounded** and only for operations that are safe to repeat.
- **Empty, error and loading states are screens:** each says what happened and what to do next.
- **Paid or side-effecting calls take an idempotency key,** so a retried request does not charge or act twice, and a failed paid call is refunded.
