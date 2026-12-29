# YACA

![YACA](frontend/public/fiamma_yaca.png)

<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&amp;logo=python&amp;logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Node.js-5FA04E?style=for-the-badge&amp;logo=nodedotjs&amp;logoColor=white" alt="Node.js" />
  <img src="https://img.shields.io/badge/DuckDB-FFF000?style=for-the-badge&amp;logo=duckdb&amp;logoColor=black" alt="DuckDB" />
  <img src="https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&amp;logo=redis&amp;logoColor=white" alt="Redis" /><br/>
  <img src="https://img.shields.io/badge/Express-000000?style=flat-square&amp;logo=express&amp;logoColor=white" alt="Express" />
  <img src="https://img.shields.io/badge/MongoDB-47A248?style=flat-square&amp;logo=mongodb&amp;logoColor=white" alt="MongoDB" />
  <img src="https://img.shields.io/badge/Parquet-50ABDA?style=flat-square&amp;logo=apacheparquet&amp;logoColor=white" alt="Parquet" />
  <img src="https://img.shields.io/badge/Docker-2496ED?style=flat-square&amp;logo=docker&amp;logoColor=white" alt="Docker" />
  <img src="https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat-square&amp;logo=githubactions&amp;logoColor=white" alt="GitHub Actions" />
  <img src="https://img.shields.io/badge/Pytest-0A9EDC?style=flat-square&amp;logo=pytest&amp;logoColor=white" alt="Pytest" />
  <img src="https://img.shields.io/badge/Jest-C21325?style=flat-square&amp;logo=jest&amp;logoColor=white" alt="Jest" />
</p>

A stateful Stremio addon that answers catalog requests from a local columnar dataset instead of calling TMDB's discovery endpoint, and ranks titles with a PageRank service over clusters of related films and series.

## Table of contents

