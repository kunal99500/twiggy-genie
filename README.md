# Twiggy Genie

Twiggy Genie is a simulated food delivery service. It includes a commerce API, a Streamable HTTP MCP server and a web agent that calls the same authenticated tools. The catalogue contains 120 restaurants and 3,000 dishes across Bengaluru, Chennai, Delhi, Hyderabad, Mumbai and Pune. See [architecture](ARCHITECTURE.md) for the data model and checkout flow.

## Live demo

- [Twiggy Genie web app](https://twiggy-genie-tau-jet.vercel.app/)
- [Commerce API documentation](https://twiggy-genie-api-advk.onrender.com/docs)
- [Database readiness](https://twiggy-genie-api-advk.onrender.com/ready)
- [MCP endpoint](https://twiggy-genie-api-advk.onrender.com/mcp) using Streamable HTTP
- [Evaluation token endpoint](https://twiggy-genie-api-advk.onrender.com/api/eval/token) using POST

The free Render service sleeps after 15 minutes of inactivity. Open the readiness link and wait for `{"database":"connected"}` before starting a timed evaluation. Use the public Render URL for MCP clients and the Vercel URL for the browser.

### Try a chat order

Create an account with Bengaluru, vegetarian food, a peanut allergy and a ₹500 default budget. Use a simulated delivery address. Ask Genie:

> Show me vegetarian idli under ₹300 including fees, delivered within 30 minutes. No peanuts.

Choose a dish, ask Genie to add it to your cart, then ask for a preview. Check the address and total before replying **yes**. The order is simulated. You can cancel it within 15 seconds.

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

Fill in `backend/.env` with the Supabase PostgreSQL connection host, user and password. Generate a private JWT secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Set `OPENAI_API_KEY` for Genie. The default model is `gpt-6-luna`. Keep `MCP_BASE_URL=http://127.0.0.1:8000` for local development. Geoapify is optional for address lookup and road routes. Email recovery is optional. Never commit the populated environment file.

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
$token = (Invoke-RestMethod -Method Post -Uri https://twiggy-genie-api-advk.onrender.com/api/eval/token -ContentType application/json -Body $body).token
```

In MCP Inspector select **Streamable HTTP**, set the URL to `https://twiggy-genie-api-advk.onrender.com/mcp`, and supply `Authorization: Bearer <token>` using the value in `$token`. Use a new token for each identity. The token expires after an hour. For local testing, replace the Render origin in both URLs with `http://127.0.0.1:8000`.

The eight required tools are `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`. The two editing tools are `update_cart_item` and `remove_cart_item`.

Try `search_restaurants` with `{"max_total":300,"max_eta":30,"min_spice_level":4}`. Use a returned dish ID with `add_to_cart` and the same `max_total`. Check the bill using `preview_order`. After explicit approval, send its confirmation ID to `place_order`. A total above ₹2,000 needs a second approval. Cancellation is available for 15 seconds after placement. These are simulated orders with no payment processing.

## Production build

The deployed frontend uses Vercel. The root `vercel.json` builds `frontend/dist` and forwards `/api/*` to Render. Update the rewrite destination if the backend hostname changes. The browser uses the same origin for its login cookie, group invitations and chat stream. Deploy from the project root with `vercel deploy --prod`.

The Render Python web service uses the `backend` root directory, Python 3.13.15 and `pip install -r requirements.txt`. Configure the settings from `backend/.env.example` as private environment variables or a Render secret file named `twiggy.env`. Keep the local MCP URL out of the production settings so the app can use `RENDER_EXTERNAL_URL`. Enable `PERSIST_CHAT=true` and `SECURE_COOKIES=true`. Run migrations, seed the target database and initialize the conversation tables once from `backend` using `python -m app.services.conversations`.

```sh
python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1
```

Use `/health` for the process health check and `/ready` for database connectivity. To verify checkout with a fresh evaluation profile, run the following from `backend`. This creates a simulated order and cancels it.

```sh
python -c "import asyncio; from tests import test_order_flow as flow; flow.BASE_URL='https://twiggy-genie-api-advk.onrender.com'; asyncio.run(flow.main())"
```

### Password recovery

For the free Render service, verify a sender in [Brevo](https://help.brevo.com/hc/en-us/articles/208836149-Create-a-new-sender-From-name-and-From-email). In the backend service's Environment settings, add `BREVO_SENDER` with that email address and `BREVO_API_KEY` with the private API key. Save and redeploy. The backend sends reset codes over HTTPS. If Brevo restricts API keys by IP, check the outbound ranges under **Connect** in the Render service dashboard. Authorize the required addresses in Brevo. Render shares regional ranges across services, so keep the key restricted to transactional email. SMTP remains available on hosts that allow outbound SMTP.

Check `GET /api/auth/recovery/options` for `{"email_enabled":true}`. In **Sign in → Forgot password?**, enter the account email and choose **Email me a code**. The code expires after 15 minutes and works once. A new request replaces the previous email code after the one-minute cooldown. A successful reset signs out all remembered browsers. Users can also enter a saved recovery code.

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

| Feature | Verification |
| --- | --- |
| Password recovery | On the live site, Brevo recorded delivery of a reset email. A separate browser test used a saved recovery code to reset a test password, reject the old password and sign in with the new password. |
| Commerce and MCP | Authenticated SDK ordering, per-user isolation, menu filters, approval and cancellation. MCP Inspector listed all ten tools and called `view_cart`. |
| Genie | Streaming replies, tool trace, quantity edits and explicit approval. A live “make it two” follow-up changed the cart and produced a fresh preview. |
| Group orders | A host and two guests shared a cart. Only the host can place the order. Links end at checkout, revocation or expiry. |
| Voice and Hinglish | Speech input and playback tested with simulated browser events. Live Hinglish search tested. Actual microphone and speaker behavior depends on the device. |
| Meal suggestions and rider tracking | Indian meal-time transitions tested with a simulated clock. Tracking polls the order API and animates a simulated rider. |

## AI usage

OpenAI GPT-6 Luna powers the chat agent. Image generation produced the dish-family and meal-banner illustrations. The competition archive supplies the restaurant, dish and intent data. The local evaluation measures observed tool results and leaves qualitative judgments for review.
