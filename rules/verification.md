# Verification before "done"

- **Run it before claiming it works.** A change to logic is done when its tests pass; say which tests ran. A change with no tests says what was checked by hand and what was not. A prompt is tested against the real model, not judged by reading it.
- **Check the real output where it will be used.** The built file, the deployed page, the real device or viewport, not only the source or a unit test.
- **Walk through every user state.** Guest, signed in, new or empty account, admin: each screen makes sense in each state, and controls that do not apply to a state are hidden.
- **Compare UI changes before and after** at narrow, tablet and desktop widths (for example 320, 768 and 1280 px), in each language and theme the product serves, signed in and out. An overflow check alone misses wrong proportions, such as stretched buttons or headings that wrap without need.
- **Check a layout fix on sibling views** that use the same pattern, not only on the page where the problem was found.
- **The source of truth wins.** When an assumption, a doc or a model's answer disagrees with the specification, the code or a measurement, the specification, code or measurement is right.
- **Measure, do not assume.** Claims about performance, bundle size or behavior are backed by a measurement or a reproduction.
- **Links resolve.** Relative links, image paths and anchors in changed documents point at files that exist.
- **Report failures plainly.** If a test fails or a step was skipped, say so with the output, rather than presenting partial work as finished.
