"""
Runs algorithms in the same cities and compares them.

    python lab/compare.py --cities rush_hour river --seeds 1 2 3 --algorithms ignis thea

EdgeSimPy keeps everything in global variables, so each simulation has its own new process.
"""

import argparse
import importlib.util
import json
import os
import random
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB))
FOLDERS = [
    LAB,
    LAB.parent / "algorithms",
    LAB.parent.parent / "algorithms-gpl" / "algorithms",
]

NORMAL = ["ignis", "thea", "argos", "faticanti"]
INSTANT = [f"{name}_instant" for name in NORMAL]


def load(name: str):
    path = next(
        folder / f"{name}.py" for folder in FOLDERS if (folder / f"{name}.py").exists()
    )
    spec = importlib.util.spec_from_file_location("the_algorithm", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def remember_the_paths():
    """The network never changes, so each shortest path is looked for only once."""
    import networkx as nx

    find, known = nx.shortest_path, {}

    def shortest_path(
        G, source=None, target=None, weight=None, method="dijkstra", **others
    ):
        key = (source, target, weight)
        if key not in known:
            known[key] = find(
                G, source=source, target=target, weight=weight, method=method, **others
            )
        return list(known[key])

    nx.shortest_path = shortest_path


def remembered(path_delay):
    """The same answers of an algorithm, without measuring the same path millions of times."""
    known = {}

    def calculate_path_delay(origin_network_switch, target_network_switch):
        key = (origin_network_switch, target_network_switch)
        if key not in known:
            known[key] = path_delay(
                origin_network_switch=key[0], target_network_switch=key[1]
            )
        return known[key]

    return calculate_path_delay


def closest_server_delays(esp) -> dict:
    """The smallest delay in each place, if the closest server had room for everybody."""
    import networkx as nx

    servers = {server.network_switch for server in esp.EdgeServer.all()}
    delays = nx.multi_source_dijkstra_path_length(
        esp.Topology.first(), servers, weight="delay"
    )
    return {
        place: place.wireless_delay + delays[place.network_switch]
        for place in esp.BaseStation.all()
    }


REMEMBER = not os.environ.get("FORGET")


def simulate(case: dict) -> dict:
    """The results have the same meaning as the ones in the app."""
    import edge_sim_py as esp
    import numpy as np
    from city import build_city
    from loguru import logger

    logger.remove()
    remember_the_paths()
    module = load(case["algorithm"])
    if REMEMBER and hasattr(module, "calculate_path_delay"):
        module.calculate_path_delay = remembered(module.calculate_path_delay)
    for name, value in case.get("settings", {}).items():
        assert hasattr(module, name), name
        setattr(module, name, value)
    size = case["size"]
    city = build_city(case["city"], case["seed"], **size)
    random.seed(case["seed"])
    np.random.seed(case["seed"])
    thinking = [0.0]

    def connect_everybody():
        """The original instant algorithms only connect the first user of an application."""
        for user in esp.User.all():
            for app in user.applications:
                if user.delays[str(app.id)] is None and all(
                    s.server and s._available for s in app.services
                ):
                    user.set_communication_path(app)

    def algorithm(parameters):
        started = time.perf_counter()
        module.algorithm(parameters)
        thinking[0] += time.perf_counter() - started
        connect_everybody()

    simulator = esp.Simulator(
        stopping_criterion=lambda model: False,
        resource_management_algorithm=algorithm,
        dump_interval=INFINITE,
    )
    simulator.initialize(input_file=city)
    services, users = list(esp.Service.all()), list(esp.User.all())
    cloud = next(s for s in esp.EdgeServer.all() if s.model_name == "Cloud")
    answered = late = waiting = starting = impossible = 0
    started = set()
    best = closest_server_delays(esp)
    delays, in_cloud = [], 0
    for step in range(1, size["steps"] + 1):
        simulator.step()
        for user in users:
            for app in user.applications:
                key = str(app.id)
                requests = user.making_requests[key]
                asks = requests.get(str(step), False)
                for past in [s for s in requests if int(s) < step]:
                    del requests[past]
                if not asks:
                    continue
                delay = user.delays.get(key)
                gone = any(s.server is None or not s._available for s in app.services)
                if gone or delay is None or delay == INFINITE:
                    waiting += 1
                    starting += app not in started
                    continue
                started.add(app)
                answered += 1
                delays.append(delay)
                if delay > user.delay_slas[key]:
                    late += 1
                    impossible += best[user.base_station] > user.delay_slas[key]
                in_cloud += any(s.server is cloud for s in app.services)
    for server in esp.EdgeServer.all():
        assert server.cpu_demand <= server.cpu, f"{server} has more than it can"
    moves = [m for s in services for m in s._migrations if m["origin"] is not None]
    delays.sort()
    total = answered + waiting
    return {
        **case,
        "on_time": 100 * (answered - late) / total,
        "delay": statistics.fmean(delays) if delays else INFINITE,
        "slowest": delays[int(len(delays) * 0.95)] if delays else INFINITE,
        "waiting": 100 * waiting / total,
        "starting": 100 * starting / total,
        "late": 100 * late / total,
        "impossible": 100 * impossible / total,
        "cloud": 100 * in_cloud / total,
        "moves": len(moves),
        "unplaced": sum(s.server is None for s in services),
        "seconds": thinking[0],
    }


INFINITE = float("inf")
COLUMNS = [
    "on_time",
    "delay",
    "slowest",
    "waiting",
    "starting",
    "late",
    "impossible",
    "cloud",
    "moves",
    "unplaced",
    "seconds",
]


def run_all(cases: list[dict], processes: int) -> list[dict]:
    """Each case in a new process, which ends with it."""
    results = []
    with ProcessPoolExecutor(
        processes, mp_context=get_context("spawn"), max_tasks_per_child=1
    ) as pool:
        jobs = {pool.submit(simulate, case): case for case in cases}
        for job in as_completed(jobs):
            case = jobs[job]
            try:
                results.append(job.result())
            except Exception as error:
                print(
                    "FAILED",
                    case["algorithm"],
                    case["city"],
                    case["seed"],
                    repr(error)[:300],
                    flush=True,
                )
    return results


def label(result: dict) -> str:
    settings = result.get("settings", {})
    return result["algorithm"] + "".join(f" {k}={v}" for k, v in settings.items())


def table(results: list[dict], group=lambda r: r["city"]):
    print(
        f"{'':12} {'algorithm':34} {'runs':>4} " + " ".join(f"{c:>8}" for c in COLUMNS)
    )
    for city in [
        *dict.fromkeys(group(r) for r in sorted(results, key=lambda r: r["city"])),
        "ALL",
    ]:
        here = [r for r in results if city == "ALL" or group(r) == city]
        rows = []
        for name in dict.fromkeys(label(r) for r in here):
            mine = [r for r in here if label(r) == name]
            rows.append(
                (
                    name,
                    len(mine),
                    [statistics.fmean(r[c] for r in mine) for c in COLUMNS],
                )
            )
        for name, count, values in sorted(rows, key=lambda row: -row[2][0]):
            print(
                f"{city:12} {name:34} {count:4} "
                + " ".join(f"{v:8.2f}" for v in values)
            )


if __name__ == "__main__":
    from city import PLANS

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cities", nargs="+", default=list(PLANS))
    parser.add_argument("--seeds", nargs="+", type=int, default=[1])
    parser.add_argument("--algorithms", nargs="+", default=NORMAL)
    parser.add_argument("--side", type=int, default=20)
    parser.add_argument("--people", type=int, default=600)
    parser.add_argument("--steps", type=int, default=600)
    parser.add_argument(
        "--processes", type=int, default=max(1, (os.cpu_count() or 2) - 3)
    )
    parser.add_argument(
        "--try",
        dest="tries",
        nargs="*",
        default=[],
        help="Settings, as NAME=value or A=1,B=2",
    )
    parser.add_argument("--save", help="A file for the results")
    options = parser.parse_args()

    size = {"side": options.side, "people": options.people, "steps": options.steps}
    tries = [{}] if not options.tries else [
        {k: json.loads(v) for k, v in (pair.split("=") for pair in text.split(",") if pair)} for text in options.tries
    ]  # fmt: skip
    started = time.time()
    found = run_all(
        [
            {"algorithm": a, "city": c, "seed": s, "size": size, "settings": t}
            for s in options.seeds for c in options.cities for a in options.algorithms for t in tries
        ],
        options.processes,
    )  # fmt: skip
    table(found)
    print(f"{len(found)} simulations in {time.time() - started:.0f} s")
    if options.save:
        Path(options.save).write_text(json.dumps(found))
