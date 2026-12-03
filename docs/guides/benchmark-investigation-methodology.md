# Benchmark investigation methodology

## Scope

This guide consolidates reusable decisions from TotalCross
[#470](https://github.com/TotalCross/totalcross/pull/470) and
[#471](https://github.com/TotalCross/totalcross/pull/471). It complements the
maintained workload contracts, not the historical exploratory branches.

## Decide what to retain

| Category | Treatment |
| --- | --- |
| Deterministic correctness fixture | Keep a small synthetic input and explicit oracle with its owning feature |
| Repeatable performance workload | Maintain in the lab with declared inputs, profiles, runner and result schema |
| One-off diagnostic | Keep the conclusion, revision, procedure and evidence reference; do not promote its temporary switches to API |
| Generated binaries/logs/results | Store outside source Git with provenance, checksums and retention information |
| Reusable runner concept | Rebuild around supported named options and bounded execution rather than replay old masks and scripts |

Use an independent correctness control and a falsifiable hypothesis. Separate
feature implementation, measurement instrumentation and tooling. Prefer a
small comparison that answers a specific question to a broad repeated matrix.
Do not duplicate completed causal probes without a new reason.

## Plan and record a reproducible run

- Record exact source commit/tree, SDK and VM/launcher identities, package
  hashes, runner/test revision and dataset manifest. Do not mix unrelated
  artifacts or infer runtime identity from a version string.
- Record OS, CPU/architecture, renderer, logical/drawable dimensions, scale,
  display refresh and remote-session conditions. RDP and local Windows
  sessions are not automatically comparable.
- Select supported named runtime profiles and record the effective policy.
  Historical integer optimization masks are not the maintained interface.
- Use fresh processes, timeouts and explicit failure propagation. Keep raw
  output and process status, validate the result schema, and distinguish
  interrupted, invalid and failed runs from passing observations.
- Define warmup, measured iterations, ordering and cold/warm semantics.
  Fresh process does not imply cold filesystem cache. Record prefetch and
  dataset reuse. Compare like-for-like workloads.
- Report median, tail percentiles, maxima, sample counts and failures with
  units. Avoid extrapolating one platform or workload to all platforms.
- Distinguish retained backing bytes, derived raster memory and whole-process
  RSS. Unavailable diagnostics are unknown, not zero. Compare diagnostics-on
  and production/default-off where instrumentation can affect behavior.
- Keep decode and scroll workloads separate. Check visual/pixel and lifecycle
  correctness before interpreting performance results.

## Data governance

The image-scroll/v1 workload has 663 files (historically 660 JPEG and 3 PNG).
Its external dataset contract, version, manifest and checksum are maintained
in [DATASETS.md](../../DATASETS.md) and
[the dataset README](../../datasets/image-scroll/v1/README.md).
Public availability or the repository's MIT license does not establish rights
to redistribute the image payload. Source/rights must be documented separately;
do not copy customer assets into Git or new distribution channels without
authorization. Historical unique-color-count coverage was not established.
Use small synthetic fixtures when that is enough to test a contract.

## Closeout policy

Before closing a research PR, record:

1. The question, baseline and tested revisions.
2. Confirmed observations, causal conclusions and rejected hypotheses.
3. The reusable procedure and exact evidence links, including retention limits.
4. The destination of permanent tests, implementation and documentation.
5. Deferred questions and whether they block a release.

Keep source references available. Close superseded experiments without merging
their temporary code. A successful build is not a performance measurement;
a non-reproduction is not proof of absence. Do not close an unresolved issue
merely because the associated experiment ended.

## Existing maintained references

- [Image rendering benchmark contract](../../benchmarks/image-rendering/README.md)
- [P12 closure and causal conclusions](../../reports/p12-production-candidate-final.md)
- [TotalCross production reconstruction audit](https://github.com/TotalCross/totalcross/blob/6beef491f28c63aa364d3661dd5c37ccff01fb0d/.agent/reports/image-rendering-reconstruction-final.md)
- [Original reconstruction map](https://github.com/TotalCross/totalcross/blob/a58a8f47ad81984be5f25e8310bcb6290056ffd1/.agent/reconstruction/image-rendering-reconstruction-map.md)
- [Original tooling audit](https://github.com/TotalCross/totalcross/blob/02d9e2e7d8aca431f03793111c613199450eb464/.agent/reconstruction/performance-tooling-audit.md)

The dedicated Windows performance benchmark remains unexecuted in the P12
closure. Do not reopen the old image PRs solely for that measurement.
