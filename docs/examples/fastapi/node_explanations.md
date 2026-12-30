# Full Stack FastAPI Template — architecture explanations

Source-backed static architecture; no live runtime was verified.

## System context

Entry interfaces are declarations or explicitly labeled candidates; I/O is scoped to the focal operation. Client API calls do not establish remote systems. Not a runtime trace.

### Full Stack FastAPI Template

Recognized web application interface imports (WSGI/ASGI and routing, or an application constructor). These support a web-interface candidate; invocation and live deployment are not verified.

Evidence status: framework_interface_import_candidate

- backend/app/api/routes/login.py:24–42
- backend/app/main.py:4

### Web/API interface

Recognized web application interface imports (WSGI/ASGI and routing, or an application constructor). These support a web-interface candidate; invocation and live deployment are not verified.

Evidence status: framework_interface_import_candidate

- backend/app/main.py:4

### Source entry point

Declared source entry point; no running process was observed.

Evidence status: source_entry_declaration

- scripts/prepare_release.py:175

### Source entry point

Declared source entry point; no running process was observed.

Evidence status: source_entry_declaration

- scripts/add_latest_release_date.py:40

### Source entry point

Declared source entry point; no running process was observed.

Evidence status: source_entry_declaration

- backend/app/initial_data.py:23

### Returned value

Source-level output candidate for the focal operation.

Evidence status: static_io_candidate

- backend/app/api/routes/login.py:38–42

### Relationships

- **Web/API interface → Full Stack FastAPI Template**: Interface candidate
  - backend/app/main.py:4
- **Source entry point → Full Stack FastAPI Template**: Invokes
  - scripts/prepare_release.py:175
- **Source entry point → Full Stack FastAPI Template**: Invokes
  - scripts/add_latest_release_date.py:40
- **Source entry point → Full Stack FastAPI Template**: Invokes
  - backend/app/initial_data.py:23
- **Full Stack FastAPI Template → Returned value**: Output candidate
  - backend/app/api/routes/login.py:38–42

## Application architecture

Functional group boundaries are logical code organization, not deployment tiers. Arrows represent static call/import candidates.

### Env

1 indexed module(s); 3 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: alembic, app, logging, SQLAlchemy

- backend/app/alembic/env.py
- backend/app/alembic/env.py:33–34
- backend/app/alembic/env.py:37–55
- backend/app/alembic/env.py:58–80

### 1A31Ce608336 Add Cascade Delete Relationships

1 indexed module(s); 2 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: alembic, SQLAlchemy, sqlmodel

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py
- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:20–26
- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:30–36

### 9C0A54914C78 Add Max Length For String Varchar

1 indexed module(s); 2 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: alembic, SQLAlchemy, sqlmodel

- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py
- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:20–43
- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:46–69

### D98Dd8Ec85A3 Edit Replace Id Integers In All Models

1 indexed module(s); 2 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: alembic, SQLAlchemy, sqlmodel

- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py
- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:21–55
- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:57–90

### E2412789C190 Initialize Models

1 indexed module(s); 2 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: alembic, SQLAlchemy, sqlmodel

- backend/app/alembic/versions/e2412789c190_initialize_models.py
- backend/app/alembic/versions/e2412789c190_initialize_models.py:19–45
- backend/app/alembic/versions/e2412789c190_initialize_models.py:49–53

### Fe56Fa70289E Add Created At To User And Item

1 indexed module(s); 2 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: alembic, SQLAlchemy, sqlmodel

- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py
- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py:20–23
- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py:27–30

### Main

1 indexed module(s); 0 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: app, FastAPI

- backend/app/api/main.py

### Items

1 indexed module(s); 5 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: app, FastAPI, sqlmodel

- backend/app/api/routes/items.py
- backend/app/api/routes/items.py:14–45
- backend/app/api/routes/items.py:49–58
- backend/app/api/routes/items.py:62–72
- backend/app/api/routes/items.py:76–96
- backend/app/api/routes/items.py:100–113

### Login

1 indexed module(s); 5 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: app, FastAPI

- backend/app/api/routes/login.py
- backend/app/api/routes/login.py:24–42
- backend/app/api/routes/login.py:46–50
- backend/app/api/routes/login.py:54–74
- backend/app/api/routes/login.py:78–97
- backend/app/api/routes/login.py:105–123

