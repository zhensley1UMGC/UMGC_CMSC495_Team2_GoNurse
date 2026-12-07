# GoNurse release candidate: local setup

This artifact is a **release candidate**, not a deployment or production
software. Use synthetic data only. Do not use patient records, real employee
information, or other sensitive data, and do not expose the app to a network.
Demo identities are not real authentication. The source commit and workflow
run are recorded in `RELEASE_INFO.txt`.

The archive contains a prebuilt frontend, backend source, and dependency
lockfiles. Install Python 3.12, Node.js 24 and npm, and PostgreSQL with `psql`.
Create a dedicated local PostgreSQL login named `gonurse_app` with a private
password, and an empty database named `gonurse_app` owned by that login. Never
use an existing hospital or customer database. The backend creates its other
tables and synthetic sample listings. The connection URL uses the
`postgresql+psycopg://` scheme. Keep credentials private and percent-encode
special characters in the URL.

Before starting the backend, initialize the profile and opportunity options
catalog. From the extracted artifact, connect as a local PostgreSQL
administrator (adjust host and administrator name if needed):

```shell
psql -h 127.0.0.1 -U postgres -d gonurse_app -v ON_ERROR_STOP=1 -f backend/profile-options.sql
```

The script explicitly connects to `gonurse_app`, creates the options table if
needed, and grants the `gonurse_app` login read access. It can be rerun to
refresh the synthetic catalog; it updates matching catalog entries.

Run the following from the extracted artifact. Keep both terminals open.

## Windows PowerShell

In the first terminal:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
$env:DATABASE_URL = Read-Host 'Local PostgreSQL URL (postgresql+psycopg://...)'
```

Configure the embedding provider before starting the backend if you want to
use hybrid recommendations:

```powershell
$env:GONURSE_EMBEDDING_BASE_URL = 'https://api.openai.com/v1'
$env:GONURSE_EMBEDDING_MODEL = 'text-embedding-3-small'
$env:GONURSE_EMBEDDING_API_KEY = Read-Host 'Embedding API key'
```

Then start the backend:

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`Read-Host` displays the values as you type, including passwords and API keys.
Protect the terminal and do not share screenshots or logs containing secrets.

In a second terminal, starting from the extracted artifact:

```powershell
cd frontend
npm ci
npm exec -- vite preview --host 127.0.0.1 --port 5173 --strictPort
```

## macOS or Linux

In the first terminal:

```sh
cd backend
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
printf 'Local PostgreSQL URL (postgresql+psycopg://...): '
IFS= read -r DATABASE_URL
export DATABASE_URL
```

Configure the embedding provider before starting the backend if you want to
use hybrid recommendations:

```sh
export GONURSE_EMBEDDING_BASE_URL="https://api.openai.com/v1"
export GONURSE_EMBEDDING_MODEL="text-embedding-3-small"
printf 'Embedding API key: '
IFS= read -r -s GONURSE_EMBEDDING_API_KEY
printf '\n'
export GONURSE_EMBEDDING_API_KEY
```

Then start the backend:

```sh
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The PostgreSQL URL is visible while typed. The embedding API key is entered
without terminal echo. Protect the terminal and do not share screenshots or
logs containing secrets.

In a second terminal, starting from the extracted artifact:

```sh
cd frontend
npm ci
npm exec -- vite preview --host 127.0.0.1 --port 5173 --strictPort
```

Open `http://127.0.0.1:5173/`. Preview serves the packaged build and
forwards `/api` requests to the local backend. No frontend rebuild is needed.
Stop each server with Ctrl+C.

## Hybrid recommendation embedding provider

The hybrid recommendation service combines deterministic matching with
semantic similarity. Deterministic eligibility rules are applied first.
Eligible profile and opportunity text is then sent to the configured
embedding provider to calculate semantic similarity.

Hybrid recommendations require an embedding provider configuration when
eligible opportunities are available. The provider settings are separate
from Career Navigator's AI chat settings.

The provider reads these environment variables from the backend process:

| Variable | Purpose |
|---|---|
| `GONURSE_EMBEDDING_BASE_URL` | OpenAI-compatible embeddings API base URL. Defaults to `https://api.openai.com/v1`. |
| `GONURSE_EMBEDDING_MODEL` | Required embedding model name. |
| `GONURSE_EMBEDDING_API_KEY` | Required provider API key. |
| `GONURSE_EMBEDDING_TIMEOUT_SECONDS` | Optional request timeout in seconds. Defaults to `20`. |

The example setup uses the OpenAI-compatible API and the `text-embedding-3-small`
model. Provider availability, model access, and API charges depend on the
provider account. A compatible alternative may be used by setting its base
URL, model name, and API key.

The embedding provider sends profile skills, interests, and availability, as
well as opportunity title, description, category, required skills, interests,
and availability, to the configured service. Use synthetic demonstration data
only. Do not send patient records, real employee information, credentials,
or other sensitive information. Provider-side data handling and retention are
outside the application's control.

If the embedding configuration is missing or invalid, recommendation requests
that need embeddings cannot complete. A provider configuration error is
reported by the API as HTTP 503; an upstream provider failure is reported as
HTTP 502. Configure the provider in the backend process environment and restart
the backend after changing settings.

## Career Navigator AI provider

Career Navigator's AI provider is optional for other prototype features.
It uses separate settings from the recommendation embedding provider.

To use it, set `GONURSE_AI_MODEL` and, for a remote provider,
`GONURSE_AI_API_KEY` privately in the backend process environment before
starting the backend. `GONURSE_AI_BASE_URL` can select an OpenAI-compatible
provider. Provider calls transmit synthetic demo context and may incur
charges; provider-side retention is outside the app's control.

No environment file or credentials are included in this artifact.