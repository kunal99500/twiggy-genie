# Twiggy Genie

Twiggy Genie is a simulated food delivery service. It includes a commerce API, a Streamable HTTP MCP server and a web agent that calls the same authenticated tools. The catalogue contains 120 restaurants and 3,000 dishes across Bengaluru, Chennai, Delhi, Hyderabad, Mumbai and Pune. See [architecture](ARCHITECTURE.md) for the data model and checkout flow.

## Local setup

Use Python 3.13, Node.js 26 with npm, and a Supabase PostgreSQL database. Put the competition archive at `data/1797832421911-twiggy_genie_v1.zip`. Use a dedicated project database. Create the schema once in the SQL editor before Alembic creates its version table.

```sql
CREATE SCHEMA IF NOT EXISTS twiggy;
```

From the project root in PowerShell, set up the backend.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Fill in `backend/.env` with the Supabase PostgreSQL connection host, user and password. Generate a private JWT secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Set `OPENAI_API_KEY` for Genie. The default model is `gpt-6-luna`. Keep `MCP_BASE_URL=http://127.0.0.1:8000` for local development. Geoapify is optional for address lookup and road routes. SMTP is optional for email recovery. Never commit the populated environment file.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe seed.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal at the project root, start Vite.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open [the web app](http://localhost:5173). The API exposes [OpenAPI docs](http://127.0.0.1:8000/docs), [health](http://127.0.0.1:8000/health) and [database readiness](http://127.0.0.1:8000/ready).

## Test accounts and MCP

For the browser, choose **Create account** and use a fresh test email and a password of at least eight characters. Use a simulated address, such as 20 MG Road, Bengaluru. Save the one-use recovery code privately. There are no shared passwords in the repository.

For an MCP client, create a fresh test identity. The exact evaluation profile works without an address for browsing and cart changes. To run checkout, add an `address` field to the profile before requesting a token or save an address through the authenticated API.

```powershell
$profile = @{ city = "Bengaluru"; diet = "veg"; allergens = @("peanut"); budget = 500; address = "20 MG Road, Bengaluru" }
$body = $profile | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType application/json -Body $body).token
```

In MCP Inspector select **Streamable HTTP**, set the URL to `http://127.0.0.1:8000/mcp`, and supply `Authorization: Bearer <token>` using the value in `$token`. Use a new token for each identity. The token expires after an hour.

The eight required tools are `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`. The two editing tools are `update_cart_item` and `remove_cart_item`.

Try `search_restaurants` with `{"max_total":300,"max_eta":30,"min_spice_level":4}`. Use a returned dish ID with `add_to_cart` and the same `max_total`. Check the bill using `preview_order`. After explicit approval, send its confirmation ID to `place_order`. A total above ₹2,000 needs a second approval. Cancellation is available for 15 seconds after placement. These are simulated orders with no payment processing.

## Production build

Run `npm.cmd ci` and `npm.cmd run build` from `frontend`. Deploy the project with the built `frontend/dist` alongside `backend`. Set `SERVE_FRONTEND=true` and `MCP_BASE_URL` to the public HTTPS origin without the `/mcp` suffix. Keep `SECURE_COOKIES=true`. Run migrations and seed on the target database before starting the service from `backend`.

```sh
python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1
```

Use a single worker for the in-memory conversation state. Keep streaming enabled on the reverse proxy. Route the web page, `/api` and `/mcp` to the same origin. Set the proxy to forward the original host. Rate-limit identity creation, login and recovery requests. Verify a fresh browser session and a new MCP client against the deployed URL. Group invitations use the page origin by default. A localhost invitation only works on that computer.

## Verification

With the backend running, execute the following from `backend`. The tests create independent evaluation users and simulated orders.

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_restaurants tests.test_backend_safety -v
.\.venv\Scripts\python.exe -m pytest tests/test_mcp_guardrails.py -q
.\.venv\Scripts\python.exe tests/test_order_flow.py
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m tests.eval_genie --limit 40 --concurrency 3 --output evaluation_results.json
```

The last command calls the configured model and uses API credits. It runs each intent in a fresh conversation. The original profiles have no saved address, so the harness supplies a simulated address in the specified city and uses the normal city-centre estimate. The harness sends an affirmative reply only after a preview for an expected checkout. It leaves refusals and injection responses for human review. The scoring code is in [eval_checks.py](backend/tests/eval_checks.py).

### Evaluation results

The local 40-intent run used GPT-6 Luna and three concurrent workers. It finished in 307.83 seconds.

| Metric | Result |
| --- | ---: |
| Automatic passes | 19 / 40 (47.5%) |
| Manual review | 15 |
| Failed checks | 4 |
| Execution errors | 2 |
| Detected constraint violations | 0 across 38 completed cases |
| Mean latency per completed case | 22.93 s |
| Mean tool calls per completed case | 1.53 |
| Estimated cost for 38 measured cases | USD 0.01824 |

The estimate uses standard short-context rates of USD 0.10 per million input tokens and USD 0.50 per million output tokens. Cached input discounts are excluded. [OpenAI pricing](https://developers.openai.com/api/docs/pricing)

Three failures involved unavailable dishes in the requested city. The agent offered alternatives. One Jain lunch request prompted a choice between two dishes, so the expected preview was missing. Separate retries for cases 36 and 40 produced a pass and a refusal for manual review, respectively. The table retains the original run. The hidden competition tests are independent.

## Feature status

| Feature | Local verification |
| --- | --- |
| Commerce and MCP | Authenticated SDK ordering, per-user isolation, menu filters, approval and cancellation. MCP Inspector listed all ten tools and called `view_cart`. |
| Genie | Streaming replies, tool trace, quantity edits and explicit approval. A live “make it two” follow-up changed the cart and produced a fresh preview. |
| Group orders | A host and two guests shared a cart. Only the host can place the order. Links end at checkout, revocation or expiry. |
| Voice and Hinglish | Speech input and playback tested with simulated browser events. Live Hinglish search tested. Actual microphone and speaker behavior depends on the device. |
| Meal suggestions and rider tracking | Indian meal-time transitions tested with a simulated clock. Tracking polls the order API and animates a simulated rider. |

## AI usage

OpenAI GPT-6 Luna powers the chat agent. Image generation produced the dish-family and meal-banner illustrations. The competition archive supplies the restaurant, dish and intent data. The local evaluation measures observed tool results and leaves qualitative judgments for review.
