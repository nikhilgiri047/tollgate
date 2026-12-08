# API

Base: `http://localhost:8000/api/v1`

Authentication: `X-API-Key: <key>` (or `Authorization: Bearer <key>`). With no keys
configured the server runs in open development mode and requests without a key are
accepted as `open-dev`.

Scopes:

- `sdk` — evaluate and read flags.
- `admin` — everything, including flag writes and key management.

Error shape:

```json
{
  "error": {
    "code": "invalid_request",
    "message": "field is required",
    "fields": [{"path": "name", "message": "field is required"}]
  }
}
```

## Service

### `GET /api/v1/health`

Returns `{"status":"ok","version":"1.0.0","flags":5}`.

### `GET /api/v1/meta`

Returns version, auth mode, rate limit, environments and feature list.

### `GET /api/v1/environments`

List environments (key, name, salt, sort_order). Scope: `sdk`.

### `POST /api/v1/environments`

Create an environment. Scope: `admin`.

```json
{"key":"canary","name":"Canary"}
```

## Flags

### `GET /api/v1/flags?q=&includeArchived=false`

List flags. Scope: `sdk`.

### `POST /api/v1/flags`

Create a flag. Scope: `admin`.

```json
{
  "key": "checkout-redesign",
  "name": "Checkout redesign",
  "description": "New single-page checkout",
  "variations": [
    {"index": 0, "value": false, "name": "off"},
    {"index": 1, "value": true, "name": "on"}
  ],
  "tags": ["checkout"],
  "environments": {
    "production": {
      "enabled": true,
      "defaultVariation": 0,
      "fallthrough": {
        "rollout": {
          "variations": [
            {"variation": 1, "weight": 25000},
            {"variation": 0, "weight": 75000}
          ]
        }
      },
      "rules": [
        {
          "id": "staff",
          "conditions": [{"attribute": "role", "operator": "eq", "values": ["staff"]}],
          "serve": {"variation": 1}
        }
      ],
      "overrides": {"user-42": 1}
    }
  }
}
```

### `GET /api/v1/flags/{key}`

Fetch one flag. Scope: `sdk`.

### `PATCH /api/v1/flags/{key}`

Update name, description, tags, temporary or variations. Scope: `admin`.

### `PUT /api/v1/flags/{key}/environments/{environment}`

Replace the full targeting document for one environment. Scope: `admin`.

```json
{
  "enabled": true,
  "defaultVariation": 0,
  "fallthrough": {"variation": 0},
  "rules": [],
  "overrides": {}
}
```

### `POST /api/v1/flags/{key}/toggle`

Body: `{"environment":"production","enabled":true}`. Scope: `admin`.

### `POST /api/v1/flags/{key}/archive`

### `POST /api/v1/flags/{key}/restore`

### `DELETE /api/v1/flags/{key}`

### `GET /api/v1/flags/{key}/audit?limit=30`

## Evaluation

### `POST /api/v1/evaluate`

Scope: `sdk`.

```json
{
  "flag": "checkout-redesign",
  "environment": "production",
  "context": {"key": "user-9", "role": "staff", "country": "NL"}
}
```

Response:

```json
{
  "flag": "checkout-redesign",
  "environment": "production",
  "variation": 1,
  "value": true,
  "reason": "RULE_MATCH",
  "ruleId": "staff",
  "bucket": 41234,
  "bucketingKey": "user-9",
  "detail": "matched rule 'staff'"
}
```

Reasons: `FLAG_NOT_FOUND`, `FLAG_OFF`, `TARGET_MATCH`, `RULE_MATCH`, `FALLTHROUGH`,
`ERROR`.

### `POST /api/v1/evaluate-all`

Evaluates every non-archived flag for the same context.

## Audit and stats

### `GET /api/v1/audit?limit=60&flag=checkout-redesign`

Scope: `sdk`.

### `GET /api/v1/stats`

Returns flag counts and process-lifetime evaluation counters (reset on restart).

## Keys

### `GET /api/v1/keys`

Scope: `admin`.

### `POST /api/v1/keys`

Scope: `admin`. Returns the plaintext key once.

```json
{"name":"backend-prod","scope":"sdk"}
```

### `DELETE /api/v1/keys/{key_id}`

Scope: `admin`.
