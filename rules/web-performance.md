# Web performance

- **A performance budget runs in CI:** bytes and load time for the main routes on a throttled mobile profile. Bytes are the hard gate; time is a wide ceiling.
- **Measure the bundle before assuming what a page loads.** A page that does not need a heavy SDK does not download it.
- **Split the bundle by route** and prefetch likely next routes in the background.
- **After a deploy, recover from stale lazy-loaded chunks** with one guarded reload instead of an error screen.
