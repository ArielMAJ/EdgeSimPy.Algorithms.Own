"""
Big cities with people who move, to compare algorithms in situations that look real.

The streets and the network are different things here. People move along the streets, but
the network has districts: a place only talks to another district through the hub of its
own. Two places can be side by side in the street and far from each other in the network.

One step is one second, and one place is about 500 meters wide.
"""

import random
from collections import deque
from dataclasses import dataclass

INFINITE = float("inf")

CAR, BUS, BIKE, WALK = (28, 42), (40, 55), (70, 100), (280, 400)
"""How many seconds it takes to cross one place"""

STREET_LINK = {"delay": 4, "bandwidth": 12.5}
HUB_LINK = {"delay": 3, "bandwidth": 125}
CLOUD_LINK = {"delay": 60, "bandwidth": 125}
WIRELESS_DELAY = 10

IMAGES = {
    "alpine": [5],
    "nginx": [30, 25],
    "python": [48, 12, 17],
    "redis": [27, 8],
    "video": [60, 45, 30],
    "vision": [90, 40, 25],
}


@dataclass
class Plan:
    """What makes a city different from the others."""

    commuters: float = 0.0
    """Share of the people who drive from the suburbs to the center"""
    fans: float = 0.0
    """Share who goes to the stadium, and leaves in the second half"""
    riders: float = 0.0
    """Share in buses, which repeat their route. They share the service of the bus"""
    couriers: float = 0.0
    """Share who delivers in many places"""
    strollers: float = 0.0
    """Share who walks around. The rest stays in one place"""
    river: bool = False
    """A river divides the city. Streets and network only cross it in the bridges"""
    states: tuple = (0, 0, 10, 40, 120)
    """Megabytes in the memory of a service, which are copied when it moves"""
    load: float = 0.7
    """The CPU that the services need, compared to the one in the city"""


PLANS = {
    "rush_hour": Plan(commuters=0.5, riders=0.12, couriers=0.05, strollers=0.08),
    "match_day": Plan(fans=0.45, commuters=0.1, riders=0.12, strollers=0.08),
    "river": Plan(commuters=0.4, riders=0.15, couriers=0.05, strollers=0.1, river=True),
    "deliveries": Plan(couriers=0.35, riders=0.25, strollers=0.1),
    "quiet_day": Plan(commuters=0.08, riders=0.08, couriers=0.04, strollers=0.15),
    "crowded": Plan(
        commuters=0.4, riders=0.12, couriers=0.08, strollers=0.1, load=0.95
    ),
    "heavy_services": Plan(
        commuters=0.4,
        riders=0.15,
        couriers=0.05,
        strollers=0.1,
        states=(60, 120, 250, 400),
    ),
}


def ref(kind: str, number: int) -> dict:
    return {"class": kind, "id": number}


