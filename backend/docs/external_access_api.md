# Product API

This document explains how to use the external access API in a simple and practical way.

The API has two parts:

- Partner access: read-only product feed for external companies
- Admin access: create, update, recreate, and delete external API keys

Base route:

```text
/api/external-access
```

Example production base URL:

```text
https://pim.example.com/api/external-access
```

## Quick Start

If you are an external company and only need product data:

1. Ask a super admin to create an external access API key
2. Send that key in the `X-API-Key` header
3. Call:
   - `GET /api/external-access/products`
   - `GET /api/external-access/products/{sku}`

Example:

```bash
curl -H "X-API-Key: external_live_your_generated_key_here" \
  "https://pim.example.com/api/external-access/products?page=1&per_page=100"
```

## Authentication

### Partner Authentication

Partner-facing endpoints use an external API key.

Send it in this header:

```http
X-API-Key: external_live_your_generated_key_here
```

If the key is missing, disabled, or invalid, the API returns `401 Unauthorized`.

### Admin Authentication

Admin endpoints use the main Product Manager authentication system.

You must be logged in as a `super_admin` and send your normal bearer token:

```http
Authorization: Bearer <your-jwt-token>
```

## Endpoints Overview

### Partner Endpoints

- `GET /api/external-access/docs`
- `GET /api/external-access/docs/{page}`
- `GET /api/external-access/reference`
- `GET /api/external-access/health`
- `GET /api/external-access/fields`
- `GET /api/external-access/brands`
- `GET /api/external-access/categories`
- `GET /api/external-access/products`
- `GET /api/external-access/products/by-barcode/{barcode}`
- `GET /api/external-access/products/{sku}`

### Admin Endpoints

- `GET /api/external-access/keys`
- `POST /api/external-access/keys`
- `PUT /api/external-access/keys/{key_id}`
- `DELETE /api/external-access/keys/{key_id}`
- `POST /api/external-access/keys/{key_id}/recreate`

## Partner Endpoints

### 1. Get This Documentation

```http
GET /api/external-access/docs
```

What it does:

- Returns the browser-friendly external access documentation page

Example:

```bash
curl "https://pim.example.com/api/external-access/docs"
```

### 2. Open The Interactive API Reference

```http
GET /api/external-access/reference
```

What it does:

- Opens the Swagger / OpenAPI reference for the partner endpoints

### 3. Health Check

```http
GET /api/external-access/health
```

What it does:

- Returns a simple status payload for monitoring and connectivity checks

Example response:

```json
{
  "status": "ok",
  "service": "external-access",
  "version": "1.0.0"
}
```

### 4. Get Allowed Fields

```http
GET /api/external-access/fields
```

Authentication:

- Not required

What it does:

- Returns the exact fields exposed by the partner feed

### 5. Get Brands And Categories

```http
GET /api/external-access/brands
GET /api/external-access/categories
```

Authentication:

- Required
- Use `X-API-Key`

What it does:

- Returns the unique brands or categories currently available in the partner feed

### 6. Get Products

```http
GET /api/external-access/products
```

Authentication:

- Required
- Use `X-API-Key`

Query parameters:

- `page`: page number, default `1`
- `per_page`: items per page, default `100`, minimum `1`, maximum `500`
- `barcode`: exact primary barcode filter
- `brand`: exact brand filter, case-insensitive
- `category`: exact category filter, case-insensitive

Example:

```bash
curl -H "X-API-Key: external_live_your_generated_key_here" \
  "https://pim.example.com/api/external-access/products?page=1&per_page=100&brand=Clinique"
```

Example response:

```json
{
  "products": [
    {
      "title": "150ml Bhome - Musc Blanc - Brume Parfumee & Hydratante",
      "barcode": "3770026879054",
      "sku": "3770026879054demo",
      "ecommerce_image": "https://cdn.example.com/product.png",
      "stock": 33,
      "brand": "Bhome",
      "category": "Health & Beauty",
      "measurement": "150ml",
      "dimensions": {
        "weight": 0,
        "length": null,
        "width": 10,
        "height": null
      },
      "max_price_partner_channel": 12.5
    }
  ],
  "total": 2696,
  "page": 1,
  "per_page": 100,
  "total_pages": 27
}
```

### 7. Get One Product By Barcode

```http
GET /api/external-access/products/by-barcode/{barcode}
```

Authentication:

- Required
- Use `X-API-Key`

### 8. Get One Product By SKU

```http
GET /api/external-access/products/{sku}
```

Authentication:

- Required
- Use `X-API-Key`

Example:

```bash
curl -H "X-API-Key: external_live_your_generated_key_here" \
  "https://pim.example.com/api/external-access/products/3770026879054demo"
```

Success response example:

```json
{
  "title": "150ml Bhome - Musc Blanc - Brume Parfumee & Hydratante",
  "barcode": "3770026879054",
  "sku": "3770026879054demo",
  "ecommerce_image": "https://cdn.example.com/product.png",
  "stock": 33,
  "brand": "Bhome",
  "category": "Health & Beauty",
  "measurement": "150ml",
  "dimensions": {
    "weight": 0,
    "length": null,
    "width": 10,
    "height": null
  },
  "max_price_partner_channel": 12.5
}
```

If the SKU does not exist:

- Response code: `404`
- Response body:

```json
{
  "detail": "Product not found"
}
```

## Returned Product Fields

Each product includes only the approved external-access fields:

- `title`
- `barcode`
- `sku`
- `ecommerce_image`
- `stock`
- `brand`
- `category`
- `measurement`
- `dimensions.weight`
- `dimensions.length`
- `dimensions.width`
- `dimensions.height`
- `max_price_partner_channel`

