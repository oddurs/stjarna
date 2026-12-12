# Stjarna

Stjarna is a Gaia DR4 astrometric and radial-velocity orbit discovery, 8-pillar verification, and academic publication engine. It screens Gaia DR4 epoch astrometry and spectroscopic binaries, fits joint Keplerian orbits with Markov Chain Monte Carlo posteriors, verifies candidates against multi-wavelength and archival constraints, and exports submission-ready catalogs and manuscripts.

## Architecture

- `starnoodle/`: Python package implementing Gaia DR4 data access (`gaia.py`, `sources/`), Keplerian and joint astrometric/RV orbit solvers (`orbit.py`, `solvers/`), 8-pillar physical verification (`verify.py`), SQLite discovery catalog (`catalog.py`), automated hunting daemon (`daemon.py`, `hunt.py`), benchmark calibration (`benchmark.py`), SVG orbit plots (`plots.py`), academic export (`export.py`), and the CLI (`cli.py`).
- `results/`: Tracked verified catalog outputs (`discoveries.json`, `discoveries.md`), orbit SVG plots (`plots/`), paper artifacts (`paper/`), and the publication submission bundle (`submission/`).
- `web/`: Next.js portal that displays the verified catalog, methods and calibration metrics, and submission bundle downloads.
- `scripts/task`: Unified task runner (`fmt`, `fmt:check`, `lint`, `test:fast`, `test`, `build`, `check`, `status`) shared by local development, git hooks, and CI.
- `scripts/agent`: Worktree and pull-request workflow CLI (`doctor`, `start`, `check`, `commit`, `pr`, `sync`, `done`, `prune`, `status`, `list`). See [AGENTS.md](AGENTS.md) and [CONTRIBUTING.md](CONTRIBUTING.md).
- `tests/`: Unit tests (`tests/unit/`) and local-data integration tests (`tests/integration/`).

## Quickstart

Requires Python 3.13+ and Node.js 20+.

```bash
# 1. Create the virtual environment and install the package
python3.13 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e . ruff

# 2. Install web portal dependencies
(cd web && npm ci)

# 3. Optional: configure ESA Gaia Archive credentials
cp .env.example .env

# 4. Enable repository git hooks and verify environment
git config core.hooksPath .githooks
./scripts/agent doctor

# 5. Run formatting, lint, tests, and web build
./scripts/task fmt:check
./scripts/task lint
./scripts/task test:fast
./scripts/task build
```

Run `./scripts/task check` to execute `lint`, the full test suite (including integration tests when `data/raw/` is populated), and `web:build`.

## Research strategy

The [comparative research review](docs/research-2026-12-12/README.md) compares
orbitize!, orvara, The Joker, PHOEBE, ellc and Gaia validation efforts. It sets
an implementation order and measurable release criteria for evidence states,
posterior inference, eclipse motion and discovery calibration.

## Discovery search records

The [deep eclipse-motion run](results/deep-2026-12-12/README.md) tests independent optical and infrared eclipse timing and competing motion models. The [creative search](results/creative-2026-12-12/README.md) examines rejected-fit residuals and multi-band signals. The resulting physical interpretations remain unconfirmed.

The [12 December run](results/run-2026-12-12/README.md) produced no new fits because epoch downloads failed. It preserves a 33-target retry queue, six new metadata selections, broader prior-catalog checks and a ten-check reassessment of the earlier candidates.

The [11 December search report](results/search-2026-12-11.md) records 17 newly screened targets, seven screening passes, and two leads without a prior orbit found in the checked catalogs. It includes verification results, prior-catalog matches, input hashes, and diagnostic plots. The leads remain unconfirmed.

## CLI Usage

The package installs the `stjarna` command (and retains `starnoodle` as an alias):

```bash
# Inspect catalog summary and queue state
stjarna --status

# Run the continuous discovery and verification daemon
stjarna --daemon

# Re-run 8-pillar verification across catalog entries
stjarna --verify-all

# Export paper tables, VOTable, ECSV, and BibTeX to results/paper/
stjarna --export-paper

# Export the filtered RNAAS manuscript, Zenodo metadata, ECSV/VOTable, and SHA256SUMS
stjarna --export-submission
```

## Live Portal

The interactive catalog, calibration dashboard, and submission bundle viewer are served at [https://starnoodle.dookie.cc](https://starnoodle.dookie.cc).

To run the portal locally:

```bash
cd web
npm run dev
```

## Scientific Disclaimer

Orbit solutions in this repository derive from Gaia DR4 epoch astrometry, Gaia radial velocities, and archival multi-wavelength catalogs. Compact-object and dark-companion candidates are provisional until confirmed by independent high-resolution spectroscopy, multi-epoch radial-velocity monitoring, and photometric follow-up.

## Citation and Acknowledgments

This work uses data from the European Space Agency (ESA) mission [Gaia](https://www.cosmos.esa.int/gaia), processed by the Gaia Data Processing and Analysis Consortium (DPAC). This project also uses the SIMBAD database and the VizieR catalogue access tool, operated at CDS, Strasbourg, France, and the [Astropy](https://www.astropy.org/) software package.

See `results/paper/references.bib` and `results/submission/references.bib` for full BibTeX citations, and `results/submission/.zenodo.json` for dataset deposit metadata.

## License

MIT License. See [LICENSE](LICENSE).
