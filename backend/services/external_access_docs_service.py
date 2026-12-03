"""
External access docs and OpenAPI helpers.
"""
# ruff: noqa: E501

from html import escape
from typing import Any, TypedDict, cast

from fastapi import Request
from fastapi.openapi.utils import get_openapi

DOCS_PAGE_ORDER = (
    "overview",
    "authentication",
    "endpoints",
    "endpoint-products",
    "endpoint-product-sku",
    "endpoint-product-barcode",
    "endpoint-brands",
    "endpoint-categories",
    "endpoint-fields",
    "endpoint-health",
    "fields",
    "errors",
)


class DocsSection(TypedDict):
    """Structured content block rendered inside a docs page."""

    id: str
    title: str
    content: str


class DocsPage(TypedDict):
    """Structured metadata for a single docs page."""

    label: str
    parent: str | None
    eyebrow: str
    title: str
    description: str
    section_ids: list[str]


def _get_external_access_public_origin(request: Request) -> str:
    """Return the best public origin for docs and example URLs."""
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    forwarded_host = request.headers.get("x-forwarded-host", "")
    host = (
        (forwarded_host or request.headers.get("host") or request.url.netloc).split(",")[0].strip()
    )
    scheme = (forwarded_proto or request.url.scheme or "https").split(",")[0].strip()

    host_lower = host.lower()
    if host_lower.startswith("stage.pim.example.com"):
        return "https://stage.pim.example.com"
    if host_lower.startswith("pim.example.com"):
        return "https://pim.example.com"
    if host_lower.startswith("localhost") or host_lower.startswith("127.0.0.1"):
        return f"{scheme}://{host}"

    return f"{scheme}://{host}"


def build_external_access_openapi(request: Request) -> dict[str, Any]:
    """Build a Swagger/OpenAPI schema for partner-facing external access endpoints only."""
    allowed_public_paths = {
        "/api/external-access/health",
        "/api/external-access/fields",
    }
    protected_exact_paths = {
        "/api/external-access/brands",
        "/api/external-access/categories",
        "/api/external-access/products/by-barcode/{barcode}",
    }
    public_routes = [
        route
        for route in request.app.routes
        if (
            getattr(route, "path", "").startswith("/api/external-access/products")
            or getattr(route, "path", "") in allowed_public_paths
            or getattr(route, "path", "") in protected_exact_paths
        )
    ]

    schema = get_openapi(
        title="Product API",
        version="1.0.0",
        description="Public read-only API for the external access product feed.",
        routes=public_routes,
    )

    schema["components"] = schema.get("components", {})
    schema["components"]["securitySchemes"] = {
        "ExternalAccessApiKey": {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-Key",
            "description": "External access partner API key",
        }
    }

    for path, path_item in schema.get("paths", {}).items():
        for operation in path_item.values():
            if isinstance(operation, dict):
                if (
                    path.startswith("/api/external-access/products")
                    or path in protected_exact_paths
                ):
                    operation["security"] = [{"ExternalAccessApiKey": []}]
                else:
                    operation["security"] = []

    return cast(dict[str, Any], schema)


