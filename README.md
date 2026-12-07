# GoNurse

GoNurse is a nurse-facing workforce development project that helps nurses
discover internal opportunities aligned with their skills, interests, and
availability. It is not a patient-care system and does not make employment
decisions.

## Project goals

- Let nurses manage their profiles and opt in to recommendations.
- Help nurses explore opportunities and understand why matches are suggested.
- Provide Career Navigator guidance and a nurse-initiated path to human support.
- Let administrators manage opportunities and respond to support requests.

## Design overview

The proposed architecture uses a React web interface, a FastAPI application,
and PostgreSQL storage. Application services manage profiles, opportunities,
recommendations, feedback, and support. The Recommendation Service supplies
approved profile and opportunity data to the Recommendation Engine, which
filters and ranks matches. Career Navigator uses existing services rather than
independently ranking opportunities.

![GoNurse architecture showing the React client, FastAPI services, and PostgreSQL](docs/architecture.svg)

[Editable architecture diagram](docs/architecture.drawio)

The design identifies auditing and logging as cross-cutting concerns. An
external database integration boundary and a 10,000-concurrent-user planning
target are part of the design, not verified capabilities of the prototype.
Embeddings, pgvector similarity search, and LangGraph are possible future
extensions rather than initial requirements.

## Current prototype

The [local prototype](Prototype/README.md) demonstrates profiles, opportunity
discovery, recommendation feedback, Career Navigator, and support requests
using synthetic data. It includes a React interface, FastAPI endpoints, and
PostgreSQL storage. The interface displays one section at a time, using tabs
on wider screens and a section selector on narrow screens.

**Important limitations:**

- The application is a local, synthetic-data-only prototype, not production
  software. Client-selected demo identities are not authentication; do not use
  real employee or patient data or expose the app to a network.
- Opportunity recommendations use deterministic rules. Career Navigator uses
  an AI provider, but its responses are not guaranteed to be factually
  grounded. The separate synthetic ranking benchmark does not change live
  recommendations.

See the [prototype README](Prototype/README.md) for Windows setup instructions,
tests, CI and release-candidate downloads, matching rules, and known
differences from the design. Release candidates are not deployments and remain
for local, synthetic-data-only use.

## Repository layout

```text
docs/         Architecture diagram and editable source
Prototype/
  backend/    FastAPI application, database models, and tests
  frontend/   React interface
  README.md   Local setup and prototype details
```

The [Unit 3 system design specification](docs/Unit%203%20Assignment%20-%20System%20Design%20Specification.docx)
describes the proposed design and may differ from the current prototype.
