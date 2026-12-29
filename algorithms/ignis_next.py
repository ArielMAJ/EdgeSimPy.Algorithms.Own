"""
One agent per service follows its users through the network, without running after them.

In each step, the agents whose users moved do what a person in their place would do:

1. Observe: where are my users, and where did they come from?
2. Predict: where will they be in the next minute?
3. Evaluate: how bad would the answers be from each server?
4. Decide: is it worth moving, as people wait while I move? And is it already time to go?
5. Negotiate: the best server is full. Does a service there lose less by leaving than I win?

Distances are always the ones of the network, never the ones of the map: a server on the
other side of the street can be many hops away.

The agents only know where people are and where they were. EdgeSimPy also has the places
where each user will be (coordinates_trace), and reading them would be cheating.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from math import hypot, inf
from statistics import median
from typing import NamedTuple

import edge_sim_py as esp
import networkx as nx
from loguru import logger

# What the agents want

LATE_ANSWER = 1.0
"""How bad it is, in each step, to answer later than the user accepts or not at all"""

SLOW_ANSWER = 0.01
"""How bad each millisecond of an answer is, also when it is on time"""

IDLE_USER = 0.5
"""How much a user who isn't asking for anything now matters, compared to one who is"""

# How they decide

LOOK_AHEAD = 60
"""How many steps in the future matter. Further than this, the predictions are mostly wrong"""

SOON = 12
"""A move has to be good already in the first steps after arriving, and not only later"""

CAUTION = 1.5
"""How many times more than its cost a move has to win"""

SMALLEST_WIN = 3.0
"""Below this it isn't worth moving, even when it costs nothing"""

PATIENCE = 60
"""How many steps an agent waits to think again when its users don't move"""

BUSY = 2
"""How many steps it waits when a service is leaving to make room for it"""

# How the services start

HURRY = 1.5
"""How much the wait of its own users matters when a service chooses its first server"""

SOLIDARITY = 0.3
"""How much the wait of everybody else matters, as downloads share the same network"""

# How people move

USUAL_PACE = 40
"""How many steps it takes to cross a place, for someone who was never seen crossing one"""

RESTING = 1.3
"""Who stays in a place this many times longer than usual has arrived, and isn't passing"""

LIKELY_PLACES = 3
"""How many next places are considered for a user in each place"""


def algorithm(parameters: dict):
    team = Team.of_this_simulation()
    team.observe(parameters["current_step"])
    for agent in team.who_should_think():
        agent.think()


class Need(NamedTuple):
    """Answers that will be needed in a place."""

    amount: float
    accepted_delay: float
    place: esp.BaseStation


class Team:
    """The agents, and what all of them know."""

    current = None

    def __init__(self):
        self.model = esp.Topology.first().model
        self.step = 0
        self.network = Network()
        self.downloads = Downloads(self.network)
        self.movement = Movement()
        self.agents = {
            service.id: ServiceAgent(service, self) for service in esp.Service.all()
        }

    @classmethod
    def of_this_simulation(cls) -> "Team":
        if cls.current is None or cls.current.model is not esp.Topology.first().model:
            cls.current = cls()
        return cls.current

    def observe(self, step: int):
        self.step = step
        for user in esp.User.all():
            if self.movement.saw_a_change(user, step):
                self._warn_the_agents_of(user)

    def _warn_the_agents_of(self, user: esp.User):
        for application in user.applications:
            for service in application.services:
                self.agents[service.id].think_again_in(0)

    def who_should_think(self) -> list["ServiceAgent"]:
        """First the services that never started, and among them the ones with more users."""
        ready = [agent for agent in self.agents.values() if agent.should_think()]
        return sorted(
            ready, key=lambda a: (a.is_placed, -len(a.users), a.accepted_delay)
        )

    def people_without_service(self) -> int:
        return sum(
            len(agent.users) for agent in self.agents.values() if not agent.is_placed
        )


class Network:
    """How far things are from each other in the network."""

    def __init__(self):
        self.topology = esp.Topology.first()
        self.slowest_link = min(link.bandwidth for link in esp.NetworkLink.all())
        self._delays = {}

    def delays_from(self, switch: esp.NetworkSwitch) -> dict:
        """The delay to every other switch: the sum of each hop in the best path."""
        if switch not in self._delays:
            self._delays[switch] = nx.single_source_dijkstra_path_length(
                self.topology, switch, weight="delay"
            )
        return self._delays[switch]

    def delay_through(self, switches: list[esp.NetworkSwitch]) -> float:
        return sum(
            self.delays_from(a).get(b, inf) for a, b in zip(switches, switches[1:])
        )

    def bandwidth_of(self, switch: esp.NetworkSwitch) -> list[float]:
        return [link["bandwidth"] for link in self.topology[switch].values()]


