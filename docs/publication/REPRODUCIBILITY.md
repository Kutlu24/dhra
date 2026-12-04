# Reproducibility

- Demonstration: install, then open `/demo`, or call `dhra.demo.build(<empty directory>)`; no model, no network.
  Identifiers differ between builds; texts, offsets, checksums and the computed status do not.
- Tests: `pytest` (offline); browser tests with `-m e2e`.
- Retrieval measurements: `dhra benchmark` stores data checksum, versions, models and time with every result.
- Processes of a real project: corpus export, methods statement, PROV-O. Generated prose is not reproducible.
