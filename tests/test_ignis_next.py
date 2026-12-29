"""Ignis Next, in small cities with people who move."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

LAB = Path(__file__).parent.parent / "lab"

RUN = """
import json, random, sys
sys.path.insert(0, sys.argv[1])
import edge_sim_py as esp
from loguru import logger
from city import build_city
from compare import load

logger.remove()
city = build_city(sys.argv[2], 5, side=8, people=80, steps=200)
if sys.argv[3] == "other future":
    dice = random.Random(1)
    places = [station["attributes"]["coordinates"] for station in city["BaseStation"][:-1]]
    for user in city["User"]:
        trace = user["attributes"]["coordinates_trace"]
        trace[100:] = [dice.choice(places) for _ in trace[100:]]
simulator = esp.Simulator(
    stopping_criterion=lambda model: False,
    resource_management_algorithm=load("ignis_next").algorithm,
    dump_interval=float("inf"),
)
simulator.initialize(input_file=city)
choices = []
for step in range(200):
    simulator.step()
    choices.append([len(s._migrations) and s._migrations[-1]["target"].id for s in esp.Service.all()])
    for server in esp.EdgeServer.all():
        assert server.cpu_demand <= server.cpu and server.memory_demand <= server.memory
print(json.dumps(choices))
"""


def choices_in(city: str, future: str = "same") -> list[list[int]]:
    """In a new process, as EdgeSimPy keeps everything in global variables."""
    command = [sys.executable, "-c", RUN, str(LAB), city, future]
    done = subprocess.run(command, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.parametrize("city", ["rush_hour", "crowded", "heavy_services"])
def test_every_service_starts_and_some_follow_their_users(city):
    choices = choices_in(city)
    assert 0 not in choices[-1]
    assert choices[-1] != choices[30]


def test_the_same_city_always_gives_the_same_choices():
    assert choices_in("rush_hour") == choices_in("rush_hour")


def test_it_does_not_read_the_future():
    """Until step 100 everything is the same, so the choices have to be too."""
    real, other = choices_in("rush_hour"), choices_in("rush_hour", "other future")
    assert real[:100] == other[:100]
    assert real[-1] != other[-1]
