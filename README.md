# EdgeSimPy.Algorithms.Own

Algorithms of this project that place services on the servers of a city, for [EdgeSimPy](https://github.com/EdgeSimPy/EdgeSimPy). [EdgeSimPy.Web](https://interface.edgesimpy.artadevs.tech) loads them from here.

| Algorithm | Services start | Paper |
| --- | --- | --- |
| [Ignis](algorithms/ignis.py) | After they are downloaded to their server | IGNIS: A Multi-Agent Orchestration Strategy for Latency-Sensitive Smart City Applications |
| [Ignis (instant)](algorithms/ignis_instant.py) | At once | The same |
| [Ignis Next](algorithms/ignis_next.py) | After they are downloaded, or where they already are. Then they follow their users through the network | None |

Compare an instant algorithm only with other instant ones. To cite Ignis, see [CITATION.cff](CITATION.cff).

## What goes here

The origin of the code decides, and not who wrote the paper:

- **Here**: code written from scratch, even when it implements the paper of someone else.
- **[EdgeSimPy.Algorithms.GPL](https://github.com/ArielMAJ/EdgeSimPy.Algorithms.GPL)**: anything that started from code under the GPL, however much it changed.

Never copy code from the algorithms of that repository, or from the project they come from, into this one. That includes tests.

## How to add an algorithm

1. Write `algorithms/<id>.py`, one file with a function `algorithm(parameters)`. The app calls it in every step of the simulation, and it can only import what EdgeSimPy.Web allows.
2. Describe it in `algorithms.json`:

   | Field | What it is |
   | --- | --- |
   | `id` | The name of the file. Links and past simulations use it, so it never changes |
   | `name`, `description`, `paper` | What people read. `paper` is `null` for one without a paper |
   | `version` | Begins at 1 |
   | `is_instant` | Whether services start at once, without download time. Without it, they don't |
   | `source_url` | This repository |

3. Publish it, and update `OWN_ALGORITHMS_COMMIT` in [EdgeSimPy.Orch](https://github.com/ArielMAJ/EdgeSimPy.Orch), which reads one fixed commit of this repository. Nothing changes in the simulator.

The `version` goes up only when the behavior of a published algorithm changes. Comments, links and descriptions don't change it. The app then shows the new version, and keeps the earlier one in its history.

New ideas are tried in the [lab](lab/README.md) first, in big cities with people who move.

How the parts fit together: [docs/architecture.md](docs/architecture.md).

## Tests

They check the catalog, and run each algorithm in a small city.

```bash
pip install -r requirements.txt
pytest
```

There are no settings. To try a change in the app before publishing it, serve this folder with `python -m http.server 8101` and point `OWN_ALGORITHMS_URL` of EdgeSimPy.Orch to it.

Changes go to `dev`, and a `release/x.y.z` branch takes them to `main`, which publishes the version.
