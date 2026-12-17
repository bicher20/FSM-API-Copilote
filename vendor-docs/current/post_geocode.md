---
agentTools:
  projectIndex: https://scheduler-json-api.readme.io/llms.txt
---

# Geocode

Convert up to 100 addresses into geographic coordinates (latitude / longitude, WGS84) in a single call.
Cost: 1 credit per batch of 10 addresses sent, complete or not (1 to 10 addresses = 1 credit, 100 addresses = 10 credits).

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
    "/v1/geocode": {
      "post": {
        "tags": [
          "Endpoints"
        ],
        "summary": "Geocode",
        "description": "Convert up to 100 addresses into geographic coordinates (latitude / longitude, WGS84) in a single call.\r\nCost: 1 credit per batch of 10 addresses sent, complete or not (1 to 10 addresses = 1 credit, 100 addresses = 10 credits).",
        "requestBody": {
          "description": "The addresses to geocode (1 to 100).",
          "content": {
            "application/json": {
              "schema": {
                "$ref": "#/components/schemas/GeocodeRequest"
              }
            }
          }
        },
        "responses": {
          "200": {
            "description": "One result per address, in the order of the request.",
            "content": {
              "application/json": {
                "schema": {
                  "$ref": "#/components/schemas/GeocodeResponse"
                }
              }
            }
          },
          "400": {
            "description": "Invalid request (invalid_request): 0 or more than 100 addresses, or incomplete addresses (listed in addresses).",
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
            "description": "Account blocked (account_blocked) or trial period ended (trial_expired).",
            "content": {
              "application/json": {
                "schema": {
                  "$ref": "#/components/schemas/ErrorResponse"
                }
              }
            }
          },
          "502": {
            "description": "The geocoding service is unavailable (geocoding_unavailable). No credits are charged.",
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
        "operationId": "post_geocode"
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
            "description": "Stable, machine-readable error code: invalid_request (400), too_many_jobs (400), too_many_resources (400),\r\ninvalid_api_key (401),\r\ntrial_no_credits (402), no_credits (402), account_blocked (403), trial_expired (403), result_too_large (422),\r\nengine_error (502), geocoding_unavailable (502), engine_timeout (504).",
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
      "GeocodeRequest": {
        "required": [
          "addresses"
        ],
        "type": "object",
        "properties": {
          "addresses": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONGeocodeAddress"
            },
            "description": "Addresses to geocode (1 to 100). Each address needs at least one of address_line, city or post_code.\r\nCost: 1 credit per batch of 10 addresses sent (1 to 10 addresses = 1 credit, 100 addresses = 10 credits)."
          }
        },
        "additionalProperties": false,
        "description": "Body of POST /api/v1/geocode: the addresses to geocode (1 to 100 per call)."
      },
      "GeocodeResponse": {
        "type": "object",
        "properties": {
          "results": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/JSONGeocodeResult"
            },
            "description": "One result per address sent, in the same order.",
            "nullable": true
          },
          "usage": {
            "$ref": "#/components/schemas/UsageSummary"
          }
        },
        "additionalProperties": false,
        "description": "Response of POST /api/v1/geocode: one result per address, in the order of the request."
      },
      "JSONGeocodeAddress": {
        "type": "object",
        "properties": {
          "id": {
            "type": "string",
            "description": "Your own identifier for this address, returned as-is in the result (optional).",
            "nullable": true
          },
          "address_line": {
            "type": "string",
            "description": "Street number and street name, e.g. \"200 Quai Charles de Gaulle\".",
            "nullable": true
          },
          "address_line_ext": {
            "type": "string",
            "description": "Second address line (with a street number and name), used if the first one gives a poor result.",
            "nullable": true
          },
          "city": {
            "type": "string",
            "description": "City.",
            "nullable": true
          },
          "district": {
            "type": "string",
            "description": "District (part of the city).",
            "nullable": true
          },
          "post_code": {
            "type": "string",
            "description": "Post code.",
            "nullable": true
          },
          "region": {
            "type": "string",
            "description": "State, county…",
            "nullable": true
          },
          "country_code": {
            "type": "string",
            "description": "Country, ISO 3166-1 code on two or three letters, e.g. \"FR\" or \"FRA\".",
            "nullable": true
          }
        },
        "additionalProperties": false,
        "description": "An address to geocode."
      },
      "JSONGeocodeResult": {
        "type": "object",
        "properties": {
          "id": {
            "type": "string",
            "description": "Identifier sent with the address, if any.",
            "nullable": true
          },
          "found": {
            "type": "boolean",
            "description": "True when the address was found."
          },
          "latitude": {
            "type": "number",
            "description": "Latitude (WGS84, EPSG:4326).",
            "format": "double",
            "nullable": true
          },
          "longitude": {
            "type": "number",
            "description": "Longitude (WGS84, EPSG:4326).",
            "format": "double",
            "nullable": true
          },
          "score": {
            "type": "number",
            "description": "Geocoding score from 0 to 100 (100 = perfect match).",
            "format": "double",
            "nullable": true
          },
          "quality": {
            "type": "string",
            "description": "Precision of the result, e.g. ADDRESS_POINT, STREET NUMBER INTERPOLATION, STREET, CITY+POSTCODE, CITY…",
            "nullable": true
          },
          "address_line": {
            "type": "string",
            "description": "Street and street number found.",
            "nullable": true
          },
          "post_code": {
            "type": "string",
            "description": "Post code found.",
            "nullable": true
          },
          "city": {
            "type": "string",
            "description": "City found.",
            "nullable": true
          },
          "region": {
            "type": "string",
            "description": "State, county… found (can be empty depending on the country).",
            "nullable": true
          },
          "country_code": {
            "type": "string",
            "description": "Country found, ISO 3166-1 code on three letters.",
            "nullable": true
          }
        },
        "additionalProperties": false,
        "description": "Geocoding result of one address. When the address is not found, found is false and the other fields are empty."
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
