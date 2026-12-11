# Software vendors: add route optimisation to your product

[← README](../../README.en.md) · [Français](../editeurs.md)

You build software (FSM, ERP, CRM, CMMS, line-of-business app) and want to offer your customers optimised job
scheduling without building an engine. The Scheduler API does the computing; your product keeps the interface,
the data and the customer relationship. This page explains how to integrate it cleanly, based on what we measured on
the real API.

## See the result on your own data in 15 minutes

```bash
pip install "git+https://github.com/bicher20/FSM-API-Copilote"
nomadia essai my-trial --demo     # no key: full path on the local simulator
nomadia essai my-trial --yes      # with the test key: real geocoding, real plan, map
```

Then `nomadia match` maps your data model (technicians, jobs, sites) to the API fields, and
`nomadia snippet --detect .` gives you a client in your product's language (10 languages, tested every week against
the API).

## Recommended architecture

| Rule | Why |
|---|---|
| **Call the API from your server, never from the browser or mobile app** | the key must never leave your infrastructure |
| **One key per environment** (staging, production) and, if you bill usage, **per customer** | track each customer's consumption, revoke without cutting everyone off |
| **Run the computation in a job queue**, then notify the user | the API answers synchronously and stops computing after **45 s**; a UI must not freeze |
| **Split large plans by branch or area** (`nomadia split`), calls in parallel | 50 resources per request at most, and 45 s of computation |
| **Cache geocoding** of customer addresses | 1 credit per batch of 10 addresses; an address doesn't change at every planning run |
| **Keep each date's UTC offset** (`+01:00` in winter, `+02:00` in summer in France) | the API does not convert time zones |
| **Only pin (`fixed_resource_id`, `fixed_start`) what is truly imposed** | pins override every rule, with no warning when they conflict |
| **Log each request's identifier** (`x-request-id` header when the API returns it) | Nomadia support can replay a computation that raises questions |
| **Validate before sending** (`nomadia doctor`, free) | a rejected request costs nothing, but wastes a round trip for the user |

## What the API does, and what it doesn't (self-service offer)

- **Yes**: single- and multi-day routes, skills, promised time slots, priorities and emergencies, breaks,
  unavailability, several depots, technicians starting from home, a choice of goal (less travel, fewer resources,
  punctuality, balanced workload), geocoding.
- **Not in this offer**: paired pickup and delivery, load capacities, continuous re-planning, asynchronous computation
  of very large volumes. `nomadia fit` tells you in 2 minutes whether a need belongs to the full offer (Enterprise
  engine), which you can move to without changing supplier.
- **Good to know**: the engine strictly respects constraints and plans with cautious travel times. Plans hold up in
  the field; in return, on large volumes, it may leave out jobs that a tighter plan would have fitted. The API says
  why for each one: that's the information to show your user (more technicians, wider slots, another split).

## Examples to show your customers

The [live demo](https://bicher20.github.io/FSM-API-Copilote/en/) replays 23 real plans across some twenty
industries. Each plan links to the JSON sent to the API: a good starting point for your own converter.

## Contact

Marouane Bicher, Nomadia, +33 7 80 90 16 25 (email address on the [live demo](https://bicher20.github.io/FSM-API-Copilote/en/)).
