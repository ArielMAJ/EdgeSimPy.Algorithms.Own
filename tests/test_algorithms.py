"""The catalog, and each algorithm in a small city."""

import importlib.util
import json
import math
import re
from pathlib import Path

import edge_sim_py as esp
import pytest

ROOT = Path(__file__).parent.parent
REPOSITORY = "https://github.com/ArielMAJ/EdgeSimPy.Algorithms.Own"
CITY = ROOT / "tests" / "small_city.json"
CATALOG = json.loads((ROOT / "algorithms.json").read_text())
INSTANT = [item["id"] for item in CATALOG if item.get("is_instant")]
OTHERS = [item["id"] for item in CATALOG if not item.get("is_instant")]


def code_of(name: str) -> str:
    return (ROOT / "algorithms" / f"{name}.py").read_text()


def with_infinity(item: dict) -> dict:
    """JSON has no infinite numbers, so the app writes them as a text."""
    return {key: math.inf if it == "Infinity" else it for key, it in item.items()}


def small_city() -> dict:
    return json.loads(CITY.read_text(), object_hook=with_infinity)


def servers_in_each_step(name: str, city: dict, steps: int = 60) -> list[list]:
    """Where each service is after each step."""
    path = ROOT / "algorithms" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    simulator = esp.Simulator(
        tick_duration=1,
        tick_unit="seconds",
        stopping_criterion=lambda model: model.schedule.steps >= steps,
        resource_management_algorithm=module.algorithm,
        dump_interval=float("inf"),
    )
    simulator.initialize(input_file=city)
    places = []
    for _ in range(steps):
        simulator.step()
        places.append([it.server and it.server.id for it in esp.Service.all()])
    return places


def placed_in_each_step(name: str) -> list[int]:
    """How many services have a server after each step."""
    places = servers_in_each_step(name, small_city())
    return [sum(server is not None for server in step) for step in places]


def test_the_catalog_describes_every_file():
    files = {path.stem for path in (ROOT / "algorithms").glob("*.py")}
    assert {item["id"] for item in CATALOG} == files
    for item in CATALOG:
        # The same limit as in EdgeSimPy.Orch, which puts it in an address
        assert re.fullmatch(r"[a-z][a-z0-9_]{0,39}", item["id"])
        assert item["name"] and item["description"] and item["version"] >= 1
        if item["paper"] is not None:
            assert item["paper"]["title"] and item["paper"]["authors"]
        assert item["source_url"] == REPOSITORY
        assert isinstance(item["is_instant"], bool)
        assert "license" not in item


@pytest.mark.parametrize("name", OTHERS)
def test_services_are_downloaded_first(name):
    """In the first step, they can only be where their images already are."""
    city = small_city()
    with_images = {
        server["attributes"]["id"]
        for server in city["EdgeServer"]
        if server["relationships"]["container_images"]
    }
    places = servers_in_each_step(name, city)
    assert set(places[0]) <= {None} | with_images
    assert places[-1] and None not in places[-1]


@pytest.mark.parametrize("name", INSTANT)
def test_the_instant_ones_place_everything_at_once(name):
    placed = placed_in_each_step(name)
    assert set(placed) == {len(esp.Service.all())}


def full_city() -> dict:
    """Any server is as good as the other, and only one has room for two services."""
    city = small_city()
    for server in city["EdgeServer"]:
        server["attributes"] |= {"cpu": 3, "coordinates": [2, 0]}
    for service in city["Service"]:
        service["attributes"]["cpu_demand"] = 1
    return city


@pytest.mark.parametrize("city", [small_city, full_city])
def test_instant_ignis_chooses_the_same_servers(city):
    normal = servers_in_each_step("ignis", city())
    instant = servers_in_each_step("ignis_instant", city())
    assert None not in normal[-1]
    assert instant[0] == instant[-1] == normal[-1]


def test_instant_ignis_only_places_in_another_way():
    first_line = "import edge_sim_py as esp"
    normal = code_of("ignis").split(first_line, 1)[1]
    instant = code_of("ignis_instant").split(first_line, 1)[1]
    same, own = instant.split("def place_at_once(")
    same = re.sub(
        r"place_at_once\(self\.service, (\w+)\)", r"self.service.provision(\1)", same
    )
    assert normal.strip() == same.strip()
    assert "service.provision(server)" in own