class Downloads:
    """How long the image of a service takes to arrive to a server."""

    def __init__(self, network: Network):
        self.network = network
        self.size_of = {layer.digest: layer.size for layer in esp.ContainerLayer.all()}
        self.layers_of = {
            image.digest: image.layers_digests for image in esp.ContainerImage.all()
        }
        registry = esp.ContainerRegistry.first().server
        self.registry_bandwidth = sum(network.bandwidth_of(registry.network_switch))

    def steps_until_ready(self, service: esp.Service, server: esp.EdgeServer) -> float:
        there = {layer.digest for layer in server.container_layers}
        if there.issuperset(self.layers_of[service.image_digest]):
            return 1
        coming = self._coming_to(server)
        for_this_server = sum(coming.values()) + self._new_megabytes(service, server)
        for_everybody = sum(
            sum(self._coming_to(other).values()) for other in esp.EdgeServer.all()
        )
        fastest_link = max(self.network.bandwidth_of(server.network_switch))
        return 2 + max(
            for_this_server / fastest_link, for_everybody / self.registry_bandwidth
        )

    def delay_for_others(self, service: esp.Service, server: esp.EdgeServer) -> float:
        """How many more steps the other downloads take because of this one."""
        return self._new_megabytes(service, server) / self.registry_bandwidth

    def _new_megabytes(self, service: esp.Service, server: esp.EdgeServer) -> float:
        known = {layer.digest for layer in server.container_layers} | set(
            self._coming_to(server)
        )
        return sum(
            self.size_of[layer]
            for layer in self.layers_of[service.image_digest]
            if layer not in known
        )

    def _coming_to(self, server: esp.EdgeServer) -> dict:
        """The megabytes still missing of each layer that the server already asked for."""
        waiting = {layer.digest: layer.size for layer in server.waiting_queue}
        arriving = {
            flow.metadata["object"].digest: flow.data_to_transfer
            for flow in server.download_queue
        }
        return waiting | arriving


@dataclass
class Journey:
    """What was seen of one user."""

    places: list = field(default_factory=list)
    arrived_at: int = 0
    stays: list = field(default_factory=list)
    habits: dict = field(default_factory=lambda: defaultdict(Counter))

    @property
    def here(self) -> esp.BaseStation:
        return self.places[-1]

    @property
    def before(self) -> esp.BaseStation | None:
        return self.places[-2] if len(self.places) > 1 else None

    @property
    def pace(self) -> float:
        """How many steps this person usually takes to cross a place. One long stop doesn't change it."""
        return median(self.stays[-5:]) if self.stays else USUAL_PACE

    def is_resting(self, step: int) -> bool:
        return self.before is None or step - self.arrived_at > RESTING * self.pace


