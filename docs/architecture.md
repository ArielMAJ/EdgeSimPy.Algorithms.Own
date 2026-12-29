# Architecture

From the outside to the inside, in the levels of the [C4 model](https://c4model.com). A change that makes one of these
diagrams wrong also changes the diagram, in the same pull request.

This is one part of EdgeSimPy.WEB. The whole system is in [EdgeSimPy.WEB.Sys](https://github.com/ArielMAJ/EdgeSimPy.WEB.Sys/blob/main/docs/architecture.md).

## 1. Context

```mermaid
flowchart LR
    own["EdgeSimPy.Algorithms.Own<br/><i>this repository</i>"] -->|"one fixed commit"| orch["Orch"]
    gpl["EdgeSimPy.Algorithms.GPL<br/><i>from code under the GPL-3.0</i>"] -->|"one fixed commit"| orch
    orch -->|"what is new"| logger["Logger<br/><i>keeps every version</i>"]
    orch -->|"the code, when a simulation starts"| api["API, the simulator"]
    api --> sandbox["Sandbox<br/><i>runs the code</i>"]
```

Nothing here is a service. Orch reads the files from GitHub, and the simulator doesn't know which algorithms exist.

## 2. Components

```mermaid
flowchart LR
    catalog["algorithms.json<br/><i>name, version, paper, whether it is instant</i>"] -->|"id is the name of the file"| code["algorithms/*.py<br/><i>one function algorithm()</i>"]
    tests["tests"] --> catalog
    tests -->|"run in a small city"| code
```

## 3. From a change to the app

```mermaid
flowchart LR
    branch["Branch"] -->|"pull request, tests"| dev
    dev -->|"release pull request"| main
    main --> tag["Tag and GitHub release"]
    main -->|"its commit goes in the settings"| orch["Orch"]
```