def build_external_access_docs_html(request: Request, page_slug: str = "overview") -> str:
    """Render a polished public docs page for the external access API."""
    origin = _get_external_access_public_origin(request)
    api_base = f"{origin}/api/external-access"
    docs_root = f"{api_base}/docs"
    reference_url = f"{api_base}/reference"

    sections: list[DocsSection] = [
        {
            "id": "overview",
            "title": "Overview",
            "content": """
                <p>The Product API gives approved partners a read-only pull feed from our product database.
                The payload is intentionally limited to safe, commercial catalog data only.</p>
                <div class="callout">
                  <strong>Allowed product data only:</strong>
                  title, barcode, sku, e-commerce image, stock, brand, category, measurement,
                  and dimensions.
                </div>
            """,
        },
        {
            "id": "authentication",
            "title": "Authentication",
            "content": f"""
                <p>Partner requests use an API key passed in the <code>X-API-Key</code> header.</p>
                <pre><code>X-API-Key: external_live_your_generated_key_here</code></pre>
                <p>Super admins create and rotate these keys from the Product Manager settings screen.</p>
                <p>The interactive API reference is available at
                <a href="{escape(reference_url)}" target="_blank" rel="noopener noreferrer">API Reference</a>.</p>
            """,
        },
        {
            "id": "authentication-flow",
            "title": "Authentication Flow",
            "content": """
                <ol>
                  <li>A super admin creates a Product API key in Product Manager.</li>
                  <li>The raw key is shown once and must be saved by the receiving company.</li>
                  <li>The company sends the key in the <code>X-API-Key</code> request header.</li>
                  <li>If the key is missing, disabled, or invalid, protected endpoints return <code>401</code>.</li>
                </ol>
                <table class="params-table">
                  <thead><tr><th>Header</th><th>Type</th><th>Required</th><th>Description</th></tr></thead>
                  <tbody>
                    <tr><td><code>X-API-Key</code></td><td>string</td><td>Yes, for protected endpoints</td><td>Partner API key created by a super admin.</td></tr>
                  </tbody>
                </table>
            """,
        },
        {
            "id": "authentication-python",
            "title": "Python Test Code",
            "content": f"""
                <pre><code>import requests

headers = {{
    "X-API-Key": "external_live_test_key_here",
}}

response = requests.get(
    "{escape(api_base)}/products",
    headers=headers,
    params={{"page": 1, "per_page": 1}},
    timeout=30,
)
response.raise_for_status()
payload = response.json()
print(payload["products"][0]["sku"] if payload["products"] else "No products")</code></pre>
            """,
        },
        {
            "id": "endpoints",
            "title": "Endpoints",
            "content": """
                <div class="endpoint-card">
                  <div class="endpoint-method get">GET</div>
                  <div>
                    <div class="endpoint-path">/products</div>
                    <div class="endpoint-desc">Paginated product feed with approved fields only.</div>
                  </div>
                </div>
                <div class="endpoint-card">
                  <div class="endpoint-method get">GET</div>
                  <div>
                    <div class="endpoint-path">/products/{{sku}}</div>
                    <div class="endpoint-desc">Fetch one approved product payload by SKU.</div>
                  </div>
                </div>
                <div class="endpoint-card">
                  <div class="endpoint-method get">GET</div>
                  <div>
                    <div class="endpoint-path">/products/by-barcode/{{barcode}}</div>
                    <div class="endpoint-desc">Fetch one approved product payload by primary barcode.</div>
                  </div>
                </div>
                <div class="endpoint-card">
                  <div class="endpoint-method get">GET</div>
                  <div>
                    <div class="endpoint-path">/brands</div>
                    <div class="endpoint-desc">List brands available in the partner feed.</div>
                  </div>
                </div>
                <div class="endpoint-card">
                  <div class="endpoint-method get">GET</div>
                  <div>
                    <div class="endpoint-path">/categories</div>
                    <div class="endpoint-desc">List categories available in the partner feed.</div>
                  </div>
                </div>
                <div class="endpoint-card">
                  <div class="endpoint-method get">GET</div>
                  <div>
                    <div class="endpoint-path">/fields</div>
                    <div class="endpoint-desc">List the exact fields exposed by the partner feed.</div>
                  </div>
                </div>
                <div class="endpoint-card">
                  <div class="endpoint-method get">GET</div>
                  <div>
                    <div class="endpoint-path">/health</div>
                    <div class="endpoint-desc">Simple heartbeat endpoint for integration monitoring.</div>
                  </div>
                </div>
            """,
        },
        {
            "id": "endpoints-guidance",
            "title": "How To Navigate These Docs",
            "content": """
                <p>The <strong>Endpoints</strong> page is only an index. Each nested endpoint page in the left menu has its own detailed explanation, parameter tables, Python request examples, sample responses, and status code notes.</p>
                <p>Use the nested links under <strong>Endpoints</strong> for implementation-level detail.</p>
            """,
        },
        {
            "id": "endpoint-products",
            "title": "GET /products",
            "content": f"""
                <p>Returns a paginated product feed with only the approved partner fields.</p>
                <table class="params-table">
                  <thead><tr><th>Query</th><th>Type</th><th>Description</th></tr></thead>
                  <tbody>
                    <tr><td><code>page</code></td><td>integer</td><td>Page number, default <code>1</code></td></tr>
                    <tr><td><code>per_page</code></td><td>integer</td><td>Items per page, default <code>100</code>, max <code>500</code></td></tr>
                    <tr><td><code>barcode</code></td><td>string</td><td>Exact primary barcode filter</td></tr>
                    <tr><td><code>brand</code></td><td>string</td><td>Exact brand filter, case-insensitive</td></tr>
                    <tr><td><code>category</code></td><td>string</td><td>Exact category filter, case-insensitive</td></tr>
                  </tbody>
                </table>
                <pre><code>import requests

response = requests.get(
    "{escape(api_base)}/products",
    headers={{"X-API-Key": "external_live_test_key_here"}},
    params={{"page": 1, "per_page": 25, "brand": "Clinique"}},
    timeout=30,
)
response.raise_for_status()
data = response.json()</code></pre>
            """,
        },
        {
            "id": "endpoint-products-response",
            "title": "Response Shape",
            "content": """
                <p>The response wraps products in a paging envelope.</p>
                <pre><code>{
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
      }
    }
  ],
  "total": 1,
  "page": 1,
  "per_page": 25,
  "total_pages": 1
}</code></pre>
            """,
        },
        {
            "id": "endpoint-products-errors",
            "title": "Common Errors",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Status</th><th>Meaning</th></tr></thead>
                  <tbody>
                    <tr><td><code>200</code></td><td>Request succeeded.</td></tr>
                    <tr><td><code>401</code></td><td>Missing, disabled, or invalid external API key.</td></tr>
                    <tr><td><code>422</code></td><td>Invalid paging or filter query parameters.</td></tr>
                  </tbody>
                </table>
            """,
        },
        {
            "id": "endpoint-product-sku",
            "title": "GET /products/{sku}",
            "content": f"""
                <p>Returns one approved product payload by SKU.</p>
                <pre><code>import requests

response = requests.get(
    "{escape(api_base)}/products/3770026879054demo",
    headers={{"X-API-Key": "external_live_test_key_here"}},
    timeout=30,
)
response.raise_for_status()
product = response.json()</code></pre>
            """,
        },
        {
            "id": "endpoint-product-sku-details",
            "title": "Path Parameter and Response",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Name</th><th>Type</th><th>Description</th></tr></thead>
                  <tbody>
                    <tr><td><code>sku</code></td><td>string</td><td>Exact product SKU to fetch.</td></tr>
                  </tbody>
                </table>
                <pre><code>{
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
  }
}</code></pre>
            """,
        },
        {
            "id": "endpoint-product-sku-errors",
            "title": "Common Errors",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Status</th><th>Meaning</th></tr></thead>
                  <tbody>
                    <tr><td><code>200</code></td><td>Request succeeded.</td></tr>
                    <tr><td><code>401</code></td><td>Missing, disabled, or invalid external API key.</td></tr>
                    <tr><td><code>404</code></td><td>The SKU was not found in the partner feed.</td></tr>
                  </tbody>
                </table>
            """,
        },
        {
            "id": "endpoint-product-barcode",
            "title": "GET /products/by-barcode/{barcode}",
            "content": f"""
                <p>Returns one approved product payload by its primary barcode.</p>
                <pre><code>import requests

response = requests.get(
    "{escape(api_base)}/products/by-barcode/3770026879054",
    headers={{"X-API-Key": "external_live_test_key_here"}},
    timeout=30,
)
response.raise_for_status()
product = response.json()</code></pre>
            """,
        },
        {
            "id": "endpoint-product-barcode-details",
            "title": "Path Parameter and Response",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Name</th><th>Type</th><th>Description</th></tr></thead>
                  <tbody>
                    <tr><td><code>barcode</code></td><td>string</td><td>Exact primary barcode to fetch.</td></tr>
                  </tbody>
                </table>
                <pre><code>{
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
  }
}</code></pre>
            """,
        },
        {
            "id": "endpoint-product-barcode-errors",
            "title": "Common Errors",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Status</th><th>Meaning</th></tr></thead>
                  <tbody>
                    <tr><td><code>200</code></td><td>Request succeeded.</td></tr>
                    <tr><td><code>401</code></td><td>Missing, disabled, or invalid external API key.</td></tr>
                    <tr><td><code>404</code></td><td>The barcode was not found in the partner feed.</td></tr>
                  </tbody>
                </table>
            """,
        },
        {
            "id": "endpoint-brands",
            "title": "GET /brands",
            "content": f"""
                <p>Returns the unique brand names available in the external partner feed.</p>
                <pre><code>import requests

response = requests.get(
    "{escape(api_base)}/brands",
    headers={{"X-API-Key": "external_live_test_key_here"}},
    timeout=30,
)
response.raise_for_status()
brands = response.json()["items"]</code></pre>
                <pre><code>{{
  "items": ["Bhome", "Clinique", "Guess", "Nina Ricci"]
}}</code></pre>
            """,
        },
        {
            "id": "endpoint-brands-details",
            "title": "When To Use It",
            "content": """
                <p>Use this endpoint to populate brand dropdowns in your system or to validate brand names before
                filtering <code>GET /products</code> by brand.</p>
            """,
        },
        {
            "id": "endpoint-brands-contract",
            "title": "Arguments, Response Type, and Errors",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Item</th><th>Type</th><th>Description</th></tr></thead>
                  <tbody>
                    <tr><td>Headers</td><td>string</td><td>Requires <code>X-API-Key</code>.</td></tr>
                    <tr><td>Query parameters</td><td>none</td><td>This endpoint does not accept query parameters.</td></tr>
                    <tr><td>Response body</td><td><code>{"items": list[string]}</code></td><td>Sorted unique brand names.</td></tr>
                  </tbody>
                </table>
                <pre><code>import requests

response = requests.get(
    "https://pim.example.com/api/external-access/brands",
    headers={"X-API-Key": "external_live_test_key_here"},
    timeout=30,
)
response.raise_for_status()
brands = response.json()["items"]
assert isinstance(brands, list)</code></pre>
                <table class="params-table">
                  <thead><tr><th>Status</th><th>Meaning</th></tr></thead>
                  <tbody>
                    <tr><td><code>200</code></td><td>Request succeeded.</td></tr>
                    <tr><td><code>401</code></td><td>Missing, disabled, or invalid external API key.</td></tr>
                  </tbody>
                </table>
            """,
        },
        {
            "id": "endpoint-categories",
            "title": "GET /categories",
            "content": f"""
                <p>Returns the unique category names available in the external partner feed.</p>
                <pre><code>import requests

response = requests.get(
    "{escape(api_base)}/categories",
    headers={{"X-API-Key": "external_live_test_key_here"}},
    timeout=30,
)
response.raise_for_status()
categories = response.json()["items"]</code></pre>
                <pre><code>{{
  "items": ["Cosmetiques", "Health & Beauty", "Parfums et eaux de Cologne"]
}}</code></pre>
            """,
        },
        {
            "id": "endpoint-categories-details",
            "title": "When To Use It",
            "content": """
                <p>Use this endpoint to populate category dropdowns in your system or to validate category names
                before filtering <code>GET /products</code> by category.</p>
            """,
        },
        {
            "id": "endpoint-categories-contract",
            "title": "Arguments, Response Type, and Errors",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Item</th><th>Type</th><th>Description</th></tr></thead>
                  <tbody>
                    <tr><td>Headers</td><td>string</td><td>Requires <code>X-API-Key</code>.</td></tr>
                    <tr><td>Query parameters</td><td>none</td><td>This endpoint does not accept query parameters.</td></tr>
                    <tr><td>Response body</td><td><code>{"items": list[string]}</code></td><td>Sorted unique category names.</td></tr>
                  </tbody>
                </table>
                <pre><code>import requests

response = requests.get(
    "https://pim.example.com/api/external-access/categories",
    headers={"X-API-Key": "external_live_test_key_here"},
    timeout=30,
)
response.raise_for_status()
categories = response.json()["items"]
assert isinstance(categories, list)</code></pre>
                <table class="params-table">
                  <thead><tr><th>Status</th><th>Meaning</th></tr></thead>
                  <tbody>
                    <tr><td><code>200</code></td><td>Request succeeded.</td></tr>
                    <tr><td><code>401</code></td><td>Missing, disabled, or invalid external API key.</td></tr>
                  </tbody>
                </table>
            """,
        },
        {
            "id": "endpoint-fields",
            "title": "GET /fields",
            "content": f"""
                <p>Returns the exact allowed field contract exposed to partners.</p>
                <pre><code>import requests

response = requests.get(
    "{escape(api_base)}/fields",
    timeout=30,
)
response.raise_for_status()
fields = response.json()["fields"]</code></pre>
                <pre><code>{{
  "fields": [
    {{"field": "title", "label": "Title", "description": "Product title."}},
    {{"field": "barcode", "label": "Barcode", "description": "Primary product barcode."}}
  ]
}}</code></pre>
            """,
        },
        {
            "id": "endpoint-fields-details",
            "title": "Why It Matters",
            "content": """
                <p>This endpoint is the safest way for an integrator to confirm the approved contract before
                consuming product payloads. It is public and does not require an API key.</p>
            """,
        },
        {
            "id": "endpoint-fields-contract",
            "title": "Arguments, Response Type, and Example",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Item</th><th>Type</th><th>Description</th></tr></thead>
                  <tbody>
                    <tr><td>Headers</td><td>none</td><td>No authentication required.</td></tr>
                    <tr><td>Query parameters</td><td>none</td><td>This endpoint does not accept query parameters.</td></tr>
                    <tr><td>Response body</td><td><code>{"fields": list[object]}</code></td><td>Each object contains <code>field</code>, <code>label</code>, and <code>description</code>.</td></tr>
                  </tbody>
                </table>
                <pre><code>import requests

response = requests.get(
    "https://pim.example.com/api/external-access/fields",
    timeout=30,
)
response.raise_for_status()
fields = response.json()["fields"]
for field in fields:
    print(field["field"], "-", field["description"])</code></pre>
                <pre><code>{
  "fields": [
    {"field": "title", "label": "Title", "description": "Product title."},
    {"field": "barcode", "label": "Barcode", "description": "Primary product barcode."},
    {"field": "dimensions.width", "label": "Width", "description": "Product width dimension."}
  ]
}</code></pre>
            """,
        },
        {
            "id": "endpoint-health",
            "title": "GET /health",
            "content": f"""
                <p>Returns a simple health payload for integration monitoring.</p>
                <pre><code>import requests

response = requests.get(
    "{escape(api_base)}/health",
    timeout=30,
)
response.raise_for_status()
status = response.json()</code></pre>
                <pre><code>{{
  "status": "ok",
  "service": "external-access",
  "version": "1.0.0"
}}</code></pre>
            """,
        },
        {
            "id": "endpoint-health-details",
            "title": "Monitoring Use",
            "content": """
                <p>Use this endpoint for smoke tests, uptime checks, and deployment monitoring. It is public and
                does not require an API key.</p>
            """,
        },
        {
            "id": "endpoint-health-contract",
            "title": "Arguments, Response Type, and Example",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Item</th><th>Type</th><th>Description</th></tr></thead>
                  <tbody>
                    <tr><td>Headers</td><td>none</td><td>No authentication required.</td></tr>
                    <tr><td>Query parameters</td><td>none</td><td>This endpoint does not accept query parameters.</td></tr>
                    <tr><td>Response body</td><td><code>{"status": string, "service": string, "version": string}</code></td><td>Simple public health payload.</td></tr>
                  </tbody>
                </table>
                <pre><code>import requests

response = requests.get(
    "https://pim.example.com/api/external-access/health",
    timeout=30,
)
response.raise_for_status()
health = response.json()
assert health["status"] == "ok"</code></pre>
                <table class="params-table">
                  <thead><tr><th>Status</th><th>Meaning</th></tr></thead>
                  <tbody>
                    <tr><td><code>200</code></td><td>Service is reachable and responding.</td></tr>
                  </tbody>
                </table>
            """,
        },
        {
            "id": "products-endpoint",
            "title": "Get Products",
            "content": f"""
                <p>Use <code>GET /products</code> to pull the catalog in pages.</p>
                <table class="params-table">
                  <thead><tr><th>Query</th><th>Type</th><th>Description</th></tr></thead>
                  <tbody>
                    <tr><td><code>page</code></td><td>integer</td><td>Page number, default <code>1</code></td></tr>
                    <tr><td><code>per_page</code></td><td>integer</td><td>Items per page, default <code>100</code>, max <code>500</code></td></tr>
                    <tr><td><code>barcode</code></td><td>string</td><td>Exact primary barcode filter</td></tr>
                    <tr><td><code>brand</code></td><td>string</td><td>Exact brand filter, case-insensitive</td></tr>
                    <tr><td><code>category</code></td><td>string</td><td>Exact category filter, case-insensitive</td></tr>
                  </tbody>
                </table>
                <pre><code>import requests

response = requests.get(
    "{escape(api_base)}/products",
    headers={{"X-API-Key": "external_live_your_generated_key_here"}},
    params={{"page": 1, "per_page": 100, "brand": "Clinique"}},
    timeout=30,
)
response.raise_for_status()
data = response.json()</code></pre>
            """,
        },
        {
            "id": "single-product",
            "title": "Get One Product",
            "content": f"""
                <p>Use <code>GET /products/{{sku}}</code> when you already know the SKU.</p>
                <pre><code>import requests

response = requests.get(
    "{escape(api_base)}/products/3770026879054demo",
    headers={{"X-API-Key": "external_live_your_generated_key_here"}},
    timeout=30,
)
response.raise_for_status()
product = response.json()</code></pre>
                <p>Or lookup directly by primary barcode:</p>
                <pre><code>import requests

response = requests.get(
    "{escape(api_base)}/products/by-barcode/3770026879054",
    headers={{"X-API-Key": "external_live_your_generated_key_here"}},
    timeout=30,
)
response.raise_for_status()
product = response.json()</code></pre>
            """,
        },
        {
            "id": "payload",
            "title": "Returned Payload",
            "content": """
                <p>Each product includes only these allowed fields:</p>
                <ul class="field-list">
                  <li><code>title</code></li>
                  <li><code>barcode</code></li>
                  <li><code>sku</code></li>
                  <li><code>ecommerce_image</code></li>
                  <li><code>stock</code></li>
                  <li><code>brand</code></li>
                  <li><code>category</code></li>
                  <li><code>measurement</code></li>
                  <li><code>dimensions.weight</code></li>
                  <li><code>dimensions.length</code></li>
                  <li><code>dimensions.width</code></li>
                  <li><code>dimensions.height</code></li>
                </ul>
                <pre><code>{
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
  }
}</code></pre>
            """,
        },
        {
            "id": "field-definitions",
            "title": "Field-by-Field Definitions",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Field</th><th>Type</th><th>Description</th></tr></thead>
                  <tbody>
                    <tr><td><code>title</code></td><td>string | null</td><td>Product title.</td></tr>
                    <tr><td><code>barcode</code></td><td>string | null</td><td>Primary product barcode.</td></tr>
                    <tr><td><code>sku</code></td><td>string</td><td>Stable SKU.</td></tr>
                    <tr><td><code>ecommerce_image</code></td><td>string | null</td><td>Primary e-commerce image URL.</td></tr>
                    <tr><td><code>stock</code></td><td>integer</td><td>Current available stock quantity.</td></tr>
                    <tr><td><code>brand</code></td><td>string | null</td><td>Product brand name.</td></tr>
                    <tr><td><code>category</code></td><td>string | null</td><td>Product category name.</td></tr>
                    <tr><td><code>measurement</code></td><td>string | null</td><td>Display measurement such as 100ml.</td></tr>
                    <tr><td><code>dimensions.weight</code></td><td>number | null</td><td>Weight dimension.</td></tr>
                    <tr><td><code>dimensions.length</code></td><td>number | null</td><td>Length dimension.</td></tr>
                    <tr><td><code>dimensions.width</code></td><td>number | null</td><td>Width dimension.</td></tr>
                    <tr><td><code>dimensions.height</code></td><td>number | null</td><td>Height dimension.</td></tr>
                  </tbody>
                </table>
            """,
        },
        {
            "id": "fields-python",
            "title": "Python Contract Test",
            "content": """
                <pre><code>import requests

response = requests.get(
    "https://pim.example.com/api/external-access/fields",
    timeout=30,
)
response.raise_for_status()
fields = {item["field"] for item in response.json()["fields"]}

required = {
    "title",
    "barcode",
    "sku",
    "ecommerce_image",
    "stock",
    "brand",
    "category",
    "measurement",
    "dimensions.weight",
    "dimensions.length",
    "dimensions.width",
    "dimensions.height",
}

missing = required - fields
assert not missing, f"Missing fields: {missing}"</code></pre>
            """,
        },
        {
            "id": "errors",
            "title": "Errors",
            "content": """
                <table class="params-table">
                  <thead><tr><th>Status</th><th>Meaning</th></tr></thead>
                  <tbody>
                    <tr><td><code>200</code></td><td>Request succeeded</td></tr>
                    <tr><td><code>401</code></td><td>Missing, disabled, or invalid external API key</td></tr>
                    <tr><td><code>404</code></td><td>SKU not found</td></tr>
                    <tr><td><code>422</code></td><td>Invalid query parameters</td></tr>
                  </tbody>
                </table>
            """,
        },
        {
            "id": "error-responses",
            "title": "Typical Error Payloads",
            "content": """
                <p>Protected endpoints usually return a JSON error body with a <code>detail</code> field.</p>
                <pre><code>{
  "detail": "Not authenticated"
}</code></pre>
                <pre><code>{
  "detail": "Product not found"
}</code></pre>
            """,
        },
        {
            "id": "errors-python",
            "title": "Python Error Handling Example",
            "content": """
                <pre><code>import requests

try:
    response = requests.get(
        "https://pim.example.com/api/external-access/products/unknown-sku",
        headers={"X-API-Key": "external_live_test_key_here"},
        timeout=30,
    )
    response.raise_for_status()
except requests.HTTPError as exc:
    print("Status:", exc.response.status_code)
    print("Body:", exc.response.json())</code></pre>
            """,
        },
        {
            "id": "reference",
            "title": "Interactive Reference",
            "content": f"""
                <p>If you prefer schema-driven docs with response models and request testing, open the Swagger reference:</p>
                <p><a class="primary-link" href="{escape(reference_url)}" target="_blank" rel="noopener noreferrer">Open API Reference</a></p>
            """,
        },
    ]

    docs_pages: dict[str, DocsPage] = {
        "overview": {
            "label": "Overview",
            "parent": None,
            "eyebrow": "Product Feed",
            "title": "Product API",
            "description": (
                "Safe, read-only pull access for approved partners. This API exposes only the "
                "commercial fields needed for external integrations and nothing beyond that "
                "limited contract."
            ),
            "section_ids": ["overview"],
        },
        "authentication": {
            "label": "Authentication",
            "parent": None,
            "eyebrow": "Partner Access",
            "title": "Authentication",
            "description": "Partner requests use an API key in the X-API-Key header.",
            "section_ids": ["authentication", "authentication-flow", "authentication-python"],
        },
        "endpoints": {
            "label": "Endpoints",
            "parent": None,
            "eyebrow": "API Surface",
            "title": "Available Endpoints",
            "description": "Choose an endpoint page from the nested menu to see full request details, examples, and responses.",
            "section_ids": ["endpoints", "endpoints-guidance"],
        },
        "endpoint-products": {
            "label": "GET /products",
            "parent": "endpoints",
            "eyebrow": "Endpoint Details",
            "title": "GET /products",
            "description": "Paginated product feed with optional barcode, brand, and category filters.",
            "section_ids": [
                "endpoint-products",
                "endpoint-products-response",
                "endpoint-products-errors",
            ],
        },
        "endpoint-product-sku": {
            "label": "GET /products/{sku}",
            "parent": "endpoints",
            "eyebrow": "Endpoint Details",
            "title": "GET /products/{sku}",
            "description": "Fetch a single approved partner product by exact SKU.",
            "section_ids": [
                "endpoint-product-sku",
                "endpoint-product-sku-details",
                "endpoint-product-sku-errors",
            ],
        },
        "endpoint-product-barcode": {
            "label": "GET /products/by-barcode/{barcode}",
            "parent": "endpoints",
            "eyebrow": "Endpoint Details",
            "title": "GET /products/by-barcode/{barcode}",
            "description": "Fetch a single approved partner product by primary barcode.",
            "section_ids": [
                "endpoint-product-barcode",
                "endpoint-product-barcode-details",
                "endpoint-product-barcode-errors",
            ],
        },
        "endpoint-brands": {
            "label": "GET /brands",
            "parent": "endpoints",
            "eyebrow": "Endpoint Details",
            "title": "GET /brands",
            "description": "List unique brands available in the partner feed.",
            "section_ids": [
                "endpoint-brands",
                "endpoint-brands-details",
                "endpoint-brands-contract",
            ],
        },
        "endpoint-categories": {
            "label": "GET /categories",
            "parent": "endpoints",
            "eyebrow": "Endpoint Details",
            "title": "GET /categories",
            "description": "List unique categories available in the partner feed.",
            "section_ids": [
                "endpoint-categories",
                "endpoint-categories-details",
                "endpoint-categories-contract",
            ],
        },
        "endpoint-fields": {
            "label": "GET /fields",
            "parent": "endpoints",
            "eyebrow": "Endpoint Details",
            "title": "GET /fields",
            "description": "Return the exact field contract exposed to partners.",
            "section_ids": [
                "endpoint-fields",
                "endpoint-fields-details",
                "endpoint-fields-contract",
            ],
        },
        "endpoint-health": {
            "label": "GET /health",
            "parent": "endpoints",
            "eyebrow": "Endpoint Details",
            "title": "GET /health",
            "description": "Public heartbeat endpoint for monitoring and smoke tests.",
            "section_ids": [
                "endpoint-health",
                "endpoint-health-details",
                "endpoint-health-contract",
            ],
        },
        "fields": {
            "label": "Fields",
            "parent": None,
            "eyebrow": "Approved Contract",
            "title": "Allowed Product Fields",
            "description": "Only the approved external-access fields are exposed to partners.",
            "section_ids": ["payload", "field-definitions", "fields-python"],
        },
        "errors": {
            "label": "Errors",
            "parent": None,
            "eyebrow": "Reliability",
            "title": "Errors and Monitoring",
            "description": "Common status codes and reference links for integration support.",
            "section_ids": ["errors", "error-responses", "errors-python", "reference"],
        },
    }
    current_page = docs_pages.get(page_slug, docs_pages["overview"])
    selected_section_ids = set(current_page["section_ids"])
    current_sections = [section for section in sections if section["id"] in selected_section_ids]
    nav_groups: list[str] = []
    top_level_pages = [(slug, page) for slug, page in docs_pages.items() if page["parent"] is None]
    for slug, page in top_level_pages:
        page_href = docs_root if slug == "overview" else f"{docs_root}/{slug}"
        is_active_group = slug == page_slug or current_page.get("parent") == slug
        active_class = "active" if slug == page_slug else ""
        group_html = (
            f'<div class="nav-group{" active-group" if is_active_group else ""}">'
            f'<a class="{active_class}" href="{escape(page_href)}">{escape(page["label"])}</a>'
        )
        child_links = [
            (child_slug, child_page)
            for child_slug, child_page in docs_pages.items()
            if child_page.get("parent") == slug
        ]
        if child_links and is_active_group:
            rendered_children = "".join(
                f'<a class="subnav-link{" active" if child_slug == page_slug else ""}" '
                f'href="{escape(f"{docs_root}/{child_slug}")}">{escape(child_page["label"])}</a>'
                for child_slug, child_page in child_links
            )
            group_html += f'<div class="subnav-list">{rendered_children}</div>'
        group_html += "</div>"
        nav_groups.append(group_html)
    nav_links = "".join(nav_groups)
    toc_links = "".join(
        f'<a href="#{escape(section["id"])}">{escape(section["title"])}</a>'
        for section in current_sections
    )
    page_sections = "".join(
        (
            f'<section id="{escape(section["id"])}" class="docs-section">'
            f"<h2>{escape(section['title'])}</h2>{section['content']}</section>"
        )
        for section in current_sections
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Product API Docs</title>
  <style>
    :root {{
      --bg: #090d14;
      --panel: #101725;
      --panel-2: #171f31;
      --border: rgba(255,255,255,0.08);
      --text: #f3f7ff;
      --muted: #9aa7be;
      --accent: #3b82f6;
      --accent-soft: rgba(59,130,246,0.14);
      --success: #22c55e;
      --code: #0d1422;
      --shadow: 0 18px 42px rgba(0,0,0,0.28);
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", Inter, system-ui, sans-serif;
      background:
        radial-gradient(circle at top, rgba(59,130,246,0.14), transparent 32%),
        linear-gradient(180deg, #0a1020 0%, var(--bg) 100%);
      color: var(--text);
    }}
    a {{ color: #8ab4ff; text-decoration: none; }}
    a:hover {{ color: #c7dbff; }}
    .shell {{
      display: grid;
      grid-template-columns: 280px minmax(0, 1fr) 240px;
      gap: 28px;
      max-width: 1660px;
      margin: 0 auto;
      padding: 28px 24px 48px;
    }}
    .sidebar, .toc {{
      position: sticky;
      top: 24px;
      align-self: start;
      background: rgba(10, 16, 32, 0.82);
      border: 1px solid var(--border);
      border-radius: 24px;
      backdrop-filter: blur(14px);
      box-shadow: var(--shadow);
      padding: 22px 20px;
      max-height: calc(100vh - 48px);
      overflow: auto;
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 12px;
      margin-bottom: 18px;
      font-weight: 700;
      font-size: 1.08rem;
    }}
    .sidebar h3, .toc h3 {{
      font-size: 0.82rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--muted);
      margin: 0 0 14px;
    }}
    .sidebar nav, .toc nav {{
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .sidebar nav a, .toc nav a {{
      padding: 10px 12px;
      border-radius: 12px;
      color: #d9e4f6;
      transition: background 0.16s ease, color 0.16s ease;
    }}
    .sidebar nav a:hover, .toc nav a:hover, .sidebar nav a.active {{
      background: rgba(255,255,255,0.05);
    }}
    .nav-group {{
      display: block;
      margin-bottom: 6px;
    }}
    .nav-group.active-group {{
      padding-bottom: 6px;
    }}
    .subnav-list {{
      margin-top: 8px;
      margin-left: 18px;
      padding-left: 14px;
      border-left: 1px solid rgba(255,255,255,0.08);
    }}
    .subnav-link {{
      display: block;
      margin: 4px 0 0 0;
      padding: 8px 14px !important;
      color: #aebbd5 !important;
      font-size: 0.92rem;
      border-radius: 12px !important;
      border-left: none;
      background: transparent;
    }}
    .subnav-link:hover {{
      background: rgba(255,255,255,0.04);
    }}
    .subnav-link.active {{
      background: rgba(59,130,246,0.14);
      color: #dce9ff !important;
    }}
    .main {{
      min-width: 0;
    }}
    .hero {{
      padding: 24px 0 18px;
    }}
    .eyebrow {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      color: #a5b7d8;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      font-size: 0.78rem;
      font-weight: 700;
      margin-bottom: 18px;
    }}
    .hero h1 {{
      margin: 0;
      font-size: clamp(2.5rem, 4vw, 4rem);
      line-height: 1.02;
      letter-spacing: -0.03em;
    }}
    .hero p {{
      margin: 18px 0 0;
      color: var(--muted);
      font-size: 1.08rem;
      max-width: 820px;
      line-height: 1.7;
    }}
    .hero-actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin-top: 24px;
    }}
    .hero-actions a {{
      border-radius: 999px;
      padding: 12px 18px;
      font-weight: 600;
      border: 1px solid var(--border);
    }}
    .hero-actions a.primary {{
      background: linear-gradient(135deg, #2563eb, #1d4ed8);
      border-color: rgba(59,130,246,0.5);
      color: white;
    }}
    .docs-section {{
      background: linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01));
      border: 1px solid var(--border);
      border-radius: 28px;
      padding: 28px 30px;
      margin-top: 22px;
      box-shadow: var(--shadow);
    }}
    .docs-section h2 {{
      margin: 0 0 18px;
      font-size: 1.6rem;
      letter-spacing: -0.02em;
    }}
    .docs-section p, .docs-section li {{
      color: #d3def2;
      line-height: 1.75;
    }}
    .callout {{
      margin-top: 18px;
      padding: 16px 18px;
      border-radius: 18px;
      background: var(--accent-soft);
      border: 1px solid rgba(59,130,246,0.22);
      color: #d7e7ff;
    }}
    pre {{
      margin: 18px 0 0;
      padding: 18px 20px;
      border-radius: 18px;
      background: var(--code);
      border: 1px solid rgba(255,255,255,0.06);
      overflow: auto;
      color: #edf4ff;
      line-height: 1.6;
      font-size: 0.95rem;
    }}
    code {{
      font-family: "Cascadia Code", "Consolas", monospace;
    }}
    .endpoint-card {{
      display: flex;
      align-items: center;
      gap: 16px;
      padding: 18px 20px;
      margin-top: 14px;
      background: rgba(255,255,255,0.02);
      border: 1px solid var(--border);
      border-radius: 18px;
    }}
    .endpoint-method {{
      min-width: 64px;
      padding: 8px 12px;
      border-radius: 999px;
      text-align: center;
      font-weight: 700;
      letter-spacing: 0.04em;
      color: white;
    }}
    .endpoint-method.get {{
      background: linear-gradient(135deg, #0ea5e9, #2563eb);
    }}
    .endpoint-path {{
      font-size: 1.06rem;
      font-weight: 700;
    }}
    .endpoint-desc {{
      color: var(--muted);
      margin-top: 4px;
    }}
    .params-table {{
      width: 100%;
      border-collapse: collapse;
      margin-top: 14px;
      overflow: hidden;
      border-radius: 18px;
      border: 1px solid var(--border);
    }}
    .params-table th, .params-table td {{
      text-align: left;
      padding: 14px 16px;
      border-bottom: 1px solid var(--border);
    }}
    .params-table th {{
      background: rgba(255,255,255,0.04);
      color: #edf4ff;
    }}
    .params-table td {{
      color: #d3def2;
      background: rgba(255,255,255,0.015);
    }}
    .field-list {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 10px 16px;
      padding-left: 20px;
    }}
    .primary-link {{
      display: inline-flex;
      align-items: center;
      gap: 10px;
      font-weight: 700;
      color: #9dc0ff;
    }}
    .meta-card {{
      border-radius: 18px;
      border: 1px solid var(--border);
      background: rgba(255,255,255,0.025);
      padding: 18px;
      margin-top: 18px;
    }}
    .meta-card strong {{
      display: block;
      font-size: 0.8rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--muted);
      margin-bottom: 10px;
    }}
    @media (max-width: 1280px) {{
      .shell {{
        grid-template-columns: 240px minmax(0, 1fr);
      }}
      .toc {{
        display: none;
      }}
    }}
    @media (max-width: 980px) {{
      .shell {{
        grid-template-columns: 1fr;
      }}
      .sidebar, .toc {{
        position: static;
        max-height: none;
      }}
      .hero h1 {{
        font-size: 2.5rem;
      }}
    }}
  </style>
</head>
<body>
  <div class="shell">
    <aside class="sidebar">
      <div class="brand">
        <div>Product API</div>
      </div>
      <h3>Documentation</h3>
      <nav>{nav_links}</nav>
      <div class="meta-card">
        <strong>Reference</strong>
        <a href="{escape(reference_url)}" target="_blank" rel="noopener noreferrer">Open API Reference</a>
      </div>
    </aside>

    <main class="main">
      <section class="hero">
        <div class="eyebrow">{escape(current_page["eyebrow"])}</div>
        <h1>{escape(current_page["title"])}</h1>
        <p>{escape(current_page["description"])}</p>
        <div class="hero-actions">
          <a class="primary" href="{escape(reference_url)}" target="_blank" rel="noopener noreferrer">Open API Reference</a>
        </div>
      </section>
      {page_sections}
    </main>

    <aside class="toc">
      <h3>On This Page</h3>
      <nav>{toc_links}</nav>
    </aside>
  </div>
</body>
</html>"""
