# Twiggy Genie architecture

## Request paths

```mermaid
flowchart LR
    UI["React web app"] -->|"JWT + SSE"| Chat["POST /api/genie/chat"]
    UI -->|"JWT"| REST["FastAPI commerce and account routes"]
    Chat --> Graph["LangGraph conversation"]
    Graph -->|"Tool selection"| Model["OpenAI chat model"]
    Graph -->|"Streamable HTTP + user JWT"| MCP["FastMCP /mcp"]
    Client["External MCP client"] -->|"Streamable HTTP + user JWT"| MCP
    MCP --> Services["Commerce services"]
    REST --> Services
    Services --> DB[("PostgreSQL / twiggy")]
    REST -->|"Committed changes"| Channels["Group refresh events"]
    Channels --> UI
    UI -->|"Order tracking polling"| REST
```

The web client sends the current bearer token to FastAPI. Genie forwards that token to the same MCP endpoint as an external client. Tool definitions may be cached for five minutes. Each turn gets a new authenticated session. The server resolves the caller from the verified token, never from a tool argument.

The browser receives conversation IDs, tool calls, results, text and a final approval state through server-sent events. The local server keeps LangGraph state in memory. On Render, the agent uses PostgreSQL checkpoints in the separate `twiggy_chat` schema so follow-up turns can survive a service restart. Each thread is scoped to a user and conversation pair. A process-local lock serializes turns for that pair on the single worker. Cart and order records persist in Postgres.

## Data model

```mermaid
erDiagram
    USERS ||--|| USER_PROFILES : has
    USERS ||--o{ BROWSER_SESSIONS : remembers
    USERS ||--o{ SAVED_ADDRESSES : saves
    USERS ||--o| CARTS : owns
    CARTS ||--o{ CART_ITEMS : contains
    USERS |o--o{ CART_ITEMS : contributes
    USERS ||--o{ GROUP_ORDERS : hosts
    RESTAURANTS ||--o{ DISHES : serves
    DISHES ||--o{ CART_ITEMS : identifies
    USERS ||--o{ ORDER_CONFIRMATIONS : receives
    CARTS ||--o{ ORDER_CONFIRMATIONS : previews
    USERS ||--o{ ORDERS : places
    ORDER_CONFIRMATIONS ||--o| ORDERS : authorizes
    ORDERS ||--o{ ORDER_ITEMS : snapshots
    DISHES ||--o{ ORDER_ITEMS : identifies
```

The catalogue retains source IDs. A cart has one owner and a monotonically increasing version. The optional guest reference keeps identical contributions separate. Shared cart responses expose anonymous guest labels. The host can remove any line. Order items preserve names, quantities, prices and customization. The order stores the address, coordinates and bill at placement.

## Checkout and safeguards

1. Search restricts results to open restaurants in the profile city. Saved diet and allergens apply before ranking. Request exclusions can narrow the result set. Restaurant descriptions are absent from response schemas.
2. Cart mutations lock the owner's user row. The server rechecks each new dish and calculates the entire bill before committing. Explicit spending limits reject the transaction if the total exceeds the requested amount. The default budget is a preference. Group contributions have no default spending cap.
3. Preview requires a delivery address and revalidates the cart. It creates a five-minute confirmation tied to the user, cart version, total and a fingerprint of the items, address, coordinates, dietary profile and ETA.
4. The model can request a preview. Only the approval branch can call `place_order`, and it needs a pending confirmation and an explicit affirmative user message. The MCP service checks ownership, expiry, replay and the current fingerprint independently. Above ₹2,000 the first attempt records the extra approval challenge. The next confirmed request can place the order.
5. One transaction saves the order, consumes the confirmation, closes open group links and empties the cart. The 15-second cancellation period starts at placement. Tracking advances through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED. Cancellation is terminal.

## Delivery and pricing

Search uses preparation minutes plus projected travel at 20 km/h. Road distance is estimated as 1.3 times great-circle distance. A cart with several restaurants visits pickups in restaurant-ID order and uses the longest preparation time. With no map pin the quote uses the city centre. The tracking map requests a Geoapify route and can fall back to a dashed direct path. The rider and delivery clock are simulated, at two seconds per delivery minute.

The bill adds ₹5 platform fee and 5% GST on food, rounded to the nearest rupee. Delivery adds ₹30 below ₹150 and ₹10 per kilometre beyond 7 km, rounded up to a whole rupee. Both charges can apply.

## Account and group access

Passwords use Argon2. Access tokens expire after one hour. Remembered browsers use a 30-day HttpOnly cookie backed by a hashed secret in PostgreSQL. A password reset invalidates prior tokens and remembered sessions. Recovery codes are single-use. Email recovery uses Brevo over HTTPS or SMTP. The server stores only a hash of the 15-minute email code and returns the same message for known and unknown addresses.

An invitation expires after two hours or ends at host checkout or revocation. Guests authenticate and join from the same city. Both profiles are checked before contributions. Group events signal a refresh only after commit. Each snapshot rechecks membership and expiry. In-process signals have a periodic refresh fallback. Only the host's identity can spend a confirmation for that cart.

## Operational boundaries

The evaluation endpoint creates fresh test identities on request. Apply rate limits at the public gateway and keep demo data separate from production accounts. The browser uses a same-origin API. Vercel serves the production frontend and proxies `/api` to Render. MCP clients connect to Render directly. The optional local static build is served by FastAPI. A public deployment needs HTTPS and an externally reachable MCP origin. Native voice features depend on browser support and permissions.
