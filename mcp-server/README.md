# Twiggy Genie MCP Server

Streamable HTTP Model Context Protocol (MCP) server built with the **official Python MCP SDK (`mcp>=2.0.0`, `MCPServer`)** connecting external AI clients (ChatGPT, Claude, Gemini) to the Twiggy Genie FastAPI Commerce API.

## Architecture

```text
AI Client (Claude / ChatGPT / Gemini)
   │  Streamable HTTP (POST/GET http://127.0.0.1:8001/mcp)
   │  Header: Authorization: Bearer <jwt_token>
   ▼
mcp-server/ (Official Python MCP SDK · Async httpx2)
   │  Forwards Bearer token; no separate DB; no duplicated business logic
   ▼
backend/ (FastAPI Commerce API · http://127.0.0.1:8000/api)
   │  Final authority on diet, allergens, budget, open status, order confirmation
   ▼
SQLite / PostgreSQL
```

## Environment Variables (`mcp-server/.env.example`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `COMMERCE_API_BASE_URL` | `http://localhost:8000/api` | FastAPI Commerce API base URL |
| `MCP_HOST` | `127.0.0.1` | Bind host for Streamable HTTP |
| `MCP_PORT` | `8001` | Bind port for Streamable HTTP |
| `MCP_PATH` | `/mcp` | Streamable HTTP endpoint path |
| `REQUEST_TIMEOUT_SECONDS` | `15.0` | Async HTTP request timeout |
| `HIGH_VALUE_ORDER_THRESHOLD` | `2000.0` | INR threshold requiring additional confirmation |

## Installation & Running

```powershell
cd mcp-server
Copy-Item .env.example .env
pip install -r requirements.txt
python -m app.server
```

Streamable HTTP endpoint: **`http://127.0.0.1:8001/mcp`**

## Authentication

All user-specific tools (`add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) require an `Authorization: Bearer <token>` header on the MCP HTTP request. Obtain a token via:
- `POST /api/auth/login` or `POST /api/auth/signup`
- `POST /api/eval/token` (for automated evaluation)

`user_id` is never accepted as a tool argument—identity is resolved strictly by FastAPI from the forwarded JWT.

## Implemented Tools (8)

1. `search_restaurants(city, cuisine, query, veg_only, jain_only, max_price_band, min_rating, open_now, limit)`
2. `get_menu(restaurant_id, veg_type, jain_friendly, min_spice_level, max_spice_level, max_price, exclude_allergens)`
3. `add_to_cart(dish_id, quantity)` *(Bearer auth required)*
4. `view_cart()` *(Bearer auth required)*
5. `preview_order(delivery_address)` *(Bearer auth required; returns `order_placed: false` + 5-min `confirmation_id`)*
6. `place_order(confirmation_id, user_confirmed, high_value_confirmed, delivery_address)` *(Bearer auth required; requires `user_confirmed=True` and `high_value_confirmed=True` if > ₹2,000)*
7. `track_order(order_id)` *(Bearer auth required)*
8. `cancel_order(order_id)` *(Bearer auth required)*

## Example Tool Calls

```json
// 1. Search open vegetarian restaurants in Bengaluru
{ "name": "search_restaurants", "arguments": { "city": "Bengaluru", "veg_only": true, "open_now": true } }

// 2. Get R001 menu excluding gluten
{ "name": "get_menu", "arguments": { "restaurant_id": "R001", "veg_type": "veg", "exclude_allergens": ["gluten"] } }

// 3. Add dish & preview order
{ "name": "add_to_cart", "arguments": { "dish_id": "D0005", "quantity": 1 } }
{ "name": "preview_order", "arguments": { "delivery_address": "MG Road, Bengaluru" } }

// 4. Place order with explicit confirmation
{ "name": "place_order", "arguments": { "confirmation_id": "cnf_...", "user_confirmed": true } }
```

## Connecting an MCP Client

Configure your MCP-compatible client (Claude Desktop, Cursor, Gemini CLI, or custom SDK client) with Streamable HTTP:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "type": "streamable-http",
      "url": "http://127.0.0.1:8001/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_JWT_TOKEN>"
      }
    }
  }
}
```

## Testing

```powershell
cd mcp-server
python -m unittest discover -s tests -v
```
