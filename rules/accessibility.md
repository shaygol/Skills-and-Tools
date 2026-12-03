# Accessibility in UI work

- **Semantic HTML first:** real `button`, `a`, `label`, headings in order and landmarks, before ARIA. ARIA only fills gaps.
- **Everything works by keyboard,** with a visible focus indicator and a logical tab order. Dialogs trap focus and return it on close.
- **Text alternatives:** meaningful images have `alt`; decorative ones have `alt=""`. Icon-only buttons have an accessible name.
- **Contrast** of at least 4.5:1 for body text and 3:1 for large text and UI controls (WCAG 2.2 AA).
- **Do not rely on color alone** to convey state or errors.
- **Form fields have labels,** and errors are announced and tied to their field.
- **Respect user settings:** text zoom to 200% without loss, and `prefers-reduced-motion`.
- **Set the page language** (`lang`) and direction (`dir`) for each language you serve.
