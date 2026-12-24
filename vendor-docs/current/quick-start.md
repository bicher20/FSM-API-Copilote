---
agentTools:
  projectIndex: https://scheduler-json-api.readme.io/llms.txt
---

# Quick start

Make your first call to Scheduler API in a few minutes.

Scheduler API optimizes field service and delivery schedules. Send your jobs, locations and resources: you get back the best plan — who does what, when, and in which order.

## Before you start

You need an API key. See [API keys](https://scheduler-json-api.readme.io/reference/api-keys) to create one in the Nomadia Portal Scheduler.

## 1. Send your data

`POST https://scheduler-api.nomadia-app.com/api/v1/schedule`

A request describes **what** must be done (`jobs`), **where** (`locations`) and **who** can do it (`resources`). Minimal example: 2 jobs (the second one high-priority, to start as early as possible), 1 technician starting and ending at the depot.

```bash
curl -X POST https://scheduler-api.nomadia-app.com/api/v1/schedule \
  -H "Content-Type: application/json" \
  -H "x-api-key: YOUR_API_KEY" \
  -d '{
    "locations": [
      { "id": "DEPOT", "latitude": 48.8566, "longitude": 2.3522 },
      { "id": "LOC-1", "latitude": 48.8738, "longitude": 2.2950 },
      { "id": "LOC-2", "latitude": 48.8462, "longitude": 2.3372 }
    ],
    "jobs": [
      { "id": "JOB-1", "location_id": "LOC-1", "duration": "PT30M",
        "time_window": { "earliest_start": "2026-11-02T08:00:00+01:00",
                         "latest_start":   "2026-11-02T18:00:00+01:00" } },
      { "id": "JOB-2", "location_id": "LOC-2", "duration": "PT45M", "priority": "high",
        "time_window": { "earliest_start": "2026-11-02T08:00:00+01:00",
                         "latest_start":   "2026-11-02T12:00:00+01:00",
                         "start_preference": "earliest" } }
    ],
    "resources": [
      { "id": "RES-1", "start_location_id": "DEPOT", "end_location_id": "DEPOT",
        "shifts": [ { "start": "2026-11-02T08:00:00+01:00",
                      "end":   "2026-11-02T18:00:00+01:00" } ] }
    ]
  }'
```

Good to know:

* IDs are your own identifiers: they are returned as-is in the response.
* **Every date needs a time zone offset** (ISO 8601: `2026-11-02T08:00:00+01:00` or `2026-11-02T07:00:00Z`). The scheduler works in UTC, including for travel times that depend on the time of day, and **all dates in the response are in UTC** (`Z`). Durations use ISO 8601 too (`PT30M` = 30 minutes). Every job needs a `duration`.
* **Unknown fields are rejected** with a `400` that names them, so a typo never goes unnoticed.
* Up to **2,000 jobs** and **50 resources** per request, and a request body of at most **1 MB** (larger bodies are rejected before reaching the API, without the usual JSON error body).
* The call is **synchronous**: the optimized plan comes back in the response, usually within a few seconds (up to about 45 seconds for the largest requests).

## 2. Read the result

```json
{
  "summary": {
    "jobs_submitted": 2, "jobs_allocated": 2, "jobs_unallocated": 0, "resources_used": 1,
    "work_time": "PT1H15M", "travel_time": "PT55M", "distance_in_metres": 16800,
    "on_time_starts": 2, "late_starts": 0
  },
  "routes": [
    { "resource_id": "RES-1",
      "summary": { "jobs": 2, "start": "2026-11-02T07:00:00Z", "end": "2026-11-02T09:10:00Z",
                   "work_time": "PT1H15M", "travel_time": "PT55M", "break_time": "PT0S",
                   "distance_in_metres": 16800, "late_starts": 0 },
      "steps": [
        { "type": "travel", "start": "2026-11-02T07:00:00Z", "end": "2026-11-02T07:15:00Z",
          "start_location_id": "DEPOT", "end_location_id": "LOC-2", "distance_in_metres": 4100 },
        { "type": "visit", "start": "2026-11-02T07:15:00Z", "end": "2026-11-02T08:00:00Z",
          "job_id": "JOB-2", "visit_id": 1, "location_id": "LOC-2" },
        { "type": "travel", "start": "2026-11-02T08:00:00Z", "end": "2026-11-02T08:20:00Z",
          "start_location_id": "LOC-2", "end_location_id": "LOC-1", "distance_in_metres": 6800 },
        { "type": "visit", "start": "2026-11-02T08:20:00Z", "end": "2026-11-02T08:50:00Z",
          "job_id": "JOB-1", "visit_id": 1, "location_id": "LOC-1" },
        { "type": "travel", "start": "2026-11-02T08:50:00Z", "end": "2026-11-02T09:10:00Z",
          "start_location_id": "LOC-1", "end_location_id": "DEPOT", "distance_in_metres": 5900 }
      ] }
  ],
  "unallocated_job_reasons": [],
  "usage": { "credits_consumed": 7, "credits_out_of_plan": 0, "credit_balance": 993,
             "plan": "trial", "credits_expire_on": "2026-12-31" }
}
```

| Field                     | What it tells you                                                                                   |
| ------------------------- | --------------------------------------------------------------------------------------------------- |
| `summary`                 | Key figures of the whole plan: jobs allocated, resources used, work and travel time, on-time starts |
| `routes`                  | One route per resource of the request, in the same order: its own `summary` and its `steps`         |
| `unallocated_job_reasons` | Jobs that could not be planned, with the reason                                                     |
| `usage`                   | Credits charged for this call and your balance (see [Credits](#credits))                            |

Each route lists its steps in chronological order (all its shifts together). A resource that is not used has an empty list.

| Step type | Fields                                                                          |
| --------- | ------------------------------------------------------------------------------- |
| `travel`  | `start`, `end`, `start_location_id`, `end_location_id`, `distance_in_metres`    |
| `visit`   | `start`, `end`, `job_id`, `visit_id` (1, 2… when a job is split), `location_id` |
| `break`   | `start`, `end`                                                                  |

Why a job was not scheduled: each entry of `unallocated_job_reasons` has a `job_id` and an `unallocated_reason` code. New codes may be added.

| Code                                   | Meaning                                                                                    |
| -------------------------------------- | ------------------------------------------------------------------------------------------ |
| `NotCalculated`                        | For time reasons, the reason was not calculated                                            |
| `Unknown`                              | The reason could not be determined                                                         |
| `ZeroValue`                            | The job value is 0, so it cannot be scheduled                                              |
| `NoValidTimeWithinSchedulingWindow`    | The job has no valid time where it can be scheduled within the scheduling window           |
| `NoPossibleResources`                  | No resource can do the job (for example, it is fixed to a resource that is not permitted)  |
| `AllPossibleResourcesFull`             | No resource available, usually because none has free time to do the job                    |
| `NoAvailableResourcesMaxTravel`        | No resource available, usually because the job is beyond their maximum travel              |
| `NoAvailableResourcesMaxTravelInShift` | No resource available, usually because the maximum travel per shift would be exceeded      |
| `AvailableResourcesLittleTime`         | Some resources are available, but probably do not have time to travel to this job          |
| `PossibleResourcesDistant`             | Some resources are available, but they are all far away                                    |
| `PossibleResourcesHaveMaxJobs`         | Most or all shifts of the available resources already have their maximum number of jobs    |
| `PossibleResourcesNoShiftAtTime`       | None of the resources that could do the job has a shift at the times permitted for the job |
| `LowValue`                             | The job has a very low value, so many resources will not take it                           |
| `CostsOutweighJobValue`                | The costs of doing the job outweigh its value                                              |
| `JobInvalid`                           | The job's input data is invalid, so it was not loaded into the scheduler                   |
| `InvalidFixedJobsInPossibleRoute`      | Other fixed jobs are invalid, which may prevent allocating this one                        |
| `ResourceNotPermitted`                 | An individual resource is not permitted                                                    |

### Why is my job not scheduled?

* `NoPossibleResources`: check that at least one resource has **all** the job's required skills (see [Skills](#6-skills), spelling and case included) and, if the job has a `fixed_resource_id`, that this resource can do it.
* `PossibleResourcesNoShiftAtTime` or `NoValidTimeWithinSchedulingWindow`: the job's `time_window` does not overlap the shifts of the resources that could do it. Widen the time window, add a shift, or allow a late start (`late_start: "allowed"`).
* `AllPossibleResourcesFull`: the resources have no free time left. Add resources or shifts, or give the job a higher `priority` so that it is planned before others.
* `CostsOutweighJobValue` or `LowValue`: the job is worth less than the travel it needs. Give it a higher `priority`.

## 3. Handle errors

Every error has the same body: a stable `code` to test in your code, a readable `error` message (it may change, do not parse it) and, for an invalid request, the fields in error in `details`:

```json
{ "code": "invalid_request", "error": "Invalid request body.",
  "details": { "jobs[0].time_window.earliest_start": ["A time zone offset is required, e.g. 2026-11-02T08:00:00+01:00 or 2026-11-02T07:00:00Z."] } }
```

| Status | `code`                                                   | Meaning                                                                                        | What to do                                                              |
| ------ | -------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| `400`  | `invalid_request`, `too_many_jobs`, `too_many_resources` | Invalid request: missing or unknown field, inconsistent data, too many jobs or resources       | Check `details`, fix the request                                        |
| `401`  | `invalid_api_key`                                        | Missing, unknown or revoked API key                                                            | See [API keys](https://scheduler-json-api.readme.io/reference/api-keys) |
| `402`  | `trial_no_credits`, `no_credits`                         | Your trial account, or your partner account, has no credits left                               | Subscribe from the portal, or contact Nomadia                           |
| `403`  | `account_blocked`, `trial_expired`, `subscription_ended` | Your account is blocked, your trial period has ended, or your cancelled subscription has ended | Contact Nomadia support, or subscribe again from the portal             |
| `422`  | `result_too_large`                                       | The schedule is too large to be returned                                                       | Send fewer jobs or resources per request                                |
| `502`  | `engine_error`                                           | The scheduling engine could not process the request                                            | Try again later                                                         |
| `504`  | `engine_timeout`                                         | The scheduling engine did not answer in time                                                   | Try again, or send fewer jobs per request                               |

No credits are charged for any of these errors.

## 4. Geocode addresses (optional)

Need coordinates for your locations? Send up to **100 addresses** per call and get back their latitude and longitude.

`POST https://scheduler-api.nomadia-app.com/api/v1/geocode`

```bash
curl -X POST https://scheduler-api.nomadia-app.com/api/v1/geocode \
  -H "Content-Type: application/json" \
  -H "x-api-key: YOUR_API_KEY" \
  -d '{
    "addresses": [
      { "id": "A1", "address_line": "200 Quai Charles de Gaulle", "post_code": "69006", "city": "Lyon", "country_code": "FR" }
    ]
  }'
```

```json
{
  "results": [
    { "id": "A1", "found": true, "latitude": 45.78245, "longitude": 4.84885,
      "score": 100, "quality": "ADDRESS_POINT",
      "address_line": "200 QUAI CHARLES DE GAULLE", "post_code": "69006", "city": "LYON", "country_code": "FRA" }
  ]
}
```

Results come back in the order of the request. An address that cannot be found returns `"found": false`. Each address needs at least one of `address_line`, `city` or `post_code` (otherwise `400 invalid_request`, with the incomplete addresses listed in `addresses`). If the geocoding service is down: `502 geocoding_unavailable`, no credits charged. See [Geocode](https://scheduler-json-api.readme.io/reference/post_geocode) for all fields.

Then use each address found as a location of your schedule request: `{ "id": "A1", "latitude": 45.78245, "longitude": 4.84885 }`.

## 5. Priorities, costs and time windows

Simple settings tell the scheduler what matters, without any technical value:

| Setting                               | Values                                        | Effect                                                                   |
| ------------------------------------- | --------------------------------------------- | ------------------------------------------------------------------------ |
| `jobs[].priority`                     | `low`, `normal` (default), `high`, `critical` | Higher-priority jobs are scheduled first and are the last to be left out |
| `resources[].cost_level`              | `low`, `standard` (default), `high`           | Cheaper resources are used first                                         |
| `jobs[].time_window.late_start`       | `forbidden` (default), `allowed`              | Whether the job may start after `latest_start`, at a cost                |
| `jobs[].time_window.start_preference` | `none` (default), `earliest`                  | Whether the job should start as early as possible within its time window |

`optimization_goal` sets what the scheduler favours for the whole request:

| Value                       | The scheduler favours                                        |
| --------------------------- | ------------------------------------------------------------ |
| `minimize_travel` (default) | The least travel overall, in distance and time               |
| `minimize_resources`        | As few resources (shifts) as possible, even with more travel |
| `maximize_on_time_starts`   | As many jobs as possible starting within their time window   |
| `balance_workload`          | Work spread evenly across resources                          |

More options:

* `jobs[].fixed_start`: the job must start at this date and time; `jobs[].fixed_resource_id`: the job must be done by this resource.
* `resources[].max_overtime` (e.g. `PT1H`): the resource may work after the end of its shift.
* `resources[].unavailabilities`: periods when the resource cannot work (appointment, training…), each with a `start`, an `end` and an optional `location_id`.
* `resources[].shifts[].breaks`: breaks to place within a shift, between `earliest_start` and `latest_start`, for a `duration`.
* `jobs[].split_allowed: true`: the job may be done in several visits (each one with its own `visit_id` in the response). Can also be set on a job type.

The data is checked before scheduling: duplicate ids, references to unknown locations or resources, time windows or shifts that end before they start, breaks outside their shift… are reported in the `details` of a `400`, and no credits are charged.

## 6. Skills

Some jobs can only be done by qualified resources. List the skills a job needs in `required_skills`, and the skills each resource has in `skills`:

```json
"jobs": [
  { "id": "JOB-1", "location_id": "LOC-1", "duration": "PT1H", "required_skills": ["electrical", "gas_certified"], "time_window": { ... } }
],
"resources": [
  { "id": "RES-1", "skills": ["electrical", "gas_certified", "plumbing"], ... },
  { "id": "RES-2", "skills": ["electrical"], ... }
]
```

Here only `RES-1` can do `JOB-1`: **a resource must have all the required skills of a job**. Having more skills is fine.

* Skills are your own identifiers, **case-sensitive**: `Electrical` and `electrical` are two different skills. Use exactly the same spelling on both sides.
* Skills add up with the profiles (see below): a job needs its own `required_skills` plus those of its job type (`priority`), and a resource has its own `skills` plus those of its resource type (`cost_level`).
* A job whose required skills no resource has is not scheduled (`NoPossibleResources`).

## 7. Advanced: profiles

Each `priority` and `cost_level` is the id of a profile that holds technical values: job types (`value_per_hour`, `required_skills`…) and resource types (`skills`, `cost_per_kilometre`, `cost_per_hour`, travel limits, jobs per shift…). The predefined profiles are enough for most cases. To fine-tune them, send the optional `job_types` and `resource_types` lists:

* **Same id as a predefined profile**: overrides it field by field. The fields you don't send keep their default value.
* **Any other id**: creates a custom profile (starting from `normal` or `standard`), usable right away in `priority` or `cost_level`.

```json
"job_types": [
  { "id": "high", "value_per_hour": 600 },
  { "id": "vip", "value_per_hour": 5000, "required_skills": ["certified"] }
],
"resource_types": [
  { "id": "standard", "cost_per_kilometre": 0.3, "max_jobs_per_shift": 8 }
]
```

A `priority` or `cost_level` that matches no profile returns a `400` that lists the fields in error. All fields: [Schedule](https://scheduler-json-api.readme.io/reference/post_schedule).

## Credits

Each call costs **5 credits + (number of resources × number of planned jobs)**. A call that plans no job costs 5 credits. Your balance and call history are shown in the portal.

Geocoding costs **1 credit per address geocoded**: addresses not found ("found": false) are free. 100 addresses sent, 97 found = 97 credits.

Every successful response also contains a `usage` object:

```json
"usage": {
  "credits_consumed": 65,
  "credits_out_of_plan": 0,
  "credit_balance": 4935,
  "plan": "trial",
  "credits_expire_on": "2026-12-31"
}
```

| Field                 | What it tells you                                                                                                                                                                                                                                         |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `credits_consumed`    | Credits charged for this call                                                                                                                                                                                                                             |
| `credits_out_of_plan` | Part of the call beyond the credits of your plan (pro accounts: billed as overage)                                                                                                                                                                        |
| `credit_balance`      | Your balance right after the call (can be negative for a pro account)                                                                                                                                                                                     |
| `plan`                | `trial` during your trial, `partner` for a partner account, otherwise your subscription in lowercase (`start`, `growth`…)                                                                                                                                 |
| `credits_expire_on`   | Trial: last day of your trial. Pro: renewal date of your subscription (unused credits of the period are lost). Partner: last day of the current month of credits when they are renewed monthly. `null` when unknown or when your credits have no end date |

Next step: the full list of fields is in [Schedule](https://scheduler-json-api.readme.io/reference/post_schedule).
