# Testing

- **A change to behavior comes with a test.** A bug fix adds a test that fails without the fix.
- **Test behavior, not implementation.** Assert on outputs and observable effects, not on private functions or call order.
- **Never weaken a test to make it pass.** Do not delete, skip, loosen assertions or update snapshots without first finding out why it failed. If the test is wrong, say why when you change it.
- **Deterministic tests.** No dependence on real time, randomness, network or test order without control (fixed seeds, fake clocks, local fixtures).
- **Run the relevant tests before and after.** A failure that existed before your change is reported as such, not fixed silently or hidden.
- **Cover the edges:** empty input, the boundary values, invalid input and the error path, not only the happy path.
- **Scores, verdicts, quotas and billing are computed in tested code.** A language model may supply evidence or wording, not the number.
- **Static checks that scan files follow the code when it moves.** After splitting a module, update tests that read one file so they do not pass silently on fewer cases.
