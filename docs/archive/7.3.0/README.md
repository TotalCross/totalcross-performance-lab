# TotalCross 7.3.0 image and rendering investigations

These two historical documents capture the engineering decisions behind the 7.3.0 image pipeline. Use the [benchmark methodology](../../guides/benchmark-investigation-methodology.md) for new investigations. Branch names, paths and proposed work in the originals refer to the TotalCross repository at the time of the investigation.

## Original documents

| Document | Source | Original branch | Git blob |
| --- | --- | --- | --- |
| [Reconstruction map](image-rendering-reconstruction-map.md) | [#470](https://github.com/TotalCross/totalcross/pull/470) · [a58a8f47ad](https://github.com/TotalCross/totalcross/blob/a58a8f47ad81984be5f25e8310bcb6290056ffd1/.agent/reconstruction/image-rendering-reconstruction-map.md) | `analysis/image-rendering-reconstruction-map` | `9d69acebf35a2dda04d8345033203b64dacb6ce7` |
| [Performance tooling audit](performance-tooling-audit.md) | [#471](https://github.com/TotalCross/totalcross/pull/471) · [02d9e2e7d8](https://github.com/TotalCross/totalcross/blob/02d9e2e7d8aca431f03793111c613199450eb464/.agent/reconstruction/performance-tooling-audit.md) | `analysis/performance-tooling-audit` | `0e025edc64ee91c2dacde4c51cbad6fb126f92b5` |

Both files are byte-for-byte copies. Their original copyright notices and **LGPL-2.1-only** license remain in effect. The lab's root MIT license does not relicense these files.

## What shipped

The map records which experimental changes to keep, fold into later work, drop or move. [TotalCross #488](https://github.com/TotalCross/totalcross/pull/488) completed the production reconstruction, including the physical-copy fallback, opaque pixel writes and bounded raster admission. The [final production audit](https://github.com/TotalCross/totalcross/blob/6beef491f28c63aa364d3661dd5c37ccff01fb0d/.agent/reports/image-rendering-reconstruction-final.md) maps the superseded experiments to the resulting implementation. Its pending-review wording predates the merge.

The tooling audit separates durable tests from exploratory runners and generated artifacts. The lab maintains the [workload contract](../../../benchmarks/image-rendering/README.md) and the [P12 conclusions](../../../reports/p12-production-candidate-final.md). This archive contains no image payloads or experimental executables.

## Questions left open at closeout

- The dedicated Windows performance benchmark was still outstanding. Windows build validation alone provides no timing data.
- Confirm redistribution rights before sharing the external 663-image corpus. Follow the [dataset contract](../../../DATASETS.md).
- Historical coverage of unique color counts was unknown. Measure it explicitly if a future experiment depends on color diversity.