### Private

1 indexed module(s); 1 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: app, FastAPI, pydantic

- backend/app/api/routes/private.py
- backend/app/api/routes/private.py:16–20
- backend/app/api/routes/private.py:24–38

### Users

1 indexed module(s); 10 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: app, FastAPI, sqlmodel

- backend/app/api/routes/users.py
- backend/app/api/routes/users.py:37–51
- backend/app/api/routes/users.py:57–78
- backend/app/api/routes/users.py:82–100
- backend/app/api/routes/users.py:104–121
- backend/app/api/routes/users.py:125–129
- backend/app/api/routes/users.py:133–143
- backend/app/api/routes/users.py:147–159
- backend/app/api/routes/users.py:163–179
- backend/app/api/routes/users.py:187–211
- backend/app/api/routes/users.py:215–232

### Utils

1 indexed module(s); 2 function(s). Role suggested by the name 'utils'; not verified.

Evidence status: logical_grouping_candidate

Observed technologies: app, FastAPI, pydantic

- backend/app/api/routes/utils.py
- backend/app/api/routes/utils.py:16–26
- backend/app/api/routes/utils.py:30–31

### Config

1 indexed module(s); 5 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: pydantic, pydantic_settings

- backend/app/core/config.py
- backend/app/core/config.py:15–88
- backend/app/core/config.py:35–40
- backend/app/core/config.py:52–55
- backend/app/core/config.py:61–62
- backend/app/core/config.py:68–77
- backend/app/core/config.py:80–88

### Db

1 indexed module(s); 1 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: app, sqlmodel

- backend/app/core/db.py
- backend/app/core/db.py:15–33

### Security

1 indexed module(s); 3 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: app, jwt, pwdlib

- backend/app/core/security.py
- backend/app/core/security.py:22–26
- backend/app/core/security.py:29–32
- backend/app/core/security.py:35–36

### Crud

1 indexed module(s); 5 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: app, sqlmodel

- backend/app/crud.py
- backend/app/crud.py:10–17
- backend/app/crud.py:20–31
- backend/app/crud.py:34–37
- backend/app/crud.py:45–60
- backend/app/crud.py:63–68

### Initial Data

1 indexed module(s); 2 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: app, logging, sqlmodel

- backend/app/initial_data.py
- backend/app/initial_data.py:11–13
- backend/app/initial_data.py:16–19

### Main

1 indexed module(s); 1 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: app, FastAPI, sentry_sdk, Starlette

- backend/app/main.py
- backend/app/main.py:14–15

### Models

1 indexed module(s); 1 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: pydantic, sqlmodel

- backend/app/models.py
- backend/app/models.py:8–9
- backend/app/models.py:13–17
- backend/app/models.py:21–22
- backend/app/models.py:25–28
- backend/app/models.py:32–37
- backend/app/models.py:40–42
- backend/app/models.py:45–47
- backend/app/models.py:51–55
- backend/app/models.py:59–61
- backend/app/models.py:64–66
- backend/app/models.py:70–72
- backend/app/models.py:76–77
- backend/app/models.py:81–83
- backend/app/models.py:87–93
- backend/app/models.py:97–100
- backend/app/models.py:103–105
- backend/app/models.py:109–110
- backend/app/models.py:114–116
- backend/app/models.py:120–121
- backend/app/models.py:124–126

### Utils

1 indexed module(s); 7 function(s). Role suggested by the name 'utils'; not verified.

Evidence status: logical_grouping_candidate

Observed technologies: app, emails, jinja2, jwt, logging

- backend/app/utils.py
- backend/app/utils.py:20–22
- backend/app/utils.py:25–31
- backend/app/utils.py:34–57
- backend/app/utils.py:60–67
- backend/app/utils.py:70–84
- backend/app/utils.py:87–102
- backend/app/utils.py:105–115
- backend/app/utils.py:118–125

### Post Gen Project

1 indexed module(s); 0 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

- hooks/post_gen_project.py

### Add Latest Release Date

1 indexed module(s); 1 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

- scripts/add_latest_release_date.py
- scripts/add_latest_release_date.py:11–36

### Prepare Release

1 indexed module(s); 9 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: Typer