- [Features](#features)
- [The recommendation engine](#the-recommendation-engine)
- [How it works](#how-it-works)
- [Documentation](#documentation)
- [Quickstart](#quickstart)
- [Configuration](#configuration)

## Features

- **Catalogs from a local dataset.** Filter and pagination are SQL over the local dump; the remote discovery endpoint is not on the request path.
- **Hero rows with explainable composition.** Four blocks in fixed priority order — true blend, seed network, hidden gems, Trakt-filtered — each id assigned once.
- **A library that distinguishes facts from inferences.** Canonical identity decides whether a title is a film, a series or an anime; duplicates are a bug, not a UI choice.
- **Syntax-driven search.** A deterministic parser maps queries from the Stremio search bar onto structured filters (or falls back to title search without operators).
- **Anime episode badges and Italian dubbing state**, kept in memory by a worker.
- **Two-way Trakt sync** through the OAuth device flow.

## The recommendation engine

There is no user population to learn from: this is one person's history on one instance. Collaborative filtering — the usual answer to recommendation — needs many users rating the same items, and here there is exactly one. Everything below follows from that constraint: the signal is the user's own behaviour, and the structure has to come from the content.

### The graph

A heterogeneous graph over **76,497 titles** with **14 edge types**, each with its own weight, fused with reciprocal rank fusion (k = 15): co-vision, keyword semantics, plot, cast, director, producer, collections, list co-occurrence and a dense student.

The student is a **76,497 × 2,048 matrix trained on the graph itself**; its SHA-256 is pinned in the frozen recipe. The build is replayable: source matrices are frozen, recipe and fingerprints live in the repository, and the served graph is rebuilt from them instead of being trusted.

**Pruning is a design constraint.** The graph holds 50,660,592 float32 edges; unpruned, serving it peaks at 627 MiB inside a 512 MiB container. Each title keeps its 16 strongest edges: 12% of the edges, 8.7× cheaper, and the mass staying on saga companions rises from 26.6% to 47.8%, against 0.011% for an arbitrary title. `runtime/bench.py` measures that trade-off — memory, load time, p50 and p95 — across the pruning configurations.

### The diffusion

Recommendation is a **personalized PageRank** restarting from what the user actually signalled: love 3, like 2, library 1, watch 1. A series weighs 1 + 2 × the fraction of episodes seen, so a hundred-episode series counts like two thirds of a film, not like a hundred plays; rewatches cap at 3; the watchlist is a wish rather than taste, and reaches the output only through a bounded resurfacing. Restart probability is 0.60 (measured, see below) and the walk stops early on an L1 tolerance of 1e-5: the top 60 is identical to fixed 20 iterations while using 10.4 on average.

### Hyperparameters, with their status

`services/graph/parametri.py` keeps every number in one table, and each one declares whether it is **measured**, **declared** as a product choice, or **invented** — the last being the first thing to review. Five of them, and what decided them:

| Parameter | Value | What the measurement said |
|---|---|---|
| restart α | 0.60 | the intuitive 0.15 scored worse: 20.7× against 29.3× |
| edges per title | top 16 | 12% of the edges, 8.7× cheaper, saga mass 26.6% → 47.8% |
| convergence tolerance | 1e-5 | top 60 identical to 20 iterations, 10.4 iterations on average |
| film weight cap | 3.0 | without it a film-only user gave series 67% of the seed weight; with it, 31% |
| series weight | 1 + 2·fraction | keeps a long series from counting as a hundred plays |

### Experiments that ended in "no"

Three obvious ideas were measured and removed, and they are written down so that intuition does not bring them back: recency used as a weight is indistinguishable from plays alone (18.12× against 18.17×), rank decay is worse than nothing (15.9× and 11.2× against 18.2×), and boosts on recent titles are empty (17.85 → 17.9-18.1). "How many worlds light up" is not a taste signal either: a random history of the same length lights up more of them than a real one (0.9× at every threshold), so that threshold does not exist.

### Serving

| Endpoint | p50 | p95 |
|---|---|---|
| `POST /vicini` | 0.02 ms (1 seed) | 0.8 ms (3 seeds) |
| `POST /scaffali` | 1,525 ms | 1,698 ms (target ≤ 3 s for 8 shelves) |

Peak RSS over 30 sequential requests is 323.4 MiB against a 512 MiB container cap: the engine loads a compact neighbour matrix (~65 MiB) and the runtime singleton (~34 MiB). The ceiling is a design constraint, not a leftover.

Deeper: [docs/ENGINE.md](docs/ENGINE.md).

## How it works

```mermaid
graph TD
    C[Stremio client] -->|HTTPS| F[Cloudflare Tunnel]
    F --> A[app · Node.js + Express · 1536 MB]
    A --> D[(DuckDB in-memory<br/>Parquet ZSTD)]
    A --> R[(Redis L2 cache · 300 MB)]
    A --> M[(MongoDB Atlas<br/>profiles and config)]
    A -->|HTTP :7862| G[graph · Python PageRank · 512 MB]
    A --> S[static Next.js export<br/>served by the same process]
    W[watchtower · 50 MB] -.->|pulls new images| A
    T[tmdb-daemon · 2048 MB] -->|builds the local dump| D
    N[anime-source · 256 MB] -->|episode and dubbing state| A
    GH[GitHub Actions] -->|images| GHCR[(GHCR)]
    GHCR -.->|pull| W
```

Six containers, each with a declared memory ceiling. The app is the only component exposed to the internet, through a Cloudflare Tunnel (`yaca.gabrielefuoco.dev`); the graph service, Redis, MongoDB and the workers are reachable only inside the compose network.

| Component | Responsibility | Memory |
|---|---|---|
| `app` | HTTP surface, catalog logic, DuckDB queries, cache, static frontend | 1536 MB |
| `graph` | PageRank over title clusters, served on `:7862` | 512 MB |
| `redis` | L2 cache, `maxmemory 256mb`, `allkeys-lru`, persistence off | 300 MB |
| `tmdb-daemon` | Builds and refreshes the local Parquet dump | 2048 MB |
| `anime-source` | Episode badges and Italian dubbing state | 256 MB |
| `watchtower` | Pulls new images from GHCR and restarts containers | 50 MB |

**The catalog path.** A request is resolved against two local datasets: 117k titles with an Italian title and a ready poster (Tier 1), and 1,485,129 titles from the TMDB export read through an FTS5 index (Tier 2). When both contain the same id, the local record wins. If the index is missing or unreadable, the response is exactly what it was before Tier 2 existed.

**The ranking path.** A taste vector (weighted by interaction: love 4×, like 3×, watch 2×) is combined with the graph service, which diffuses PageRank over clusters — "worlds" — of related titles. Hero rows are filled by four blocks in a fixed priority order, each id assigned once, and the whole group cached together. The cache key is built from context, kids mode and type selectors; putting the configuration version in it would orphan the entire cache on every save — measured at 18 orphan keys out of 23, with the same user/profile/type combination rebuilt nine times at 21 to 42 seconds each.

### Main decisions

**Catalog filters are a SQL query over a local dump.** A filter change costs no external call and works when TMDB does not answer. The alternative — translating each request into a remote discovery call — puts the provider's latency and ordering on the request path. The cost is a data pipeline that must run and stay fresh: `tmdb-daemon` exists because of this choice.

**The graph runs as a separate Python process.** It holds 50.7M float32 edges and peaks at 323.4 MiB while serving, against a 512 MiB container cap. In-process it would compete with the request path for memory and would be paid at every app restart; behind HTTP it is loaded once and the graph can be redeployed without touching the addon.

**The keyword cut is alphabetical and deterministic.** It used to sample 30 keywords at random from a node's children, so the same node returned a different set on every call: observed on 25 of the 469 L2 nodes, the richest having 57 keywords. Different pool on every cache miss, unreproducible ranking, cache that never hit. A contract test protects the deterministic cut.

**Poster art uses configurable URL patterns, not in-process rendering.** `artConfig` (account-level) maps up to 5 slots (`poster`, `background`, `landscape`, `logo`, `thumbnail`) via placeholders and presets (default Pictorium hosted with `fmt=jpeg`, RPDB, TOP); if a required placeholder is missing the URL is dropped and standard TMDB art is used. Italian dub availability (` · ITA`) lives in the title name instead of a badge drawn on the poster. ERDB, its cache volume, queue, drainer, GC, `BadgeDiskCache`, `sharp` and `text-to-svg` are all gone.

### Measurements

Corrections measured in production (October 2026):

| Fix | Before | After |
|---|---|---|
| Titles shown with CJK characters | 716 of 3,177 series, 1,845 of 4,351 films | visible series 481 → 1, films 32 → 0, 757 titles backfilled |
| Anime share in hero page 1 for a profile with anime DNA | 15 % | 100 % |
| Merge and interleave between catalogs | used by 0 of 73 catalogs | removed, the edit path kept |

The cleanup campaign that followed removed dead paths, duplicated definitions and two hand-written caches (replaced by the `LRUCache` already in the repository): 830 lines out of the codebase, and `isItemAnime` from 4 definitions to 1.

### Status and known limits

| Item | Impact | Status |
|---|---|---|
| A fallback can be cached as if it were a recommendation | cold profile: "picked for you" equals "popular films" for 7 days, visible only in the logs (`fallbackUsed=true`) | open, fix known |
| The test suite does not run in CI | the three workflows build and publish images; a regression can merge unnoticed | open |
| `heroMovieDateRegression` fails in the full run, passes alone | a red that is not trustworthy | accepted, ordering dependency |
| The catalog path has no benchmark | no reproducible figure to claim, so none is claimed | accepted |
| Usage is not instrumented | no data on profiles, requests or uptime | accepted |
| Single-user assumptions | profiles are configuration, not accounts; no multi-tenant isolation | accepted by design |

## Documentation

Product documentation, kept aligned with the code (the convention is that code is the truth and documents follow it):

- [Recommendation graph](docs/RECOMMENDATION_GRAPH.md) — the PageRank service, its contract and the measurements above
- [DuckDB architecture](docs/DUCKDB_ARCHITECTURE.md) — the in-memory columnar dataset
- [Algorithms and scoring](docs/ALGORITHMS.md) — taste vector, Bayesian rating, hero contracts, known traps
- [Catalog logic](docs/CATALOG_LOGIC.md) — request lifecycle, two-level cache, Tier 1 / Tier 2 search
- [Stremio internals](docs/STREMIO_INTERNALS.md) — manifests, profiles, anime mapping
- [Library module](docs/LIBRARY_MODULE.md) — facts versus inferences, canonical identity
- [AI engine](docs/AI_ENGINE.md) — natural-language search routing
- [Frontend](docs/FRONTEND.md) — the static export and session model
- [Integrations](docs/INTEGRATIONS.md) — Trakt device flow
- [Testing and utilities](docs/TESTING_UTILITIES.md) — suites and operational scripts
- [Deployment on a home server](docs/DEPLOYMENT_HOME_SERVER.md) — Docker Compose, Tailscale, Watchtower
- [Changelog](docs/CHANGELOG.md) — recent changes with the measurements behind them

## Quickstart

Requirements: Node.js 20+, Redis, and MongoDB (Atlas works). The graph service is optional — without it, ranking falls back to scoring only.

```bash
npm ci
cd frontend && npm ci && cd ..
npm run build        # compiles the Next.js export
npm start            # node --expose-gc index.js, listening on :7860
```

For the full stack, including the graph service, Redis, the dump builder and auto-updates:

```bash
docker compose up -d
```

Tests:

```bash
npm test          # Jest: 199 suites, 1,986 tests, ~111 s
pytest services   # Python services
```

## Configuration

| Variable | Required | Description |
|---|---|---|
| `MONGODB_URI` | **Yes** | MongoDB Atlas connection string for profiles and accounts. |
| `TMDB_API_KEY` | **Yes** | Global TMDB API key for extended metadata. |
| `HOST_URL` | **Yes** | Public URL of the server, used for posters, badges and the Stremio manifest. |
| `REDIS_URL` | No | L2 cache server (default `redis://127.0.0.1:6379`, `redis://redis:6379` in compose). |
| `JWT_SECRET` | No | Session token signing key (random fallback at each start when absent). |
| `PORT` | No | Backend HTTP port (default `7860`). |
| `GRAPH_SERVICE_URL` | No | Recommendation service URL (default `http://graph:7862` in the compose network). |
| `GRAPH_TAG` | No | Docker image tag for `yaca-graph` (default `latest`). |
| `TRAKT_CLIENT_ID` | No | Trakt.tv client id for library and history sync. |
| `TRAKT_CLIENT_SECRET` | No | Trakt.tv client secret for the OAuth flow. |
