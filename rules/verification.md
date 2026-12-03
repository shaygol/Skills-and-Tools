# Verification before "done"

- **Run it before claiming it works.** A change to logic is done when its tests pass; say which tests ran. A change with no tests says what was checked by hand and what was not.
- **Check the real output where it will be used.** The built file, the deployed page, the real device or viewport, not only the source or a unit test.
- **The source of truth wins.** When an assumption, a doc or a model's answer disagrees with the specification, the code or a measurement, the specification, code or measurement is right.
- **Measure, do not assume.** Claims about performance, bundle size or behavior are backed by a measurement or a reproduction.
- **Links resolve.** Relative links, image paths and anchors in changed documents point at files that exist.
- **Report failures plainly.** If a test fails or a step was skipped, say so with the output, rather than presenting partial work as finished.
