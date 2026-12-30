# Framework entry-point discovery

## Motivation and previous observed result

Healthchecks had 373 indexed Python modules, 782 functions, 408 classes and
14 accepted logical components, but zero detected entry points in its earlier
profile. The earlier entry scanner focused on Python main guards and
pyproject.toml console scripts. This is inadequate for framework callbacks.

## New source-backed candidates

| Framework | Detected subset |
|---|---|
| Django | Exact imported path/re_path/url registrations assigned or appended to urlpatterns, include declarations, directly declared common HTTP methods of supported class-based views, WSGI/ASGI bootstrap, direct BaseCommand subclasses with handle, direct module-level management launcher |
| FastAPI | Decorators on statically recognized FastAPI/APIRouter instances (including directly imported instances), HTTP/websocket paths, literal methods, direct add_api_route and startup/shutdown on_event |
| Flask | Decorators on recognized Flask/Blueprint objects, direct add_url_rule, common request hooks |
| Celery | shared_task and task decorators on recognized Celery instances |
| Click/Typer | Click command/group decorators and command/callback registrations on recognized command objects |
| Streamlit | First recognized top-level UI call per module as a module-level UI candidate (no invented function root) |
| Python | Previous main guards and package scripts retained |

Registration-site references and resolved handler source references are distinct.
Unresolved callbacks, URL includes and bootstrap declarations are retained but
are not fabricated function roots. Route strings are local declarations, not
fully composed public URLs. Callback wrappers, inherited handlers, dynamically
constructed registrations, app factories with nested route definitions,
conditional imports, custom router factories, Celery schedules and actual
runtime mounting are not comprehensively resolved. Lexical binding checks are
conservative, not a whole-program name-resolution proof.

## Downstream integration

- New detected handler roots feed existing function selection, component
  reachability and operation ranking.
- Framework declarations and handler ownership remain separately identifiable.
- Deployment launch contexts do not treat route, command or task handlers as
  processes. Django bootstrap declarations remain candidates, not deployment proof.
- Context diagrams aggregate web interface, commands, tasks and UI declarations
  rather than creating a node per route.
- Component explanations include handler IDs and declaration records.
- Static quality gate checks reference ranges, target identity, entry inventory
  consistency and component reachability. No runtime behavior is verified.

## Local regression result

105 tests passed in an isolated harness (13 new focused tests and 92 existing
evidence, profile, component, pattern, deployment, planner and validator tests).
Includes a Django source fixture rendered to PNG/SVG through Graphviz and checked
by the quality gate, a 250-route fixture with a two-node context overview,
framework alias/false-positive cases, exact snapshot preservation, and
tampered-entry validation. No paid calls, no live Healthchecks re-ingestion,
and no complete LangGraph suite execution in this environment.

## Live evaluation

Run the preview against the exact original source snapshot. Record counts by
kind, unique resolved handlers, unresolved candidates, reachability and component
ownership. Review representative route declarations and handler identities in
source. Compare with prior zero-entry result; validate full URL composition
separately and avoid using internal validation as an accuracy metric.
