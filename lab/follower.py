"""
The simplest way to follow people: always go to the server that is the closest now.

It predicts nothing and measures no cost. An algorithm that follows people has to be better
than this one, as any is better than those that never move a service.
"""

import edge_sim_py as esp
import networkx as nx


def algorithm(parameters: dict):
    for service in esp.Service.all():
        if service.being_provisioned:
            continue
        here = (
            delay_to_users(service, service.server) if service.server else float("inf")
        )
        for server in sorted(
            esp.EdgeServer.all(), key=lambda s: delay_to_users(service, s)
        ):
            if delay_to_users(service, server) >= here:
                break
            if server.has_capacity_to_host(service):
                service.provision(server)
                break


def delay_to_users(service: esp.Service, server: esp.EdgeServer) -> float:
    delays = delays_from(server.network_switch)
    users = service.application.users
    return sum(delays[user.base_station.network_switch] for user in users) / len(users)


def delays_from(switch: esp.NetworkSwitch) -> dict:
    if not hasattr(switch, "delays"):
        switch.delays = nx.single_source_dijkstra_path_length(
            switch.model.topology, switch, weight="delay"
        )
    return switch.delays
