# Week 5 Weekly Assessment — Company LLM Chat Service

A learning/demo implementation of a secured company chat backend with Gemini as the active provider, optional OpenAI and Anthropic adapters, SSE streaming, token estimates, retries, concurrency helpers, tool execution, conversation memory, SQLite persistence and automated tests.

## Important provider-key note
You currently have a Gemini API key. The project uses Gemini for live chat. OpenAI and Anthropic adapters are included to meet the assessment's SDK-integration learning requirement, but their live calls require their own provider keys. Do not share your Gemini key with a client or commit it to GitHub. Put it only in the local `.env` file.

## Architecture
Browser frontend -> FastAPI routes -> API-key dependency -> LLM service -> Gemini SDK. SQLite stores sessions, messages and usage logs. `tools.py` provides provider-neutral function tools; `memory.py` builds a bounded conversation context; `token_utils.py` estimates token use with tiktoken.

## Windows setup
1. Install Python 3.11 or newer.
2. Extract this ZIP and open the folder in VS Code.
3. Run `setup_windows.bat`.
4. Open `.env`; set `GEMINI_API_KEY` and replace `API_KEYS` with a long private key.
5. Terminal 1: run `run_backend.bat`.
6. Terminal 2: run `run_frontend.bat`.
7. Open `http://127.0.0.1:5500`.
8. Enter the same `API_KEYS` value in Connection Settings and click Connect.
9. Create a session and send a message.

## API endpoints
| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Public health check |
| POST | `/sessions` | Create an authenticated session |
| GET | `/sessions/{id}/messages` | Retrieve session history |
| DELETE | `/sessions/{id}` | Delete a session |
| POST | `/sessions/{id}/chat` | Send a message and receive JSON response |
| POST | `/chat/stream` | Server-Sent Events stream |
| GET | `/usage` | Today's token and estimated cost report |

Protected routes require `x-api-key`.

## Run tests
```powershell
.venv\Scripts\activate
pytest -v --cov=app --cov-report=term-missing
```
The tests mock the LLM, so they do not consume provider credits. Record the actual result after running locally; do not claim a coverage percentage until the command reports it.

## Assessment mapping
- Task 1: `providers.py`, `token_utils.py`, `costs.py`, `/chat/stream`, `/usage`.
- Task 2: retry decorator in `providers.py`, `benchmark_concurrency()` with a semaphore, retry tests.
- Task 3: `tools.py`, `memory.py`, `token_utils.py`, tool/memory tests.
- Task 4: `main.py`, `security.py`, `store.py`, Pydantic schemas and API tests.

## Retry explanation (4 lines)
Exponential backoff increases the delay after each retry, reducing pressure on an overloaded service.
This implementation retries rate-limit (429) and server (5xx) errors only.
Authentication and other client errors are not retried because repeating them will not fix the request.
Jitter adds a random delay to prevent many clients retrying at the same instant; add jitter for production.

## Tool loop explanation
The reusable tool loop accepts model-generated tool calls, runs independent calls concurrently, and returns results with their original `tool_call_id`. Tool errors are returned as structured results so a model can recover. This project demonstrates the generic loop; connect `run_tool_loop` to provider-native function-calling responses before presenting it as a fully integrated autonomous agent.

## Conversation memory
The conversation class stores role/content messages, maintains a summary and trims older history to a token budget. The supplied summariser is deterministic and extractive so it works without a second provider call. A production summariser should use an LLM and retain validated key facts.

## Cost and token caveats
`tiktoken` provides a useful token estimate but is not the authoritative tokenizer for Gemini or Claude. Gemini usage metadata is used when returned; fallback counts are estimates. The sample cost rates in `.env.example` are illustrative; update them using the selected model's current provider pricing. Provider billing is authoritative.

## Production-readiness limitations
This is a well-structured assessment/demo baseline, not a deploy-ready multi-tenant service. Before real client deployment: use PostgreSQL migrations, durable shared rate limiting (Redis/database), proper per-user key provisioning and rotation, HTTPS, secrets manager, provider-specific token accounting, structured audit policy, request timeouts, streaming cancellation, and load/security testing. The demo API key must be replaced.

## Git workflow
```powershell
git init
git checkout -b feature/week5-llm-assessment
git add .
git commit -m "Build secured LLM chat assessment"
git remote add origin YOUR_REPOSITORY_URL
git push -u origin feature/week5-llm-assessment
```
Open a Pull Request, review the changes, run CI and merge only after approval. Never add `.env`.

## 5-minute demo
1. Show architecture and `.env.example` (do not show real secrets).
2. Create a session and send a Gemini prompt.
3. Show the stored conversation history.
4. Show SSE endpoint with `curl -N` or browser network tab.
5. Demonstrate 401, 403 and 404 responses.
6. Run tests and explain mocked provider calls.
7. Show tool execution, memory summary and usage endpoint.
8. Explain retry rules and the difference between estimates and provider billing.