class City:
    def __init__(self, plan: Plan, side: int, people: int, steps: int, seed: int):
        self.plan, self.side, self.people, self.steps = plan, side, people, steps
        self.chance = random.Random(seed)
        self.places = [(x * 2 + y % 2, y) for y in range(side) for x in range(side)]
        self.number = {place: i + 1 for i, place in enumerate(self.places)}
        self.bridges = {round(side * 0.2), round(side * 0.55), round(side * 0.85)}
        self.streets = {place: self._streets_of(place) for place in self.places}
        self.hub_of = self._districts()
        self.data = {
            kind: []
            for kind in (
                "NetworkSwitch NetworkLink BaseStation User ContainerLayer ContainerImage "
                "Service ContainerRegistry Application EdgeServer "
                "CircularDurationAndIntervalAccessPattern"
            ).split()
        }

    def build(self) -> dict:
        for place in self.places:
            self._add_place(place)
        self._add_network()
        self._add_servers()
        self._add_cloud()
        self._add_images()
        self._add_people()
        self._fit_the_load()
        return self.data

    # Streets

    def _streets_of(self, place) -> list:
        x, y = place
        around = [(x - 2, y), (x + 2, y), (x - 1, y - 1), (x + 1, y - 1),
                  (x - 1, y + 1), (x + 1, y + 1)]  # fmt: skip
        return [p for p in around if p in self.number and self._can_cross(place, p)]

    def _can_cross(self, a, b) -> bool:
        if not self.plan.river or self._bank(a) == self._bank(b):
            return True
        return a[1] in self.bridges and b[1] in self.bridges

    def _bank(self, place) -> bool:
        return place[0] >= self.side

    def _route(self, start, end) -> list:
        """One of the shortest ways, as people choose different streets."""
        came_from, queue = {start: None}, deque([start])
        while queue and end not in came_from:
            here = queue.popleft()
            streets = self.streets[here][:]
            self.chance.shuffle(streets)
            for place in streets:
                if place not in came_from:
                    came_from[place] = here
                    queue.append(place)
        route = [end]
        while came_from[route[-1]] is not None:
            route.append(came_from[route[-1]])
        return route[::-1]

    def _near(self, center, distance) -> list:
        return [
            p for p in self.places
            if abs(p[0] - center[0]) / 2 + abs(p[1] - center[1]) / 2 <= distance
        ]  # fmt: skip

    # Network

    def _districts(self) -> dict:
        """The hub of each place. A district never has places of the two sides of a river."""
        size, groups = 5, {}
        for place in self.places:
            groups.setdefault(
                (
                    place[0] // (2 * size),
                    place[1] // size,
                    self.plan.river and self._bank(place),
                ),
                [],
            ).append(place)
        hub_of = {}
        for group in groups.values():
            middle = [sum(axis) / len(group) for axis in zip(*group)]
            hub = min(
                group,
                key=lambda p: (p[0] - middle[0]) ** 2 / 4 + (p[1] - middle[1]) ** 2,
            )
            hub_of |= dict.fromkeys(group, hub)
        return hub_of

    def _add_place(self, place, wireless=WIRELESS_DELAY):
        number = len(self.data["BaseStation"]) + 1
        self.data["NetworkSwitch"].append({
            "attributes": {"id": number, "coordinates": list(place), "active": True,
                           "power_model_parameters": {"chassis_power": 60, "ports_power_consumption": {"125": 1, "12.5": 0.3}}},
            "relationships": {"power_model": "ConteratoNetworkPowerModel", "edge_servers": [], "links": [],
                              "base_station": ref("BaseStation", number)},
        })  # fmt: skip
        self.data["BaseStation"].append({
            "attributes": {"id": number, "coordinates": list(place), "wireless_delay": wireless},
            "relationships": {"users": [], "edge_servers": [], "network_switch": ref("NetworkSwitch", number)},
        })  # fmt: skip
        return number

    def _add_link(self, a: int, b: int, kind: dict):
        self.data["NetworkLink"].append({
            "attributes": {"id": len(self.data["NetworkLink"]) + 1, **kind, "bandwidth_demand": 0, "active": True},
            "relationships": {"topology": ref("Topology", 1), "active_flows": [], "applications": [],
                              "nodes": [ref("NetworkSwitch", a), ref("NetworkSwitch", b)]},
        })  # fmt: skip

    def _add_network(self):
        linked = set()

        def link(a, b, kind):
            pair = frozenset((a, b))
            if a != b and pair not in linked:
                linked.add(pair)
                self._add_link(self.number[a], self.number[b], kind)

        # In each district the cables open from the hub, and few places have a second one
        for hub in sorted(set(self.hub_of.values())):
            seen, queue = {hub}, deque([hub])
            while queue:
                here = queue.popleft()
                for place in self.streets[here]:
                    if self.hub_of[place] != hub:
                        continue
                    if place not in seen:
                        seen.add(place)
                        queue.append(place)
                        link(here, place, STREET_LINK)
                    elif self.chance.random() < 0.08:
                        link(here, place, STREET_LINK)
            for place in self.places:
                if self.hub_of[place] == hub and place not in seen:
                    link(hub, place, STREET_LINK)
        # Hubs of districts that touch each other are connected, by the bridges if needed
        for place in self.places:
            for other in self.streets[place]:
                link(self.hub_of[place], self.hub_of[other], HUB_LINK)

    # Servers

    def _add_server(
        self, station: int, place, name: str, cpu: int, memory: int, power: int
    ):
        number = len(self.data["EdgeServer"]) + 1
        self.data["EdgeServer"].append({
            "attributes": {"id": number, "available": True, "model_name": name, "cpu": cpu, "memory": memory,
                           "disk": 131072, "cpu_demand": 0, "memory_demand": 0, "disk_demand": 0,
                           "coordinates": list(place), "max_concurrent_layer_downloads": 3, "active": True,
                           "power_model_parameters": {"max_power_consumption": power, "static_power_percentage": 0.3},
                           "infrastructure_provider": 1},
            "relationships": {"power_model": "LinearServerPowerModel", "base_station": ref("BaseStation", station),
                              "network_switch": ref("NetworkSwitch", station), "services": [], "container_layers": [],
                              "container_images": [], "container_registries": []},
        })  # fmt: skip
        for kind in ("BaseStation", "NetworkSwitch"):
            self.data[kind][station - 1]["relationships"]["edge_servers"].append(
                ref("EdgeServer", number)
            )

    def _add_servers(self):
        """A big one in each hub, and small ones in some places, more of them in the center."""
        hubs = sorted(set(self.hub_of.values()), key=self._from_center)
        for hub in hubs:
            self._add_server(self.number[hub], hub, "Hub server", 32, 65536, 550)
        others = [p for p in self.places if p not in hubs]
        weight = [1 / (1 + self._from_center(p) / 4) for p in others]
        chosen = set()
        while len(chosen) < len(self.places) // 7:
            chosen.add(self.chance.choices(others, weight)[0])
        for place in sorted(chosen):
            cpu = self.chance.choice([8, 8, 12])
            self._add_server(
                self.number[place], place, "Street server", cpu, cpu * 2048, 180
            )

    def _from_center(self, place) -> float:
        return abs(place[0] - self.side) / 2 + abs(place[1] - self.side / 2)

    def _add_cloud(self):
        place = (self.side, -50)
        station = self._add_place(place)
        main_hub = min(set(self.hub_of.values()), key=self._from_center)
        self._add_link(self.number[main_hub], station, CLOUD_LINK)
        self._add_server(station, place, "Cloud", 100000, 100000000, 0)
        cloud = self.data["EdgeServer"][-1]["attributes"]
        cloud["power_model_parameters"]["max_power_consumption"] = 1
        cloud["disk"] = 100000000

    def _add_images(self):
        host = self.data["EdgeServer"][0]
        server = ref("EdgeServer", 1)
        total = 0
        for name, sizes in {"registry": [2, 7], **IMAGES}.items():
            digests = []
            for size in sizes:
                number = len(self.data["ContainerLayer"]) + 1
                digests.append(f"sha256:layer{number}")
                self.data["ContainerLayer"].append({
                    "attributes": {"id": number, "digest": digests[-1], "size": size, "instruction": f"ADD {name}"},
                    "relationships": {"server": server},
                })  # fmt: skip
                host["relationships"]["container_layers"].append(
                    ref("ContainerLayer", number)
                )
                total += size
            number = len(self.data["ContainerImage"]) + 1
            self.data["ContainerImage"].append({
                "attributes": {"id": number, "name": name, "tag": "", "digest": f"sha256:{name}",
                               "layers_digests": digests, "architecture": ""},
                "relationships": {"server": server},
            })  # fmt: skip
            host["relationships"]["container_images"].append(
                ref("ContainerImage", number)
            )
        self.data["ContainerRegistry"].append(
            {
                "attributes": {"id": 1, "cpu_demand": 1, "memory_demand": 1024},
                "relationships": {"server": server},
            }
        )
        host["relationships"]["container_registries"].append(
            ref("ContainerRegistry", 1)
        )
        host["attributes"] |= {
            "cpu_demand": 1,
            "memory_demand": 1024,
            "disk_demand": total,
        }

    # People

    def _add_people(self):
        plan, count = self.plan, self.people
        riders = round(count * plan.riders)
        while riders > 0:
            group = min(riders, self.chance.randint(4, 9))
            trace = self._bus()
            self._add_application([trace] * group, shared=True)
            riders -= group
        for share, movement in (
            (plan.commuters, self._commuter),
            (plan.fans, self._fan),
            (plan.couriers, self._courier),
            (plan.strollers, self._stroller),
        ):
            for _ in range(round(count * share)):
                self._add_application([movement()])
        staying = count - len(self.data["User"])
        while staying > 0:
            # Neighbors who use the same service, as a game or the cameras of a building
            group = min(staying, self.chance.choice([1, 1, 1, 3, 5]))
            home = self.chance.choice(self.places)
            near = self._near(home, 1)
            self._add_application(
                [self._stay(self.chance.choice(near)) for _ in range(group)],
                shared=group > 1,
            )
            staying -= group

    def _stay(self, place) -> list:
        return [list(place)] * (self.steps + 2)

    def _travel(self, stops: list, speed: tuple, rest=(0, 0), wait=0) -> list:
        """Where someone is in each second, going from one stop to the next."""
        trace, here = [stops[0]] * wait, stops[0]
        pace = self.chance.uniform(*speed)
        for stop in stops[1:]:
            for place in self._route(here, stop)[:-1]:
                # Traffic lights and traffic: no two places take the same time
                trace += [place] * max(1, round(pace * self.chance.uniform(0.8, 1.25)))
            here = stop
            trace += [here] * self.chance.randint(*rest)
            if len(trace) > self.steps + 2:
                break
        trace += [here] * (self.steps + 2 - len(trace))
        return [list(place) for place in trace[: self.steps + 2]]

    def _commuter(self):
        suburbs = [p for p in self.places if self._from_center(p) > self.side * 0.35]
        center = [p for p in self.places if self._from_center(p) < self.side * 0.22]
        home, work = self.chance.choice(suburbs), self.chance.choice(center)
        return self._travel(
            [home, work], CAR, wait=self.chance.randint(0, self.steps // 2)
        )

    def _fan(self):
        gates = self._near((self.side // 2, self.side // 4), 1.5)
        home, gate = self.chance.choice(self.places), self.chance.choice(gates)
        wait = self.chance.randint(0, self.steps // 5)
        match = self.chance.randint(self.steps // 3, self.steps // 2)
        return self._travel([home, gate, home], CAR, rest=(match, match), wait=wait)

    def _courier(self):
        stops = [self.chance.choice(self.places)]
        while len(stops) < 12:
            stops.append(self.chance.choice(self._near(stops[-1], 4)))
        return self._travel(stops, self.chance.choice([CAR, BIKE]), rest=(20, 60))

    def _stroller(self):
        start = self.chance.choice(self.places)
        return self._travel([start, self.chance.choice(self._near(start, 3))], WALK)

    def _bus(self):
        """It goes around the same stops again and again."""
        first = self.chance.choice(self.places)
        stops = [first] + [
            self.chance.choice(self._near(first, self.side * 0.25)) for _ in range(2)
        ]
        ahead = self.chance.randrange(3)
        return self._travel(
            [stops[(ahead + i) % 3] for i in range(30)], BUS, rest=(5, 15)
        )

    # Applications

    def _tolerated_delay(self) -> int:
        kind = self.chance.random()
        if kind < 0.3:
            return self.chance.randint(18, 26)  # Augmented reality, driving
        if kind < 0.75:
            return self.chance.randint(26, 40)  # Games, video calls
        return self.chance.randint(85, 130)  # Messages, maps

    def _add_application(self, traces: list, shared=False):
        number = len(self.data["Application"]) + 1
        services = []
        for _ in range(2 if self.chance.random() < 0.15 else 1):
            identifier = len(self.data["Service"]) + 1
            image = self.chance.choice(list(IMAGES))
            cpu = self.chance.choice([2, 3, 4] if shared else [1, 1, 2, 2, 4])
            self.data["Service"].append({
                "attributes": {"id": identifier, "label": image, "state": self.chance.choice(self.plan.states),
                               "_available": False, "cpu_demand": cpu, "memory_demand": cpu * 1024,
                               "image_digest": f"sha256:{image}", "privacy_requirement": 1},
                "relationships": {"application": ref("Application", number), "server": None},
            })  # fmt: skip
            services.append(ref("Service", identifier))
        tolerated = self._tolerated_delay() + 10 * (len(services) - 1)
        users = [self._add_user(trace, number, tolerated) for trace in traces]
        self.data["Application"].append(
            {
                "attributes": {"id": number, "label": ""},
                "relationships": {"services": services, "users": users},
            }
        )

    def _add_user(self, trace: list, app: int, tolerated: int) -> dict:
        number = len(self.data["User"]) + 1
        station = self.number[tuple(trace[0])]
        always = self.chance.random() < 0.7
        duration = INFINITE if always else self.chance.randint(60, 240)
        interval = 0 if always else self.chance.randint(20, 90)
        pattern = "CircularDurationAndIntervalAccessPattern"
        first = {"start": 1, "end": duration, "duration": duration, "waiting_time": 0, "access_time": 0,
                 "interval": interval, "next_access": 1 + duration + interval}  # fmt: skip
        self.data[pattern].append({
            "attributes": {"id": number, "duration_values": [duration], "interval_values": [interval], "history": [first]},
            "relationships": {"user": ref("User", number), "app": ref("Application", app)},
        })  # fmt: skip
        self.data["User"].append({
            "attributes": {"id": number, "coordinates": trace[0], "coordinates_trace": trace,
                           "delays": {str(app): None}, "delay_slas": {str(app): tolerated}, "communication_paths": {},
                           "making_requests": {str(app): {"1": True}}, "providers_trust": {"1": 2}},
            "relationships": {"access_patterns": {str(app): ref(pattern, number)}, "mobility_model": "pathway",
                              "applications": [ref("Application", app)], "base_station": ref("BaseStation", station)},
        })  # fmt: skip
        self.data["BaseStation"][station - 1]["relationships"]["users"].append(
            ref("User", number)
        )
        return ref("User", number)

    def _fit_the_load(self):
        """Changes the size of the street servers, until the city is as full as planned."""
        needed = sum(s["attributes"]["cpu_demand"] for s in self.data["Service"])
        edge = [
            s["attributes"]
            for s in self.data["EdgeServer"]
            if s["attributes"]["model_name"] != "Cloud"
        ]
        factor = needed / self.plan.load / sum(s["cpu"] for s in edge)
        for server in edge:
            server["cpu"] = max(4, round(server["cpu"] * factor))
            server["memory"] = server["cpu"] * 2048


def build_city(name: str, seed: int, side=20, people=600, steps=600) -> dict:
    return City(PLANS[name], side, people, steps, seed).build()
