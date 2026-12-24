---
agentTools:
  projectIndex: https://scheduler-json-api.readme.io/llms.txt
---

# Schedule

Submit your jobs, resources and locations and get back an optimized schedule: who does each job, when, and in which order.

# OpenAPI definition

```json
{
  "openapi": "3.0.4",
  "info": {
    "title": "Scheduler API",
    "version": "1.0"
  },
  "servers": [
    {
      "url": "https://scheduler-api.nomadia-app.com/api"
    }
  ],
  "paths": {
    "/v1/schedule": {
      "post": {
        "tags": [
          "Endpoints"
        ],
        "summary": "Schedule",
        "description": "Submit your jobs, resources and locations and get back an optimized schedule: who does each job, when, and in which order.",
        "requestBody": {
          "description": "Jobs, resources and locations to schedule (job and resource types: advanced mode, optional).",
          "content": {
            "application/json": {
              "schema": {
                "$ref": "#/components/schemas/InputDataset"
              }
            }
          }
        },
        "responses": {
          "200": {
            "description": "The optimized schedule.",
            "content": {
              "application/json": {
                "schema": {
                  "$ref": "#/components/schemas/OutputDataset"
                }
              }
            }
          },
          "400": {
            "description": "Invalid request: invalid_request (fields in error listed in details), too_many_jobs (more than 2,000) or too_many_resources (more than 50). The engine is not called and no credits are charged.",
            "content": {
              "application/json": {
                "schema": {
                  "$ref": "#/components/schemas/ErrorResponse"
                }
              }
            }
          },
          "401": {
            "description": "Missing, unknown or revoked API key (invalid_api_key).",
            "content": {
              "application/json": {
                "schema": {
                  "$ref": "#/components/schemas/ErrorResponse"
                }
              }
            }
          },
          "402": {
            "description": "Trial account (trial_no_credits) or partner account (no_credits) without credits left.",
            "content": {
              "application/json": {
                "schema": {
                  "$ref": "#/components/schemas/ErrorResponse"
                }
              }
            }
          },
          "403": {
            "description": "Account blocked (account_blocked), trial period ended (trial_expired) or cancelled subscription ended (subscription_ended).",
            "content": {
              "application/json": {
                "schema": {
                  "$ref": "#/components/schemas/ErrorResponse"
                }
              }
            }
          },
          "422": {
            "description": "The schedule is too large to be returned (result_too_large): send fewer jobs or resources. No credits are charged.",
            "content": {
              "application/json": {
                "schema": {
                  "$ref": "#/components/schemas/ErrorResponse"
                }
              }
            }
          },
          "502": {
            "description": "The scheduling engine could not process the request (engine_error). No credits are charged.",
            "content": {
              "application/json": {
                "schema": {
                  "$ref": "#/components/schemas/ErrorResponse"
                }
              }
            }
          },
          "504": {
            "description": "The scheduling engine did not answer in time (engine_timeout). No credits are charged.",
            "content": {
              "application/json": {
                "schema": {
                  "$ref": "#/components/schemas/ErrorResponse"
                }
              }
            }
          }
        },
        "security": [
          {
            "ApiKey": []
          }
        ],
        "operationId": "post_schedule"
      }
    }
  },
  "components": {
    "schemas": {
      "ErrorResponse": {
        "type": "object",
        "properties": {
          "code": {
            "type": "string",
            "description": "Stable, machine-readable error code: invalid_request (400), too_many_jobs (400), too_many_resources (400),\r\ninvalid_api_key (401),\r\ntrial_no_credits (402), no_credits (402), account_blocked (403), trial_expired (403), subscription_ended (403),\r\nresult_too_large (422),\r\nengine_error (502), geocoding_unavailable (502), engine_timeout (504).",
            "nullable": true
          },
          "error": {
            "type": "string",
            "description": "Human-readable description of the error (may change, do not parse it: use code).",
            "nullable": true
          },
          "addresses": {
            "type": "array",
            "items": {
              "type": "integer",
              "format": "int32"
            },
            "description": "POST /v1/geocode only: indexes (0-based) of the addresses that are incomplete.",
            "nullable": true
          },
          "details": {
            "type": "object",
            "additionalProperties": {
              "type": "array",
              "items": {
                "type": "string"
              }
            },
            "description": "Invalid request body only: the fields in error and the related messages.",
            "nullable": true
          }
        },
        "additionalProperties": false,
        "description": "Body of every error response of the API (400, 401, 402, 403, 422, 502, 504)."
      },
      "InputDataset": {
        "required": [
          "jobs",
          "locations",
          "resources"
        ],
        "type": "object",
        "properties": {
          "jobs": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONJob"
            },
            "description": "Jobs to schedule (at most 2,000): where (location_id), how long (duration), when (time_window) and how\r\nimportant (priority). A job that must start at a specific date and time uses fixed_start."
          },
          "resource_types": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONResourceType"
            },
            "description": "Advanced mode, optional: list of ResourceTypes (profiles referenced by resources[].cost_level).\r\nUsed to override the technical values of the predefined profiles (low, standard, high) or to define custom ones, for example a cost per kilometre, a maximum allowed travel time or a maximum number of jobs per shift.",
            "nullable": true
          },
          "resources": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONResource"
            },
            "description": "Resources (e.g. technicians) who do the jobs (at most 50): their shifts, start and end locations, cost level and\r\nunavailabilities. Some values can be inherited from the resource type (cost_level)."
          },
          "locations": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONLocation"
            },
            "description": "List of Locations.\r\nThis entity is used to define a geographical location using latitude and longitude. It is often used to specify the location of a job and the starting/ending location of a resource."
          },
          "job_types": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONJobType"
            },
            "description": "Advanced mode, optional: list of JobTypes (profiles referenced by jobs[].priority).\r\nUsed to override the technical values of the predefined profiles (low, normal, high, critical) or to define custom ones, for example a value per hour or required skills.",
            "nullable": true
          },
          "optimization_goal": {
            "$ref": "#/components/schemas/OptimizationGoal"
          }
        },
        "additionalProperties": false,
        "description": "Jobs, resources and locations to schedule. Every date must carry a time zone offset (ISO 8601, e.g.\r\n2026-11-02T08:00:00+01:00 or 2026-11-02T07:00:00Z); durations use ISO 8601 too (PT30M). Unknown fields are rejected.\r\nAt most 2,000 jobs and 50 resources per request."
      },
      "JSONBreak": {
        "type": "object",
        "properties": {
          "earliest_start": {
            "type": "string",
            "description": "Specifies the earliest date and time this break can start at.",
            "format": "date-time"
          },
          "latest_start": {
            "type": "string",
            "description": "Specifies the latest date and time this break can start at.",
            "format": "date-time"
          },
          "duration": {
            "type": "string",
            "description": "Specifies the duration for this break.",
            "format": "duration",
            "example": "PT30M"
          },
          "fixed_start": {
            "type": "string",
            "description": "Defines the date and time this break must start at.",
            "format": "date-time",
            "nullable": true
          }
        },
        "additionalProperties": false
      },
      "JSONJob": {
        "required": [
          "duration",
          "id",
          "location_id",
          "time_window"
        ],
        "type": "object",
        "properties": {
          "id": {
            "minLength": 1,
            "type": "string",
            "description": "Defines a unique id for this job"
          },
          "time_window": {
            "$ref": "#/components/schemas/JSONTimeWindow"
          },
          "priority": {
            "type": "string",
            "description": "Priority of this job: the id of a job type (profile).\r\nPredefined: low, normal, high, critical. A job type sent in job_types with the same id overrides the predefined one, field by field; any other id refers to a custom job type.",
            "default": "normal",
            "nullable": true
          },
          "fixed_resource_id": {
            "type": "string",
            "description": "Id of the resource a job must be fulfilled by (if any). It can specify a job has been commited to a resource, meaning the scheduler cannot change the resource and the job must be scheduled as soon as possible (time constraints allowing).",
            "nullable": true
          },
          "required_skills": {
            "type": "array",
            "items": {
              "type": "string"
            },
            "description": "Skills a resource must have to perform this job, e.g. [\"electrical\", \"gas_certified\"].\r\nThe job can only be assigned to a resource that has all of them, as well as the required skills of the job type given by priority (see resources[].skills).\r\nSkills are free identifiers compared case-sensitively: \"Electrical\" and \"electrical\" are two different skills. A job whose required skills no resource has is not scheduled.",
            "nullable": true
          },
          "location_id": {
            "minLength": 1,
            "type": "string",
            "description": "Specifies the id for the location this job refers to"
          },
          "duration": {
            "type": "string",
            "description": "Defines the duration of this job, e.g. PT30M.",
            "format": "duration",
            "example": "PT30M"
          },
          "split_allowed": {
            "type": "boolean",
            "description": "Defines if this job can be split into multiple visits\r\nNotes: if not provided, value from job type is used",
            "nullable": true
          },
          "fixed_start": {
            "type": "string",
            "description": "Date and time this job must start at (if any).",
            "format": "date-time",
            "nullable": true
          }
        },
        "additionalProperties": false
      },
      "JSONJobType": {
        "required": [
          "id"
        ],
        "type": "object",
        "properties": {
          "id": {
            "minLength": 1,
            "type": "string",
            "description": "Defines a unique id for this job type."
          },
          "required_skills": {
            "type": "array",
            "items": {
              "type": "string"
            },
            "description": "Skills required by every job of this job type, in addition to the job's own required_skills, e.g. [\"gas_certified\"].\r\nA resource must have all of them to perform these jobs. Case-sensitive, like jobs[].required_skills.",
            "nullable": true
          },
          "value_per_hour": {
            "type": "number",
            "description": "Defines the value over time of this job type: the higher, the sooner and the more surely its jobs are scheduled.",
            "format": "double",
            "nullable": true
          },
          "split_allowed": {
            "type": "boolean",
            "description": "Defines if this job type can be split into multiple visits.",
            "nullable": true
          }
        },
        "additionalProperties": false,
        "description": "Job type (profile), advanced mode: technical values shared by the jobs whose priority is its id.\r\nPredefined profiles (low, normal, high, critical) can be overridden field by field by sending a job type with the same id; a custom id starts from the normal profile."
      },
      "JSONLocation": {
        "required": [
          "id",
          "latitude",
          "longitude"
        ],
        "type": "object",
        "properties": {
          "id": {
            "minLength": 1,
            "type": "string",
            "description": "Defines a unique id for this location"
          },
          "latitude": {
            "type": "number",
            "description": "Defines the latitude for this location",
            "format": "double"
          },
          "longitude": {
            "type": "number",
            "description": "Defines the longitude for this location",
            "format": "double"
          },
          "additional_travel_time": {
            "type": "string",
            "description": "Defines a duration that will be added to any travel to this location",
            "format": "duration",
            "nullable": true,
            "example": "PT30M"
          }
        },
        "additionalProperties": false
      },
      "JSONResource": {
        "required": [
          "id"
        ],
        "type": "object",
        "properties": {
          "id": {
            "minLength": 1,
            "type": "string",
            "description": "Defines a unique id for this resource"
          },
          "cost_level": {
            "type": "string",
            "description": "Cost level of this resource: the id of a resource type (profile).\r\nPredefined: low, standard, high (cheaper resources are used first). A resource type sent in resource_types with the same id overrides the predefined one, field by field; any other id refers to a custom resource type.",
            "default": "standard",
            "nullable": true
          },
          "max_overtime": {
            "type": "string",
            "description": "Specifies how much additional time this resource can work after the end of a shift.\r\nNotes: if not provided, value from the resource type is used (PT0S for predefined ones).",
            "format": "duration",
            "nullable": true,
            "example": "PT30M"
          },
          "shifts": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONShift"
            },
            "description": "List of Shifts.\r\nThe Shift entity is used to define a particular working day for a resource.",
            "nullable": true
          },
          "unavailabilities": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONResourceUnavailability"
            },
            "description": "Periods during which this resource cannot work (appointment, training, absence…), whatever its shifts.",
            "nullable": true
          },
          "skills": {
            "type": "array",
            "items": {
              "type": "string"
            },
            "description": "Skills this resource has, e.g. [\"electrical\", \"gas_certified\"], in addition to the skills of its resource type (cost_level).\r\nThe resource can only perform a job if it has all the job's required skills (jobs[].required_skills and the job type's).\r\nCase-sensitive: use exactly the same identifiers as in required_skills.",
            "nullable": true
          },
          "start_location_id": {
            "type": "string",
            "description": "Specifies the id of the location this resource starts their shifts at\r\nNotes: if not provided, value from the resource type is used. Required if the resource type has none.",
            "nullable": true
          },
          "end_location_id": {
            "type": "string",
            "description": "Specifies the id of the location this resource ends their shifts at\r\nNotes: if not provided, value from the resource type is used. Required if the resource type has none.",
            "nullable": true
          }
        },
        "additionalProperties": false
      },
      "JSONResourceType": {
        "required": [
          "id"
        ],
        "type": "object",
        "properties": {
          "id": {
            "minLength": 1,
            "type": "string",
            "description": "Defines a unique id for this resource type"
          },
          "start_location_id": {
            "type": "string",
            "description": "Specifies the id of the location this resource type’s resources start their shifts at\r\nNotes: only used for resources that do not specify their own",
            "nullable": true
          },
          "end_location_id": {
            "type": "string",
            "description": "Specifies the id of the location this resource type’s resources end their shifts at\r\nNotes: only used for resources that do not specify their own",
            "nullable": true
          },
          "skills": {
            "type": "array",
            "items": {
              "type": "string"
            },
            "description": "Skills shared by every resource of this resource type, in addition to each resource's own skills, e.g. [\"electrical\"].\r\nCase-sensitive, like resources[].skills.",
            "nullable": true
          },
          "cost_per_kilometre": {
            "type": "number",
            "description": "Specifies the cost per kilometer for this resource type’s resources",
            "format": "double",
            "nullable": true
          },
          "cost_per_hour": {
            "type": "number",
            "description": "Specifies the cost per hour for this resource type’s resources",
            "format": "double",
            "nullable": true
          },
          "max_travel_time_from_start_location": {
            "type": "string",
            "description": "Specifies the maximum travel time this resource type’s resources can go from their starting location",
            "format": "duration",
            "nullable": true,
            "example": "PT30M"
          },
          "max_individual_travel_time": {
            "type": "string",
            "description": "Specifies the maximum travel time this resource type’s resources can go between each location in its route",
            "format": "duration",
            "nullable": true,
            "example": "PT30M"
          },
          "max_travel_time_per_shift": {
            "type": "string",
            "description": "Specifies the maximum total travel time this resource type’s resources can do in each shift",
            "format": "duration",
            "nullable": true,
            "example": "PT30M"
          },
          "travel_time_multiplier": {
            "type": "number",
            "description": "Specifies a multiplier for the travel time of this resource type’s resources",
            "format": "double",
            "default": 1,
            "nullable": true
          },
          "work_time_multiplier": {
            "type": "number",
            "description": "Specifies a multiplier for the work time of this resource type’s resources",
            "format": "double",
            "default": 1,
            "nullable": true
          },
          "min_jobs_per_shift": {
            "type": "integer",
            "description": "Specifies the minimum number of jobs per shift for this resource type’s resources",
            "format": "int32",
            "nullable": true
          },
          "max_jobs_per_shift": {
            "type": "integer",
            "description": "Specifies the maximum number of jobs per shift for this resource type’s resources.",
            "format": "int32",
            "nullable": true
          },
          "pre_shift_travel_period": {
            "type": "string",
            "description": "Specifies how much travel time is allowed before shift start for this resource type’s resources",
            "format": "duration",
            "default": "PT0S",
            "nullable": true,
            "example": "PT30M"
          },
          "post_shift_travel_period": {
            "type": "string",
            "description": "Specifies how much travel time is allowed after shift end for this resource type’s resources",
            "format": "duration",
            "default": "PT0S",
            "nullable": true,
            "example": "PT30M"
          },
          "overtime_period": {
            "type": "string",
            "description": "Specifies how much additional time can be worked after shift end for this resource type’s resources",
            "format": "duration",
            "default": "PT0S",
            "nullable": true,
            "example": "PT30M"
          },
          "overtime_cost_multiplier": {
            "type": "number",
            "description": "Specifies a cost multiplier for the overtime cost per hour for this resource type’s resources",
            "format": "double",
            "default": 1.5,
            "nullable": true
          },
          "shift_penalty": {
            "type": "number",
            "description": "Specifies a penalty to apply for each shift with at least one job scheduled for this resource type’s resources",
            "format": "double",
            "default": 0,
            "nullable": true
          }
        },
        "additionalProperties": false,
        "description": "Resource type (profile), advanced mode: technical values shared by the resources whose cost_level is its id.\r\nPredefined profiles (low, standard, high) can be overridden field by field by sending a resource type with the same id; a custom id starts from the standard profile."
      },
      "JSONResourceUnavailability": {
        "required": [
          "end",
          "start"
        ],
        "type": "object",
        "properties": {
          "start": {
            "type": "string",
            "description": "Date and time the unavailability starts at.",
            "format": "date-time"
          },
          "end": {
            "type": "string",
            "description": "Date and time the unavailability ends at.",
            "format": "date-time"
          },
          "location_id": {
            "type": "string",
            "description": "Id of the location where the unavailability takes place (optional; must be listed in locations).",
            "nullable": true
          }
        },
        "additionalProperties": false,
        "description": "A period during which the resource cannot work (appointment, training, absence…), optionally at a location."
      },
      "JSONRoute": {
        "type": "object",
        "properties": {
          "resource_id": {
            "type": "string",
            "description": "Id of the resource this route belongs to.",
            "nullable": true
          },
          "summary": {
            "$ref": "#/components/schemas/JSONRouteSummary"
          },
          "steps": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONRouteStep"
            },
            "description": "Steps of the route, in chronological order. Empty if the resource is not used.",
            "nullable": true
          }
        },
        "additionalProperties": false,
        "description": "Route of one resource: every visit, travel and break scheduled for it, in chronological order\r\n(all its shifts together)."
      },
      "JSONRouteStep": {
        "type": "object",
        "properties": {
          "type": {
            "$ref": "#/components/schemas/RouteStepType"
          },
          "start": {
            "type": "string",
            "description": "Date and time the step starts at.",
            "format": "date-time"
          },
          "end": {
            "type": "string",
            "description": "Date and time the step ends at.",
            "format": "date-time"
          },
          "job_id": {
            "type": "string",
            "description": "Visit only: id of the job.",
            "nullable": true
          },
          "visit_id": {
            "type": "integer",
            "description": "Visit only: number of the visit (1, 2… when the job is split into several visits).",
            "format": "int32",
            "nullable": true
          },
          "location_id": {
            "type": "string",
            "description": "Visit only: id of the job's location.",
            "nullable": true
          },
          "start_location_id": {
            "type": "string",
            "description": "Travel only: id of the location the travel starts at.",
            "nullable": true
          },
          "end_location_id": {
            "type": "string",
            "description": "Travel only: id of the location the travel ends at.",
            "nullable": true
          },
          "distance_in_metres": {
            "type": "number",
            "description": "Travel only: distance of the travel, in metres.",
            "format": "double",
            "nullable": true
          }
        },
        "additionalProperties": false,
        "description": "One step of a route. Fields that do not apply to the step type are omitted."
      },
      "JSONRouteSummary": {
        "type": "object",
        "properties": {
          "jobs": {
            "type": "integer",
            "description": "Number of distinct jobs visited by this resource.",
            "format": "int32"
          },
          "start": {
            "type": "string",
            "description": "Start of the first step. Omitted if the resource is not used.",
            "format": "date-time",
            "nullable": true
          },
          "end": {
            "type": "string",
            "description": "End of the last step. Omitted if the resource is not used.",
            "format": "date-time",
            "nullable": true
          },
          "work_time": {
            "type": "string",
            "description": "Total time spent on visits.",
            "format": "duration",
            "example": "PT30M"
          },
          "travel_time": {
            "type": "string",
            "description": "Total travel time, including travels from and back to the start / end locations.",
            "format": "duration",
            "example": "PT30M"
          },
          "break_time": {
            "type": "string",
            "description": "Total break time.",
            "format": "duration",
            "example": "PT30M"
          },
          "distance_in_metres": {
            "type": "number",
            "description": "Total travel distance, in metres.",
            "format": "double"
          },
          "late_starts": {
            "type": "integer",
            "description": "Jobs whose first visit is on this route and starts after the job's time_window.latest_start.",
            "format": "int32"
          }
        },
        "additionalProperties": false,
        "description": "Key figures of one route (all its shifts together)."
      },
      "JSONScheduleSummary": {
        "type": "object",
        "properties": {
          "jobs_submitted": {
            "type": "integer",
            "description": "Number of jobs in the request.",
            "format": "int32"
          },
          "jobs_allocated": {
            "type": "integer",
            "description": "Number of jobs with at least one visit.",
            "format": "int32"
          },
          "jobs_unallocated": {
            "type": "integer",
            "description": "Number of jobs without any visit (see unallocated_job_reasons).",
            "format": "int32"
          },
          "resources_used": {
            "type": "integer",
            "description": "Number of resources with at least one visit.",
            "format": "int32"
          },
          "work_time": {
            "type": "string",
            "description": "Total time spent on visits, all routes together.",
            "format": "duration",
            "example": "PT30M"
          },
          "travel_time": {
            "type": "string",
            "description": "Total travel time, all routes together.",
            "format": "duration",
            "example": "PT30M"
          },
          "distance_in_metres": {
            "type": "number",
            "description": "Total travel distance, in metres, all routes together.",
            "format": "double"
          },
          "on_time_starts": {
            "type": "integer",
            "description": "Allocated jobs whose first visit starts within their time_window (earliest_start to latest_start, inclusive).",
            "format": "int32"
          },
          "late_starts": {
            "type": "integer",
            "description": "Allocated jobs whose first visit starts after their time_window.latest_start (possible with late_start = allowed).",
            "format": "int32"
          }
        },
        "additionalProperties": false,
        "description": "Key figures of the whole schedule."
      },
      "JSONShift": {
        "required": [
          "end",
          "start"
        ],
        "type": "object",
        "properties": {
          "start": {
            "type": "string",
            "description": "Specifies the start date and time for this shift",
            "format": "date-time"
          },
          "end": {
            "type": "string",
            "description": "Specifies the end date and time for this shift",
            "format": "date-time"
          },
          "breaks": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONBreak"
            },
            "description": "List of Breaks\r\nThe Break entity is used to define a lunch break (or any other break) in a work day.",
            "nullable": true
          },
          "start_location_id": {
            "type": "string",
            "description": "Specifies the id of the location this shift starts at\r\nNotes: If not provided, value from resource is used",
            "nullable": true
          },
          "end_location_id": {
            "type": "string",
            "description": "Specifies the id of the location this shift ends at\r\nNotes: If not provided, value from resource is used",
            "nullable": true
          }
        },
        "additionalProperties": false
      },
      "JSONTimeWindow": {
        "required": [
          "earliest_start",
          "latest_start"
        ],
        "type": "object",
        "properties": {
          "earliest_start": {
            "type": "string",
            "description": "Earliest date and time the job can start at.",
            "format": "date-time"
          },
          "latest_start": {
            "type": "string",
            "description": "Latest date and time the job should start at (see late_start).",
            "format": "date-time"
          },
          "late_start": {
            "$ref": "#/components/schemas/LateStart"
          },
          "start_preference": {
            "$ref": "#/components/schemas/StartPreference"
          }
        },
        "additionalProperties": false,
        "description": "Period of time a job is supposed to start in, and how strictly it must be respected."
      },
      "JSONUnallocatedJobReason": {
        "type": "object",
        "properties": {
          "job_id": {
            "type": "string",
            "description": "Specifies the id of the job this refers to.",
            "nullable": true
          },
          "unallocated_reason": {
            "type": "string",
            "description": "Why the job could not be scheduled, as a code returned by the scheduling engine (new codes may be added):\r\n- NotCalculated: for time reasons, the reason was not calculated;\r\n- Unknown: the reason could not be determined;\r\n- ZeroValue: the job value is 0 and it cannot be scheduled;\r\n- NoValidTimeWithinSchedulingWindow: the job has no valid time where it can be scheduled within the scheduling window;\r\n- NoPossibleResources: no resource can do the job (e.g. it is fixed to a resource that is not permitted);\r\n- AllPossibleResourcesFull: no resource available, usually because none has free time to do the job;\r\n- NoAvailableResourcesMaxTravel: no resource available, usually because the job is beyond their maximum travel;\r\n- NoAvailableResourcesMaxTravelInShift: no resource available, usually because the maximum travel per shift would be exceeded;\r\n- AvailableResourcesLittleTime: some resources are available, but probably do not have time to travel to this job;\r\n- PossibleResourcesDistant: some resources are available, but they are all far away;\r\n- PossibleResourcesHaveMaxJobs: most or all shifts of the available resources already have their maximum number of jobs;\r\n- PossibleResourcesNoShiftAtTime: none of the resources that could do the job has a shift at the times permitted for the job;\r\n- LowValue: the job has a very low value, so many resources will not take it;\r\n- CostsOutweighJobValue: the costs of doing the job outweigh its value;\r\n- JobInvalid: the job's input data is invalid, so it was not loaded into the scheduler;\r\n- InvalidFixedJobsInPossibleRoute: other fixed jobs are invalid, which may prevent allocating this one;\r\n- ResourceNotPermitted: an individual resource is not permitted.",
            "nullable": true
          }
        },
        "additionalProperties": false,
        "description": "A job that could not be scheduled, and why."
      },
      "LateStart": {
        "enum": [
          "forbidden",
          "allowed"
        ],
        "type": "string",
        "description": "Whether a job may start after the latest start of its time window: forbidden (default) or allowed."
      },
      "OptimizationGoal": {
        "enum": [
          "minimize_travel",
          "minimize_resources",
          "maximize_on_time_starts",
          "balance_workload"
        ],
        "type": "string",
        "description": "What the scheduler favours: minimize_travel (default), minimize_resources, maximize_on_time_starts or balance_workload."
      },
      "OutputDataset": {
        "type": "object",
        "properties": {
          "summary": {
            "$ref": "#/components/schemas/JSONScheduleSummary"
          },
          "routes": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONRoute"
            },
            "description": "One route per resource of the request (in the order of the request): its visits, travels and breaks,\r\nin chronological order.",
            "nullable": true
          },
          "unallocated_job_reasons": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONUnallocatedJobReason"
            },
            "description": "List of UnallocatedJobReason\r\nThe UnallocatedJobReason entity is used to inform about why a job is not scheduled.",
            "nullable": true
          },
          "usage": {
            "$ref": "#/components/schemas/UsageSummary"
          }
        },
        "additionalProperties": false
      },
      "RouteStepType": {
        "enum": [
          "travel",
          "visit",
          "break"
        ],
        "type": "string",
        "description": "Kind of route step."
      },
      "StartPreference": {
        "enum": [
          "none",
          "earliest"
        ],
        "type": "string",
        "description": "When a job should preferably start within its time window: none (default) or earliest."
      },
      "UsageSummary": {
        "type": "object",
        "properties": {
          "credits_consumed": {
            "type": "number",
            "description": "Credits charged for this call.",
            "format": "double"
          },
          "credits_out_of_plan": {
            "type": "number",
            "description": "Part of credits_consumed not covered by the credits of your plan (pro accounts only: overage billed with your subscription).",
            "format": "double"
          },
          "credit_balance": {
            "type": "number",
            "description": "Credit balance of your account after this call. It can be negative for a pro account.",
            "format": "double"
          },
          "plan": {
            "type": "string",
            "description": "Your plan: trial during the trial period, partner for a partner account, otherwise your subscription\r\n(start, growth…), lowercase.",
            "nullable": true
          },
          "credits_expire_on": {
            "type": "string",
            "description": "Trial: last day of the trial period. Pro: renewal date of the subscription (unused credits of the period are lost).\r\nPartner: last day of the current month of credits when they are renewed monthly. Null when unknown or when\r\nyour credits have no end date.",
            "format": "date",
            "nullable": true
          }
        },
        "additionalProperties": false,
        "description": "Credits charged for this call and state of your account right after it."
      }
    },
    "securitySchemes": {
      "ApiKey": {
        "type": "apiKey",
        "description": "Your API key, created in the Nomadia Portal Scheduler (shown only once, at creation).",
        "name": "x-api-key",
        "in": "header"
      }
    }
  }
}
```