class Movement:
    """Learns how people move in this city, and predicts where they will be."""

    def __init__(self):
        self.journeys = defaultdict(Journey)
        self.city_habits = defaultdict(Counter)
        self._around = {}

    # Learn

    def saw_a_change(self, user: esp.User, step: int) -> bool:
        journey, place = self.journeys[user.id], user.base_station
        if journey.places and journey.here is place:
            return False
        if journey.places:
            self._learn(journey, place, step)
        journey.places.append(place)
        journey.arrived_at = step
        return True

    def _learn(self, journey: Journey, next_place: esp.BaseStation, step: int):
        way = (journey.before, journey.here)
        journey.habits[way][next_place] += 1
        self.city_habits[way][next_place] += 1
        if journey.before:
            journey.stays.append(step - journey.arrived_at)

    # Predict

    def predict(
        self, user: esp.User, step: int, start: float, end: float
    ) -> dict[esp.BaseStation, float]:
        """In which places the user should be between two moments from now, and for how many steps."""
        journey = self.journeys[user.id]
        if journey.is_resting(step):
            return {journey.here: end - start}
        steps_in = Counter()
        arrives, leaves = 0, max(1, journey.pace - (step - journey.arrived_at))
        possible = {(journey.before, journey.here): 1.0}
        while arrives < end and possible:
            inside = min(end, leaves) - max(start, arrives)
            for (_, place), chance in possible.items():
                steps_in[place] += chance * max(0, inside)
            arrives, leaves = leaves, leaves + journey.pace
            possible = self._one_place_further(journey, possible)
        return steps_in

    def _one_place_further(self, journey: Journey, possible: dict) -> dict:
        chances = Counter()
        for (before, here), chance in possible.items():
            for place, share in self._next_places(journey, before, here).items():
                chances[here, place] += chance * share
        return {
            way: chance
            for way, chance in chances.most_common(2 * LIKELY_PLACES)
            if chance > 0.05
        }

    def _next_places(
        self, journey: Journey, before, here
    ) -> dict[esp.BaseStation, float]:
        """What this person does here counts more than what others do, and that more than going straight."""
        votes = Counter()
        for place in self._places_around(here):
            if place is not before:
                votes[place] += 0.5 * self._keeps_direction(journey, here, place)
        for place, times in self.city_habits[before, here].items():
            votes[place] += times
        for place, times in journey.habits[before, here].items():
            votes[place] += 5 * times
        likely = votes.most_common(LIKELY_PLACES)
        total = sum(count for _, count in likely)
        return {place: count / total for place, count in likely if count}

    def _keeps_direction(self, journey: Journey, here, place) -> float:
        """From 0, when it goes back or to the side, to 1, when it is the direction of the last places."""
        origin = journey.places[-4:][0]
        came = [b - a for a, b in zip(origin.coordinates, here.coordinates)]
        goes = [b - a for a, b in zip(here.coordinates, place.coordinates)]
        size = hypot(*came) * hypot(*goes)
        if not size:
            return 0.5
        return max(0.0, sum(a * b for a, b in zip(came, goes)) / size) ** 3

    def _places_around(self, here: esp.BaseStation) -> list[esp.BaseStation]:
        """People walk in the streets, so here, and only here, the distance is the one of the map."""
        if here not in self._around:

            def distance(place):
                return hypot(
                    *(a - b for a, b in zip(place.coordinates, here.coordinates))
                )

            others = [place for place in esp.BaseStation.all() if place is not here]
            self._around[here] = sorted(others, key=distance)[:6]
        return self._around[here]