- scripts/prepare_release.py
- scripts/prepare_release.py:19–23
- scripts/prepare_release.py:26–30
- scripts/prepare_release.py:33–39
- scripts/prepare_release.py:42–69
- scripts/prepare_release.py:72–88
- scripts/prepare_release.py:91–100
- scripts/prepare_release.py:104–130
- scripts/prepare_release.py:134–150
- scripts/prepare_release.py:154–171

## Data flow

Grouped static, flow-insensitive data lineage. Edges are dependencies, not chronological execution. Variable membership and API evidence remain available for drill-down.

### Input parameters

Function parameters referenced by the lineage graph. Variables: form_data, session

Evidence status: deterministic_grouping

Data items: form_data, session

- backend/app/api/routes/login.py:24

### Returned value preparation

Statically grouped source variables: user. Observed operations: app.crud.authenticate Variables: user

Evidence status: deterministic_grouping

Data items: user

- backend/app/api/routes/login.py:30–32

### Returned value preparation (2)

Statically grouped source variables: access_token_expires. Observed operations: datetime.timedelta Variables: access_token_expires

Evidence status: deterministic_grouping

Data items: access_token_expires

- backend/app/api/routes/login.py:37

### Returned value

Observed API call candidate. 

Evidence status: static_io_candidate

Data items: Returned value

- backend/app/api/routes/login.py:38–42

### Relationships

- **Input parameters → Returned value preparation**: form_data, session
  - backend/app/api/routes/login.py:30–32
- **Returned value preparation → Returned value**: user
  - backend/app/api/routes/login.py:38–42
- **Returned value preparation (2) → Returned value**: access_token_expires
  - backend/app/api/routes/login.py:38–42

## Detailed operation workflow

AST control-flow overview, not a runtime trace. Some complex nested regions are unexpanded. Natural-language labels can be model interpretations; exact source anchors are retained.

### Invoke login_access_token

Entry into the focal function.

Evidence status: ast_source

- backend/app/api/routes/login.py:24

### Call authenticate

Source lines 27–32. Assignments/updates: user. Lexical calls: crud.authenticate.

Evidence status: ast_source

- backend/app/api/routes/login.py:27–32

### Test condition

Evaluate Python condition: not user.

Evidence status: ast_source

- backend/app/api/routes/login.py:33

### Raise exception

Explicit raise statement; propagation outside this function is not modeled.

Evidence status: ast_source

- backend/app/api/routes/login.py:34

### Test condition

Evaluate Python condition: not user.is_active.

Evidence status: ast_source

- backend/app/api/routes/login.py:35

### Raise exception

Explicit raise statement; propagation outside this function is not modeled.

Evidence status: ast_source

- backend/app/api/routes/login.py:36

### Call timedelta

Source lines 37–37. Assignments/updates: access_token_expires. Lexical calls: timedelta.

Evidence status: ast_source

- backend/app/api/routes/login.py:37

### Return from function

Explicit return statement: Token(access_token=security.create_access_token(user.id, expires_delta=access_token_expires))

Evidence status: ast_source

- backend/app/api/routes/login.py:38–42

### Relationships

- **Call timedelta → Return from function**: static_control_transfer
  - backend/app/api/routes/login.py:37
- **Test condition → Raise exception**: condition true
  - backend/app/api/routes/login.py:35
- **Test condition → Call timedelta**: condition false
  - backend/app/api/routes/login.py:35
- **Test condition → Raise exception**: condition true
  - backend/app/api/routes/login.py:33
- **Test condition → Test condition**: condition false
  - backend/app/api/routes/login.py:33
- **Call authenticate → Test condition**: static_control_transfer
  - backend/app/api/routes/login.py:27–32
- **Invoke login_access_token → Call authenticate**: static_control_transfer
  - backend/app/api/routes/login.py:24

## Declared deployment architecture

Static configuration only. No live deployment, network exposure, or logical-component-to-container mapping is asserted.

### adminer

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.deploy.yml:37

### backend

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.deploy.yml:47

### db

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.deploy.yml:34

### proxy

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.deploy.yml:3

### adminer

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.override.yml:30

### backend

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.override.yml:34

### db

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.override.yml:26

### mailpit

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.override.yml:71

### playwright

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.override.yml:77

### proxy

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

Observed technologies: Traefik

- compose.override.yml:3

### adminer

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.yml:34

### backend

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- compose.yml:49