### Field Notes

- `barcode`: primary barcode only
- `ecommerce_image`: best available e-commerce image URL
- `stock`: current stock converted to integer
- `category`: comes from `categorie` or `category` in the source product
- `max_price_partner_channel`: only populated if that channel exists and has `max_price`

## Admin Endpoints

These endpoints are for internal management only.

Authentication:

- Required
- Must be a logged-in `super_admin`
- Use `Authorization: Bearer <jwt>`

### 1. List Keys

```http
GET /api/external-access/keys
```

Example:

```bash
curl -H "Authorization: Bearer <jwt>" \
  "https://pim.example.com/api/external-access/keys"
```

Example response:

```json
{
  "keys": [
    {
      "id": "1f5b9fb3-9af1-4a1b-8bd5-f967a2b3db2d",
      "api_key_name": "Partner A",
      "notes": "Main integration key",
      "is_active": true,
      "key_prefix": "external_live_abcd...",
      "created_at": "2026-03-31T11:00:00+00:00",
      "updated_at": "2026-03-31T11:00:00+00:00",
      "last_used_at": "2026-03-31T11:30:00+00:00"
    }
  ]
}
```

### 2. Create Key

```http
POST /api/external-access/keys
```

Request body:

```json
{
  "api_key_name": "Partner A",
  "notes": "Main integration key",
  "is_active": true
}
```

Example:

```bash
curl -X POST \
  -H "Authorization: Bearer <jwt>" \
  -H "Content-Type: application/json" \
  -d "{\"api_key_name\":\"Partner A\",\"notes\":\"Main integration key\",\"is_active\":true}" \
  "https://pim.example.com/api/external-access/keys"
```

Important:

- The raw `api_key` is returned only at creation/recreation time
- Save it immediately

Example response:

```json
{
  "key": {
    "id": "1f5b9fb3-9af1-4a1b-8bd5-f967a2b3db2d",
    "api_key_name": "Partner A",
    "notes": "Main integration key",
    "is_active": true,
    "key_prefix": "external_live_abcd...",
    "created_at": "2026-03-31T11:00:00+00:00",
    "updated_at": "2026-03-31T11:00:00+00:00",
    "last_used_at": null
  },
  "api_key": "external_live_the_full_secret_value_here"
}
```

### 3. Update Key

```http
PUT /api/external-access/keys/{key_id}
```

Request body fields are optional:

- `api_key_name`
- `notes`
- `is_active`

Example:

```bash
curl -X PUT \
  -H "Authorization: Bearer <jwt>" \
  -H "Content-Type: application/json" \
  -d "{\"notes\":\"Updated notes\",\"is_active\":false}" \
  "https://pim.example.com/api/external-access/keys/1f5b9fb3-9af1-4a1b-8bd5-f967a2b3db2d"
```

### 4. Delete Key

```http
DELETE /api/external-access/keys/{key_id}
```

Example:

```bash
curl -X DELETE \
  -H "Authorization: Bearer <jwt>" \
  "https://pim.example.com/api/external-access/keys/1f5b9fb3-9af1-4a1b-8bd5-f967a2b3db2d"
```

Example response:

```json
{
  "message": "External access API key deleted successfully"
}
```

### 5. Recreate Key

```http
POST /api/external-access/keys/{key_id}/recreate
```

What it does:

- keeps the same key record
- generates a brand-new raw secret
- invalidates the previous raw key

Example:

```bash
curl -X POST \
  -H "Authorization: Bearer <jwt>" \
  "https://pim.example.com/api/external-access/keys/1f5b9fb3-9af1-4a1b-8bd5-f967a2b3db2d/recreate"
```

Important:

- The old raw key stops working
- The new raw key is shown only once in the response

## Common Response Codes

### `200 OK`

- Successful GET, PUT, or recreate request

### `201 Created`

- Successful key creation

### `401 Unauthorized`

Examples:

- missing `X-API-Key`
- invalid external API key
- missing bearer token
- user not authorized

Typical response:

```json
{
  "detail": "Invalid external access API key"
}
```

### `404 Not Found`

Examples:

- product SKU does not exist
- API key id does not exist

### `422 Unprocessable Entity`

- invalid request body
- invalid query params such as bad `page` or `per_page`

## Best Practices

- Store external API keys securely
- Never expose raw keys in frontend code
- Save the raw key immediately when created or recreated
- Use pagination instead of requesting very large pages unless necessary
- Treat `sku` as the stable identifier for product lookups
- Rotate keys by using the recreate endpoint when needed
- Deactivate keys instead of deleting them if you want a temporary block

## Simple Integration Example

Example in JavaScript using `fetch`:

```js
const response = await fetch(
  "https://pim.example.com/api/external-access/products?page=1&per_page=100",
  {
    headers: {
      "X-API-Key": "external_live_your_generated_key_here",
    },
  }
);

if (!response.ok) {
  throw new Error(`Request failed: ${response.status}`);
}

const data = await response.json();
console.log(data.products);
```

## Summary

Use this API when you want to expose a safe, filtered product feed to external companies without giving them direct access to the full Product Manager system.

Main read-only endpoints:

- `GET /api/external-access/products`
- `GET /api/external-access/products/{sku}`

Main admin endpoints:

- `GET /api/external-access/keys`
- `POST /api/external-access/keys`
- `PUT /api/external-access/keys/{key_id}`
- `DELETE /api/external-access/keys/{key_id}`
- `POST /api/external-access/keys/{key_id}/recreate`
