# Lab

Where [Ignis Next](../algorithms/ignis_next.py) was made, and where the next ideas are tested. The app doesn't show what is only here.

| File | What it is |
| --- | --- |
| [follower.py](follower.py) | The simplest way to follow people, to compare with |
| [city.py](city.py) | Makes the cities |
| [compare.py](compare.py) | Runs algorithms in the same cities, each simulation in its own process |

## The cities

One step is one second, and one place is about 500 meters wide. The network has districts, so two places side by side can be 4 to 27 ms from each other.

| City | What happens |
| --- | --- |
| `rush_hour` | Half of the people drive to the center |
| `match_day` | Almost half goes to the stadium, and leaves later |
| `river` | Streets and network only cross the river in the bridges |
| `deliveries` | Couriers and buses |
| `quiet_day` | Most people stay where they are |
| `crowded` | The services need 95% of the CPU of the city |
| `heavy_services` | Games and video, with a lot of memory to copy in each move |

## How to run

```bash
python lab/compare.py --cities rush_hour river --seeds 1 2 --algorithms ignis_next follower ignis
```

It also finds the algorithms of EdgeSimPy.Algorithms.GPL, when that repository is beside this one.

## Results

28 cities that were never used to choose the settings: 4 of each kind, with 400 places, 600 people and 600 steps.

| Algorithm | Answers on time | Average delay | Waiting |
| --- | --- | --- | --- |
| **ignis_next** | **96.2%** | 20.4 ms | 1.9% |
| argos_instant | 91.2% | 20.2 ms | 0% |
| faticanti_instant | 88.1% | 21.2 ms | 0% |
| argos | 87.4% | 20.3 ms | 3.9% |
| follower | 86.4% | 17.7 ms | 9.5% |
| faticanti | 84.1% | 21.3 ms | 4.2% |
| ignis_instant | 83.8% | 22.4 ms | 0% |
| ignis | 79.6% | 22.5 ms | 4.7% |
| thea_instant | 73.0% | 41.9 ms | 0% |
| thea | 70.6% | 42.3 ms | 3.5% |

About 1.1% of the requests can't be on time with any algorithm, as no server is close enough.

What to know before using these numbers:

- Only `ignis_next` and `follower` move services after they start because their users moved. The others weren't made for that.
- The instant ones have no download time, so they start with an advantage.
- Thea, Argos and Faticanti were made for one user per application, and only look at the first one. Here some services are shared.
- The cities are invented. They look like real situations, but aren't measurements of a real city.
- In 6 cities with 900 places and 1,500 people, `ignis_next` won 4 against `argos_instant`. It lost the 2 with heavy services, by about half a point.

## What was learned

| Idea | Effect on answers on time |
| --- | --- |
| Distance on the map, instead of the delay of the network | -7.6 points |
| Counting hops, instead of adding the delay of each one | -1.3 points |
| No negotiation | -1.4 points |
| No prediction | -0.1 points, and up to -0.5 with heavy services |
| Looking 180 steps ahead, instead of 90 | -1.2 points |

Each one was measured when it was tried, with the settings of that moment.