class ServiceAgent:
    """Takes care of one service."""

    def __init__(self, service: esp.Service, team: Team):
        self.service, self.team = service, team
        self.users = service.application.users
        self.application = str(service.application.id)
        self.accepted_delay = min(
            (user.delay_slas[self.application] for user in self.users), default=inf
        )
        self.next_thought = 0

    @property
    def is_placed(self) -> bool:
        return self.service.server is not None

    @property
    def is_moving(self) -> bool:
        return self.service.being_provisioned

    @property
    def host(self) -> esp.EdgeServer | None:
        """The server where the service is, or the one where it is going to."""
        return (
            self.service._migrations[-1]["target"]
            if self.is_moving
            else self.service.server
        )

    def should_think(self) -> bool:
        return not self.is_moving and (
            not self.is_placed or self.team.step >= self.next_thought
        )

    def think_again_in(self, steps: int):
        self.next_thought = self.team.step + steps

    def think(self):
        self.think_again_in(PATIENCE)
        if self.is_placed:
            self._look_for_a_better_server()
        else:
            self._start_somewhere()

    # Predict

    def expected_needs(self, start: float = 0, end: float = LOOK_AHEAD) -> list[Need]:
        """Where the users will need answers between two moments from now."""
        return [
            Need(
                self._importance_of(user) * steps,
                user.delay_slas[self.application],
                place,
            )
            for user in self.users
            for place, steps in self.team.movement.predict(
                user, self.team.step, start, end
            ).items()
        ]

    def _importance_of(self, user: esp.User) -> float:
        is_asking = user.making_requests[self.application].get(
            str(self.team.step), False
        )
        return 1.0 if is_asking else IDLE_USER

    # Evaluate

    def harm(self, server: esp.EdgeServer, needs: list[Need]) -> float:
        """How bad the answers to all these needs would be from this server."""
        switches = self._switches_of_the_application(server)
        between_services = self.team.network.delay_through(switches)
        to_place = self.team.network.delays_from(switches[0])
        total = 0.0
        for amount, accepted_delay, place in needs:
            delay = (
                place.wireless_delay
                + to_place.get(place.network_switch, inf)
                + between_services
            )
            total += amount * (
                SLOW_ANSWER * delay + LATE_ANSWER * (delay > accepted_delay)
            )
        return total

    def _switches_of_the_application(
        self, server: esp.EdgeServer
    ) -> list[esp.NetworkSwitch]:
        """A request goes through every service of the application, in order."""
        hosts = [
            server if service is self.service else self.team.agents[service.id].host
            for service in self.service.application.services
        ]
        return [host.network_switch for host in hosts if host]

    def servers_from_the_best(
        self, needs: list[Need]
    ) -> list[tuple[float, esp.EdgeServer]]:
        options = [
            (self.harm(server, needs), server) for server in esp.EdgeServer.all()
        ]
        return sorted(options, key=lambda option: (option[0], option[1].id))

    def cost_of_moving(self) -> float:
        """People wait while the state of the service is copied."""
        if not self.service.state:
            return 0.0
        steps = 1 + self.service.state / self.team.network.slowest_link
        return LATE_ANSWER * len(self.users) * steps

    # Decide

    def _start_somewhere(self):
        """A server that is ready soon can be better than the closest one. Getting closer is for later."""
        needs = self.expected_needs()
        with_room = [
            server
            for server in esp.EdgeServer.all()
            if server.has_capacity_to_host(self.service)
        ]
        if with_room:
            self._go_to(
                min(
                    with_room,
                    key=lambda s: (
                        self.harm(s, needs) + self._harm_of_starting_in(s),
                        s.id,
                    ),
                )
            )

    def _harm_of_starting_in(self, server: esp.EdgeServer) -> float:
        downloads, everybody = self.team.downloads, self.team.people_without_service()
        own_wait = len(self.users) * downloads.steps_until_ready(self.service, server)
        wait_of_others = everybody * downloads.delay_for_others(self.service, server)
        return LATE_ANSWER * HURRY * (own_wait + SOLIDARITY * wait_of_others)

    def _look_for_a_better_server(self):
        needs = self.expected_needs()
        harm_here = self.harm(self.service.server, needs)
        for harm, server in self.servers_from_the_best(needs):
            win = harm_here - harm - CAUTION * self.cost_of_moving()
            if win < SMALLEST_WIN:
                return
            if not self._is_time_to_go_to(server):
                self.think_again_in(SOON // 2)
            elif server.has_capacity_to_host(self.service):
                return self._go_to(server)
            elif self._negotiate(server, win):
                return self.think_again_in(BUSY)

    def _is_time_to_go_to(self, server: esp.EdgeServer) -> bool:
        """Going too early leaves the users who are still here."""
        arrival = self.team.downloads.steps_until_ready(self.service, server)
        needs = self.expected_needs(arrival, arrival + SOON)
        return self.harm(server, needs) < self.harm(self.service.server, needs)

    def _go_to(self, server: esp.EdgeServer):
        logger.info(f"Service {self.service.id} goes to server {server.id}")
        self.service.provision(server)

    # Negotiate

    def _negotiate(self, server: esp.EdgeServer, win: float) -> bool:
        """Asks for room. The service that loses the least leaves, if I win more than it loses."""
        offers = [
            (*offer, neighbor)
            for neighbor in self._neighbors_who_could_make_room(server)
            if (offer := neighbor.offer_to_leave())
        ]
        if not offers:
            return False
        price, destination, neighbor = min(
            offers, key=lambda offer: (offer[0], offer[2].service.id)
        )
        if win - CAUTION * price < SMALLEST_WIN:
            return False
        logger.info(
            f"Service {neighbor.service.id} makes room in server {server.id} for service {self.service.id}"
        )
        neighbor._go_to(destination)
        return True

    def _neighbors_who_could_make_room(
        self, server: esp.EdgeServer
    ) -> list["ServiceAgent"]:
        neighbors = [self.team.agents[service.id] for service in server.services]
        return [
            n
            for n in neighbors
            if not n.is_moving and self._would_fit_without(n.service, server)
        ]

    def _would_fit_without(self, other: esp.Service, server: esp.EdgeServer) -> bool:
        cpu = server.cpu - server.cpu_demand + other.cpu_demand
        memory = server.memory - server.memory_demand + other.memory_demand
        return cpu >= self.service.cpu_demand and memory >= self.service.memory_demand

    def offer_to_leave(self) -> tuple[float, esp.EdgeServer] | None:
        """What this service loses in the best of the other servers with room, and which one it is."""
        needs = self.expected_needs()
        harm_here = self.harm(self.service.server, needs)
        for harm, server in self.servers_from_the_best(needs):
            if server is not self.service.server and server.has_capacity_to_host(
                self.service
            ):
                return max(0.0, harm - harm_here) + self.cost_of_moving(), server
        return None