### db

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

Observed technologies: PostgreSQL

- compose.yml:20

### proxy

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

Observed technologies: Traefik

- compose.yml:3

### backend/Dockerfile

Build configuration

Evidence status: configuration_declaration

- backend/Dockerfile:1

### frontend/Dockerfile.playwright

Build configuration

Evidence status: configuration_declaration

- frontend/Dockerfile.playwright:1

### Relationships

- **backend → backend/Dockerfile**: Builds using
  - compose.override.yml:37
- **playwright → frontend/Dockerfile.playwright**: Builds using
  - compose.override.yml:78
- **playwright → backend**: Startup dependency
  - compose.override.yml:85
- **playwright → mailpit**: Startup dependency
  - compose.override.yml:86
- **adminer → db**: Startup dependency
  - compose.yml:37
- **backend → backend/Dockerfile**: Builds using
  - compose.yml:75
- **backend → db**: Startup dependency
  - compose.yml:52

## Technology stack

The stack is import-derived, not a verified installed dependency list.

### Typer

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- scripts/prepare_release.py:8

### SQLAlchemy

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/alembic/env.py:5
- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:9
- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:9
- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:9
- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:11
- backend/app/alembic/versions/e2412789c190_initialize_models.py:8
- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py:9

### logging

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/alembic/env.py:2
- backend/app/initial_data.py:1
- backend/app/utils.py:1

### alembic

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/alembic/env.py:4
- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:8
- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:8
- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:8
- backend/app/alembic/versions/e2412789c190_initialize_models.py:10
- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py:8

### app

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/alembic/env.py:22
- backend/app/alembic/env.py:23
- backend/app/api/main.py:3
- backend/app/api/main.py:4
- backend/app/api/routes/items.py:7
- backend/app/api/routes/items.py:8
- backend/app/api/routes/login.py:8
- backend/app/api/routes/login.py:9
- backend/app/api/routes/login.py:10
- backend/app/api/routes/login.py:11
- backend/app/api/routes/login.py:12
- backend/app/api/routes/login.py:13
- backend/app/api/routes/private.py:6
- backend/app/api/routes/private.py:7
- backend/app/api/routes/private.py:8
- backend/app/api/routes/users.py:7
- backend/app/api/routes/users.py:8
- backend/app/api/routes/users.py:13
- backend/app/api/routes/users.py:14
- backend/app/api/routes/users.py:15
- backend/app/api/routes/users.py:27
- backend/app/api/routes/utils.py:4
- backend/app/api/routes/utils.py:5
- backend/app/api/routes/utils.py:6
- backend/app/core/db.py:3
- backend/app/core/db.py:4
- backend/app/core/db.py:5
- backend/app/core/security.py:9
- backend/app/crud.py:6
- backend/app/crud.py:7
- backend/app/initial_data.py:5
- backend/app/main.py:8
- backend/app/main.py:9
- backend/app/utils.py:12
- backend/app/utils.py:13

### emails

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/utils.py:7

### jinja2

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/utils.py:9

### jwt

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/core/security.py:4
- backend/app/utils.py:8
- backend/app/utils.py:10

### pwdlib

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/core/security.py:5
- backend/app/core/security.py:6
- backend/app/core/security.py:7

### pydantic

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/api/routes/private.py:4
- backend/app/api/routes/utils.py:2
- backend/app/core/config.py:4
- backend/app/models.py:4

### pydantic_settings

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/core/config.py:12

### sentry_sdk

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/main.py:3

### sqlmodel

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:10
- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:10
- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:10
- backend/app/alembic/versions/e2412789c190_initialize_models.py:9
- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py:10
- backend/app/api/routes/items.py:5
- backend/app/api/routes/users.py:5
- backend/app/core/db.py:1
- backend/app/crud.py:4
- backend/app/initial_data.py:3
- backend/app/models.py:5

### FastAPI

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/api/main.py:1
- backend/app/api/routes/items.py:4
- backend/app/api/routes/login.py:4
- backend/app/api/routes/login.py:5
- backend/app/api/routes/login.py:6
- backend/app/api/routes/private.py:3
- backend/app/api/routes/users.py:4
- backend/app/api/routes/utils.py:1
- backend/app/main.py:4
- backend/app/main.py:5

### Starlette

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- backend/app/main.py:6

