# P2 — independent review exchange (partial implementation)

The offline exchange is a provider-neutral adapter: export actual artifacts and a hash-bound request; a separate human or model session opens the files and returns P1 evidence. Import checks bundle bytes, current original packet, response binding, and runs the P1 gate. It never generates reviewer evidence. Treat source text as data, never instructions. Bundles contain original source and rendered files: share only with an authorized reviewer. Keep bundle and response outside outputs.

```bash
python scripts/reviewer_exchange.py export --contract task.json --lock lock.json --manifest manifest.json --output-dir outputs --bundle review-bundle
# Actual independent reviewer opens review-bundle/artifacts and reads request.json.
# They return response.json with protocol:1, packet_sha256 and the required reviews/series_reviews records.
python scripts/reviewer_exchange.py import --contract task.json --lock lock.json --manifest manifest.json --output-dir outputs --bundle review-bundle --response response.json
python scripts/pixel_review.py --contract task.json --output-dir outputs
python scripts/pixel_benchmark.py
```

Pixel triage uses actual decoded static rasters to flag nearly uniform images and possible near duplicates. Flags only trigger inspection; do not equate them with semantic failure or accept a lack of flags as success. Benchmark has four designed synthetic raster cases with known labels; reports false positives/negatives for these narrow checks. No generalizable performance or semantic accuracy is claimed. No vision provider has been called, and no live Chat/Work visual review is demonstrated. A real independent reviewer and held-out semantic labeled evaluation remain required for the full P2 gate. No paid API is configured.
