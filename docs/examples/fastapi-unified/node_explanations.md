# fastapi-template — architecture explanations

Source-backed static architecture; no live runtime was verified.

## Logical application components — 1/1

Directory/role hypotheses; edges aggregate resolved static import and call candidates. No deployment boundary is implied.

### backend

Python · 2 files

Evidence status: logical_component_candidate

- backend/app/core/config.py
- backend/app/core/security.py

### backend

Python · 5 files

Evidence status: logical_component_candidate

- backend/app/api/main.py
- backend/app/api/routes/items.py
- backend/app/api/routes/login.py
- backend/app/api/routes/private.py
- backend/app/api/routes/users.py

### backend

Python · 10 files · 1 entry candidate

Evidence status: logical_component_candidate

- backend/app/alembic/env.py
- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py
- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py
- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py
- backend/app/alembic/versions/e2412789c190_initialize_models.py
- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py
- backend/app/crud.py
- backend/app/initial_data.py
- backend/app/main.py
- backend/app/models.py

### backend

Python · 2 files

Evidence status: logical_component_candidate

- backend/app/api/routes/utils.py
- backend/app/utils.py

### backend

Python · 1 file

Evidence status: logical_component_candidate

- backend/app/core/db.py

### hooks

Python · 1 file

Evidence status: logical_component_candidate

- hooks/post_gen_project.py

### scripts

Python · 2 files · 1 entry candidate

Evidence status: logical_component_candidate

- scripts/add_latest_release_date.py
- scripts/prepare_release.py

### frontend

TypeScript · 7 files

Evidence status: logical_component_candidate

- frontend/src/client/client.gen.ts
- frontend/src/client/client/client.gen.ts
- frontend/src/client/client/index.ts
- frontend/src/client/client/types.gen.ts
- frontend/src/client/index.ts
- frontend/src/client/sdk.gen.ts
- frontend/src/client/types.gen.ts

### frontend

TypeScript · 64 files · 2 entry candidates

Evidence status: logical_component_candidate

- frontend/openapi-ts.config.ts
- frontend/playwright.config.ts
- frontend/src/components/Admin/AddUser.tsx
- frontend/src/components/Admin/DeleteUser.tsx
- frontend/src/components/Admin/EditUser.tsx
- frontend/src/components/Admin/UserActionsMenu.tsx
- frontend/src/components/Admin/columns.tsx
- frontend/src/components/Items/AddItem.tsx
- frontend/src/components/Items/DeleteItem.tsx
- frontend/src/components/Items/EditItem.tsx
- frontend/src/components/Items/ItemActionsMenu.tsx
- frontend/src/components/Items/columns.tsx
- frontend/src/components/Pending/PendingItems.tsx
- frontend/src/components/Pending/PendingUsers.tsx
- frontend/src/components/Sidebar/AppSidebar.tsx
- frontend/src/components/Sidebar/Main.tsx
- frontend/src/components/Sidebar/User.tsx
- frontend/src/components/UserSettings/ChangePassword.tsx
- frontend/src/components/UserSettings/DeleteAccount.tsx
- frontend/src/components/UserSettings/DeleteConfirmation.tsx
- frontend/src/components/UserSettings/UserInformation.tsx
- frontend/src/components/theme-provider.tsx
- frontend/src/components/ui/alert.tsx
- frontend/src/components/ui/avatar.tsx
- frontend/src/components/ui/badge.tsx
- frontend/src/components/ui/button-group.tsx
- frontend/src/components/ui/button.tsx
- frontend/src/components/ui/card.tsx
- frontend/src/components/ui/checkbox.tsx
- frontend/src/components/ui/dialog.tsx
- frontend/src/components/ui/dropdown-menu.tsx
- frontend/src/components/ui/form.tsx
- frontend/src/components/ui/input.tsx
- frontend/src/components/ui/label.tsx
- frontend/src/components/ui/loading-button.tsx
- frontend/src/components/ui/pagination.tsx
- frontend/src/components/ui/password-input.tsx
- frontend/src/components/ui/select.tsx
- frontend/src/components/ui/separator.tsx
- frontend/src/components/ui/sheet.tsx
- frontend/src/components/ui/sidebar.tsx
- frontend/src/components/ui/skeleton.tsx
- frontend/src/components/ui/sonner.tsx
- frontend/src/components/ui/table.tsx
- frontend/src/components/ui/tabs.tsx
- frontend/src/components/ui/tooltip.tsx
- frontend/src/hooks/useAuth.ts
- frontend/src/hooks/useCopyToClipboard.ts
- frontend/src/hooks/useCustomToast.ts
- frontend/src/hooks/useMobile.ts
- frontend/src/main.tsx
- frontend/src/routeTree.gen.ts
- frontend/src/routes/__root.tsx
- frontend/src/routes/_layout.tsx
- frontend/src/routes/_layout/admin.tsx
- frontend/src/routes/_layout/index.tsx
- frontend/src/routes/_layout/items.tsx
- frontend/src/routes/_layout/settings.tsx
- frontend/src/routes/login.tsx
- frontend/src/routes/recover-password.tsx
- frontend/src/routes/reset-password.tsx
- frontend/src/routes/signup.tsx
- frontend/src/vite-env.d.ts
- frontend/vite.config.ts

### frontend

TypeScript · 11 files

Evidence status: logical_component_candidate

- frontend/src/client/client/utils.gen.ts
- frontend/src/client/core/utils.gen.ts
- frontend/src/components/Common/Appearance.tsx
- frontend/src/components/Common/AuthLayout.tsx
- frontend/src/components/Common/DataTable.tsx
- frontend/src/components/Common/ErrorComponent.tsx
- frontend/src/components/Common/Footer.tsx
- frontend/src/components/Common/Logo.tsx
- frontend/src/components/Common/NotFound.tsx
- frontend/src/lib/utils.ts
- frontend/src/utils.ts

### frontend

TypeScript · 7 files

Evidence status: logical_component_candidate

- frontend/src/client/core/auth.gen.ts
- frontend/src/client/core/bodySerializer.gen.ts
- frontend/src/client/core/params.gen.ts
- frontend/src/client/core/pathSerializer.gen.ts
- frontend/src/client/core/queryKeySerializer.gen.ts
- frontend/src/client/core/serverSentEvents.gen.ts
- frontend/src/client/core/types.gen.ts

### packages/react-email

TypeScript · 3 files

Evidence status: logical_component_candidate

- packages/react-email/emails/new_account.tsx
- packages/react-email/emails/reset_password.tsx
- packages/react-email/emails/test_email.tsx

### packages/react-email

TypeScript · 5 files

Evidence status: logical_component_candidate

- packages/react-email/ui/Button.tsx
- packages/react-email/ui/Callout.tsx
- packages/react-email/ui/Heading.tsx
- packages/react-email/ui/Layout.tsx
- packages/react-email/ui/Link.tsx

### Relationships

- **packages/react-email → packages/react-email**: Imports ×14
  - packages/react-email/emails/new_account.tsx:2
  - packages/react-email/emails/reset_password.tsx:2
  - packages/react-email/emails/test_email.tsx:2
  - packages/react-email/emails/new_account.tsx:3
  - packages/react-email/emails/reset_password.tsx:3
  - packages/react-email/emails/test_email.tsx:3
  - packages/react-email/emails/new_account.tsx:4
  - packages/react-email/emails/reset_password.tsx:4
  - packages/react-email/emails/test_email.tsx:4
  - packages/react-email/emails/new_account.tsx:5
  - packages/react-email/emails/reset_password.tsx:5
  - packages/react-email/emails/new_account.tsx:6

## Observed technology imports — 1/1

Import spellings only. A library import does not establish installation, usage, or deployed infrastructure.

### FastAPI

Observed import name, not an installed-package check

Evidence status: observed_import_name

- backend/app/api/main.py:1
- backend/app/api/routes/utils.py:1
- backend/app/api/routes/private.py:3
- backend/app/api/routes/items.py:4
- backend/app/api/routes/login.py:4
- backend/app/api/routes/users.py:4
- backend/app/main.py:4
- backend/app/api/routes/login.py:5
- backend/app/main.py:5
- backend/app/api/routes/login.py:6

### Python logging

Observed import name, not an installed-package check

Evidence status: observed_import_name

- backend/app/initial_data.py:1
- backend/app/utils.py:1
- backend/app/alembic/env.py:2

### SQLAlchemy

Observed import name, not an installed-package check

Evidence status: observed_import_name

- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:11
- backend/app/alembic/env.py:5
- backend/app/alembic/versions/e2412789c190_initialize_models.py:8
- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:9
- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:9
- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:9
- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py:9

### Starlette

Observed import name, not an installed-package check

Evidence status: observed_import_name

- backend/app/main.py:6

### Typer

Observed import name, not an installed-package check

Evidence status: observed_import_name

- scripts/prepare_release.py:8

### backend

Python · 5 files

Evidence status: logical_component_candidate

- backend/app/api/main.py
- backend/app/api/routes/items.py
- backend/app/api/routes/login.py
- backend/app/api/routes/private.py
- backend/app/api/routes/users.py

### backend

Python · 10 files · 1 entry candidate

Evidence status: logical_component_candidate

- backend/app/alembic/env.py
- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py
- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py
- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py
- backend/app/alembic/versions/e2412789c190_initialize_models.py
- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py
- backend/app/crud.py
- backend/app/initial_data.py
- backend/app/main.py
- backend/app/models.py

### backend

Python · 2 files

Evidence status: logical_component_candidate

- backend/app/api/routes/utils.py
- backend/app/utils.py

### scripts

Python · 2 files · 1 entry candidate

Evidence status: logical_component_candidate

- scripts/add_latest_release_date.py
- scripts/prepare_release.py

### Axios

Observed import name, not an installed-package check

Evidence status: observed_import_name

- frontend/src/utils.ts:1
- frontend/src/client/client/client.gen.ts:3
- frontend/src/client/client/client.gen.ts:4
- frontend/src/client/client/types.gen.ts:4
- frontend/src/client/client/types.gen.ts:5
- frontend/src/client/client/types.gen.ts:6
- frontend/src/client/client/types.gen.ts:7
- frontend/src/client/client/types.gen.ts:8
- frontend/src/main.tsx:8
- frontend/src/client/client/types.gen.ts:9

### React

Observed import name, not an installed-package check

Evidence status: observed_import_name

- frontend/src/components/ui/alert.tsx:1
- frontend/src/components/ui/avatar.tsx:1
- frontend/src/components/ui/badge.tsx:1
- frontend/src/components/ui/button.tsx:1
- frontend/src/components/ui/card.tsx:1
- frontend/src/components/ui/checkbox.tsx:1
- frontend/src/components/ui/dialog.tsx:1
- frontend/src/components/ui/form.tsx:1
- frontend/src/components/ui/input.tsx:1
- frontend/src/components/ui/pagination.tsx:1
- frontend/src/components/ui/password-input.tsx:1
- frontend/src/components/ui/select.tsx:1
- frontend/src/components/ui/separator.tsx:1
- frontend/src/components/ui/table.tsx:1
- frontend/src/components/ui/tabs.tsx:1
- frontend/src/components/ui/tooltip.tsx:1
- frontend/src/hooks/useMobile.ts:1
- frontend/src/components/Admin/UserActionsMenu.tsx:2
- frontend/src/components/Items/ItemActionsMenu.tsx:2
- frontend/src/components/theme-provider.tsx:2
- frontend/src/hooks/useCopyToClipboard.ts:2
- frontend/src/components/Admin/DeleteUser.tsx:3
- frontend/src/components/Items/DeleteItem.tsx:3
- frontend/src/components/UserSettings/UserInformation.tsx:3
- frontend/src/components/theme-provider.tsx:3
- frontend/src/components/ui/dropdown-menu.tsx:3
- frontend/src/components/ui/label.tsx:3
- frontend/src/components/ui/sheet.tsx:3
- frontend/src/routes/_layout/admin.tsx:3
- frontend/src/components/Admin/AddUser.tsx:4
- frontend/src/components/Admin/EditUser.tsx:4
- frontend/src/components/Items/AddItem.tsx:4
- frontend/src/components/Items/EditItem.tsx:4
- frontend/src/components/theme-provider.tsx:4
- frontend/src/components/ui/sidebar.tsx:4
- frontend/src/routes/_layout/items.tsx:4
- frontend/src/components/theme-provider.tsx:5
- frontend/src/components/theme-provider.tsx:6
- frontend/src/main.tsx:9

### React DOM

Observed import name, not an installed-package check

Evidence status: observed_import_name

- frontend/src/main.tsx:10

### frontend

TypeScript · 7 files

Evidence status: logical_component_candidate

- frontend/src/client/client.gen.ts
- frontend/src/client/client/client.gen.ts
- frontend/src/client/client/index.ts
- frontend/src/client/client/types.gen.ts
- frontend/src/client/index.ts
- frontend/src/client/sdk.gen.ts
- frontend/src/client/types.gen.ts

### frontend

TypeScript · 64 files · 2 entry candidates

Evidence status: logical_component_candidate

- frontend/openapi-ts.config.ts
- frontend/playwright.config.ts
- frontend/src/components/Admin/AddUser.tsx
- frontend/src/components/Admin/DeleteUser.tsx
- frontend/src/components/Admin/EditUser.tsx
- frontend/src/components/Admin/UserActionsMenu.tsx
- frontend/src/components/Admin/columns.tsx
- frontend/src/components/Items/AddItem.tsx
- frontend/src/components/Items/DeleteItem.tsx
- frontend/src/components/Items/EditItem.tsx
- frontend/src/components/Items/ItemActionsMenu.tsx
- frontend/src/components/Items/columns.tsx
- frontend/src/components/Pending/PendingItems.tsx
- frontend/src/components/Pending/PendingUsers.tsx
- frontend/src/components/Sidebar/AppSidebar.tsx
- frontend/src/components/Sidebar/Main.tsx
- frontend/src/components/Sidebar/User.tsx
- frontend/src/components/UserSettings/ChangePassword.tsx
- frontend/src/components/UserSettings/DeleteAccount.tsx
- frontend/src/components/UserSettings/DeleteConfirmation.tsx
- frontend/src/components/UserSettings/UserInformation.tsx
- frontend/src/components/theme-provider.tsx
- frontend/src/components/ui/alert.tsx
- frontend/src/components/ui/avatar.tsx
- frontend/src/components/ui/badge.tsx
- frontend/src/components/ui/button-group.tsx
- frontend/src/components/ui/button.tsx
- frontend/src/components/ui/card.tsx
- frontend/src/components/ui/checkbox.tsx
- frontend/src/components/ui/dialog.tsx
- frontend/src/components/ui/dropdown-menu.tsx
- frontend/src/components/ui/form.tsx
- frontend/src/components/ui/input.tsx
- frontend/src/components/ui/label.tsx
- frontend/src/components/ui/loading-button.tsx
- frontend/src/components/ui/pagination.tsx
- frontend/src/components/ui/password-input.tsx
- frontend/src/components/ui/select.tsx
- frontend/src/components/ui/separator.tsx
- frontend/src/components/ui/sheet.tsx
- frontend/src/components/ui/sidebar.tsx
- frontend/src/components/ui/skeleton.tsx
- frontend/src/components/ui/sonner.tsx
- frontend/src/components/ui/table.tsx
- frontend/src/components/ui/tabs.tsx
- frontend/src/components/ui/tooltip.tsx
- frontend/src/hooks/useAuth.ts
- frontend/src/hooks/useCopyToClipboard.ts
- frontend/src/hooks/useCustomToast.ts
- frontend/src/hooks/useMobile.ts
- frontend/src/main.tsx
- frontend/src/routeTree.gen.ts
- frontend/src/routes/__root.tsx
- frontend/src/routes/_layout.tsx
- frontend/src/routes/_layout/admin.tsx
- frontend/src/routes/_layout/index.tsx
- frontend/src/routes/_layout/items.tsx
- frontend/src/routes/_layout/settings.tsx
- frontend/src/routes/login.tsx
- frontend/src/routes/recover-password.tsx
- frontend/src/routes/reset-password.tsx
- frontend/src/routes/signup.tsx
- frontend/src/vite-env.d.ts
- frontend/vite.config.ts

### frontend

TypeScript · 11 files

Evidence status: logical_component_candidate

- frontend/src/client/client/utils.gen.ts
- frontend/src/client/core/utils.gen.ts
- frontend/src/components/Common/Appearance.tsx
- frontend/src/components/Common/AuthLayout.tsx
- frontend/src/components/Common/DataTable.tsx
- frontend/src/components/Common/ErrorComponent.tsx
- frontend/src/components/Common/Footer.tsx
- frontend/src/components/Common/Logo.tsx
- frontend/src/components/Common/NotFound.tsx
- frontend/src/lib/utils.ts
- frontend/src/utils.ts

### Relationships

- **backend → FastAPI**: Import ×12
  - backend/app/api/main.py:1
  - backend/app/api/routes/private.py:3
  - backend/app/api/routes/items.py:4
  - backend/app/api/routes/login.py:4
  - backend/app/api/routes/users.py:4
  - backend/app/api/routes/login.py:5
  - backend/app/api/routes/login.py:6
- **backend → FastAPI**: Import ×2
  - backend/app/main.py:4
  - backend/app/main.py:5
- **backend → Python logging**: Import ×2
  - backend/app/initial_data.py:1
  - backend/app/alembic/env.py:2
- **backend → SQLAlchemy**: Import ×8
  - backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:11
  - backend/app/alembic/env.py:5
  - backend/app/alembic/versions/e2412789c190_initialize_models.py:8
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:9
  - backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:9
  - backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:9
  - backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py:9
- **backend → Starlette**: Import ×1
  - backend/app/main.py:6
- **backend → FastAPI**: Import ×2
  - backend/app/api/routes/utils.py:1
- **backend → Python logging**: Import ×1
  - backend/app/utils.py:1
- **scripts → Typer**: Import ×1
  - scripts/prepare_release.py:8
- **frontend → Axios**: Import ×10
  - frontend/src/client/client/client.gen.ts:3
  - frontend/src/client/client/client.gen.ts:4
  - frontend/src/client/client/types.gen.ts:4
  - frontend/src/client/client/types.gen.ts:5
  - frontend/src/client/client/types.gen.ts:6
  - frontend/src/client/client/types.gen.ts:7
  - frontend/src/client/client/types.gen.ts:8
  - frontend/src/client/client/types.gen.ts:9
- **frontend → Axios**: Import ×1
  - frontend/src/main.tsx:8
- **frontend → React**: Import ×40
  - frontend/src/components/ui/alert.tsx:1
  - frontend/src/components/ui/avatar.tsx:1
  - frontend/src/components/ui/badge.tsx:1
  - frontend/src/components/ui/button.tsx:1
  - frontend/src/components/ui/card.tsx:1
  - frontend/src/components/ui/checkbox.tsx:1
  - frontend/src/components/ui/dialog.tsx:1
  - frontend/src/components/ui/form.tsx:1
  - frontend/src/components/ui/input.tsx:1
  - frontend/src/components/ui/pagination.tsx:1
  - frontend/src/components/ui/password-input.tsx:1
  - frontend/src/components/ui/select.tsx:1
  - Additional source references are retained in node_explanations.json.
- **frontend → React DOM**: Import ×1
  - frontend/src/main.tsx:10
- **frontend → Axios**: Import ×1
  - frontend/src/utils.ts:1

## Integration API candidates — 1/1

Lexically recognized API call candidates. No actual destination, protocol exchange or cross-language link is established.

### axios.create

Lexical API candidate; actual destination unknown

Evidence status: integration_candidate

- frontend/src/client/client/client.gen.ts:22
- frontend/src/client/client/client.gen.ts:4

### frontend

TypeScript · 7 files

Evidence status: logical_component_candidate

- frontend/src/client/client.gen.ts
- frontend/src/client/client/client.gen.ts
- frontend/src/client/client/index.ts
- frontend/src/client/client/types.gen.ts
- frontend/src/client/index.ts
- frontend/src/client/sdk.gen.ts
- frontend/src/client/types.gen.ts

### Relationships

- **frontend → axios.create**: Call candidate ×1
  - frontend/src/client/client/client.gen.ts:22
  - frontend/src/client/client/client.gen.ts:4

## Entry-point candidates — 1/1

Filename and symbol conventions; membership arrows do not show invocation or execution order.

### backend

Python · 10 files · 1 entry candidate

Evidence status: logical_component_candidate

- backend/app/alembic/env.py
- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py
- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py
- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py
- backend/app/alembic/versions/e2412789c190_initialize_models.py
- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py
- backend/app/crud.py
- backend/app/initial_data.py
- backend/app/main.py
- backend/app/models.py

### main

Top-level entry-style function name

Evidence status: entry_point_candidate

- scripts/add_latest_release_date.py:11–36

### main

Top-level entry-style function name

Evidence status: entry_point_candidate

- backend/app/initial_data.py:16–19

### scripts

Python · 2 files · 1 entry candidate

Evidence status: logical_component_candidate

- scripts/add_latest_release_date.py
- scripts/prepare_release.py

### <module>

Entry-style filename with observed module-scope calls

Evidence status: entry_point_candidate

- frontend/src/main.tsx:1–56

### <module>

Entry-style filename with observed module-scope calls

Evidence status: entry_point_candidate

- frontend/src/routes/_layout/index.tsx:1–31

### frontend

TypeScript · 64 files · 2 entry candidates

Evidence status: logical_component_candidate

- frontend/openapi-ts.config.ts
- frontend/playwright.config.ts
- frontend/src/components/Admin/AddUser.tsx
- frontend/src/components/Admin/DeleteUser.tsx
- frontend/src/components/Admin/EditUser.tsx
- frontend/src/components/Admin/UserActionsMenu.tsx
- frontend/src/components/Admin/columns.tsx
- frontend/src/components/Items/AddItem.tsx
- frontend/src/components/Items/DeleteItem.tsx
- frontend/src/components/Items/EditItem.tsx
- frontend/src/components/Items/ItemActionsMenu.tsx
- frontend/src/components/Items/columns.tsx
- frontend/src/components/Pending/PendingItems.tsx
- frontend/src/components/Pending/PendingUsers.tsx
- frontend/src/components/Sidebar/AppSidebar.tsx
- frontend/src/components/Sidebar/Main.tsx
- frontend/src/components/Sidebar/User.tsx
- frontend/src/components/UserSettings/ChangePassword.tsx
- frontend/src/components/UserSettings/DeleteAccount.tsx
- frontend/src/components/UserSettings/DeleteConfirmation.tsx
- frontend/src/components/UserSettings/UserInformation.tsx
- frontend/src/components/theme-provider.tsx
- frontend/src/components/ui/alert.tsx
- frontend/src/components/ui/avatar.tsx
- frontend/src/components/ui/badge.tsx
- frontend/src/components/ui/button-group.tsx
- frontend/src/components/ui/button.tsx
- frontend/src/components/ui/card.tsx
- frontend/src/components/ui/checkbox.tsx
- frontend/src/components/ui/dialog.tsx
- frontend/src/components/ui/dropdown-menu.tsx
- frontend/src/components/ui/form.tsx
- frontend/src/components/ui/input.tsx
- frontend/src/components/ui/label.tsx
- frontend/src/components/ui/loading-button.tsx
- frontend/src/components/ui/pagination.tsx
- frontend/src/components/ui/password-input.tsx
- frontend/src/components/ui/select.tsx
- frontend/src/components/ui/separator.tsx
- frontend/src/components/ui/sheet.tsx
- frontend/src/components/ui/sidebar.tsx
- frontend/src/components/ui/skeleton.tsx
- frontend/src/components/ui/sonner.tsx
- frontend/src/components/ui/table.tsx
- frontend/src/components/ui/tabs.tsx
- frontend/src/components/ui/tooltip.tsx
- frontend/src/hooks/useAuth.ts
- frontend/src/hooks/useCopyToClipboard.ts
- frontend/src/hooks/useCustomToast.ts
- frontend/src/hooks/useMobile.ts
- frontend/src/main.tsx
- frontend/src/routeTree.gen.ts
- frontend/src/routes/__root.tsx
- frontend/src/routes/_layout.tsx
- frontend/src/routes/_layout/admin.tsx
- frontend/src/routes/_layout/index.tsx
- frontend/src/routes/_layout/items.tsx
- frontend/src/routes/_layout/settings.tsx
- frontend/src/routes/login.tsx
- frontend/src/routes/recover-password.tsx
- frontend/src/routes/reset-password.tsx
- frontend/src/routes/signup.tsx
- frontend/src/vite-env.d.ts
- frontend/vite.config.ts

### Relationships

- **main → scripts**: Candidate in
  - scripts/add_latest_release_date.py:11–36
- **main → backend**: Candidate in
  - backend/app/initial_data.py:16–19
- **<module> → frontend**: Candidate in
  - frontend/src/main.tsx:1–56
- **<module> → frontend**: Candidate in
  - frontend/src/routes/_layout/index.tsx:1–31

## Module dependencies — 1/29

All edges on this page are static observations or resolution candidates; arrows are not runtime order.

### logging.config

Python · Standard library import: logging.config. This is not a confirmed target.

Evidence status: standard_library

- backend/app/alembic/env.py:2

### os

Python · Standard library import: os. This is not a confirmed target.

Evidence status: standard_library

- backend/app/alembic/env.py:1

### alembic

Python · Unresolved import: alembic. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:4

### app.core.config

Python · Unresolved import: app.core.config. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:23

### app.models

Python · Unresolved import: app.models. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:22

### backend/app/alembic/env.py

Python source file backend/app/alembic/env.py; declared module/package: backend.app.alembic.env

Evidence status: static_source

- backend/app/alembic/env.py

### sqlalchemy

Python · Unresolved import: sqlalchemy. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:5

### alembic

Python · Unresolved import: alembic. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:8

### backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py

Python source file backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py; declared module/package: backend.app.alembic.versions.1a31ce608336_add_cascade_delete_relationships

Evidence status: static_source

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py

### sqlalchemy

Python · Unresolved import: sqlalchemy. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:9

### sqlmodel

Python · Unresolved import: sqlmodel. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:10

### alembic

Python · Unresolved import: alembic. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:8

### backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py

Python source file backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py; declared module/package: backend.app.alembic.versions.9c0a54914c78_add_max_length_for_string_varchar_

Evidence status: static_source

- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py

### sqlalchemy

Python · Unresolved import: sqlalchemy. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:9

### sqlmodel

Python · Unresolved import: sqlmodel. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:10

### alembic

Python · Unresolved import: alembic. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:8

### backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_model…

Python source file backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py; declared module/package: backend.app.alembic.versions.d98dd8ec85a3_edit_replace_id_integers_in_all_models_

Evidence status: static_source

- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py

### sqlalchemy

Python · Unresolved import: sqlalchemy. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:9

### sqlalchemy.dialects

Python · Unresolved import: sqlalchemy.dialects. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:11

### sqlmodel

Python · Unresolved import: sqlmodel. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:10

### alembic

Python · Unresolved import: alembic. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/e2412789c190_initialize_models.py:10

### backend/app/alembic/versions/e2412789c190_initialize_models.py

Python source file backend/app/alembic/versions/e2412789c190_initialize_models.py; declared module/package: backend.app.alembic.versions.e2412789c190_initialize_models

Evidence status: static_source

- backend/app/alembic/versions/e2412789c190_initialize_models.py

### sqlalchemy

Python · Unresolved import: sqlalchemy. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/e2412789c190_initialize_models.py:8

### sqlmodel

Python · Unresolved import: sqlmodel. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/e2412789c190_initialize_models.py:9

### Relationships

- **backend/app/alembic/env.py → logging.config**: Stdlib import ×1
  - backend/app/alembic/env.py:2
- **backend/app/alembic/env.py → os**: Stdlib import ×1
  - backend/app/alembic/env.py:1
- **backend/app/alembic/env.py → alembic**: Unresolved import ×1
  - backend/app/alembic/env.py:4
- **backend/app/alembic/env.py → app.core.config**: Unresolved import ×1
  - backend/app/alembic/env.py:23
- **backend/app/alembic/env.py → app.models**: Unresolved import ×1
  - backend/app/alembic/env.py:22
- **backend/app/alembic/env.py → sqlalchemy**: Unresolved import ×2
  - backend/app/alembic/env.py:5
- **backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py → alembic**: Unresolved import ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:8
- **backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py → sqlalchemy**: Unresolved import ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:9
- **backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py → sqlmodel**: Unresolved import ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:10
- **backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py → alembic**: Unresolved import ×1
  - backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:8
- **backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py → sqlalchemy**: Unresolved import ×1
  - backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:9
- **backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py → sqlmodel**: Unresolved import ×1
  - backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py:10
- **backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_model… → alembic**: Unresolved import ×1
  - backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:8
- **backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_model… → sqlalchemy**: Unresolved import ×1
  - backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:9
- **backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_model… → sqlalchemy.dialects**: Unresolved import ×1
  - backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:11
- **backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_model… → sqlmodel**: Unresolved import ×1
  - backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py:10
- **backend/app/alembic/versions/e2412789c190_initialize_models.py → alembic**: Unresolved import ×1
  - backend/app/alembic/versions/e2412789c190_initialize_models.py:10
- **backend/app/alembic/versions/e2412789c190_initialize_models.py → sqlalchemy**: Unresolved import ×1
  - backend/app/alembic/versions/e2412789c190_initialize_models.py:8
- **backend/app/alembic/versions/e2412789c190_initialize_models.py → sqlmodel**: Unresolved import ×1
  - backend/app/alembic/versions/e2412789c190_initialize_models.py:9

## Module-level calls — 1/5

All edges on this page are static observations or resolution candidates; arrows are not runtime order. Unresolved calls are retained in the function-level graph, not assigned to destination modules.

### backend/app/alembic/env.py

Python source file backend/app/alembic/env.py; declared module/package: backend.app.alembic.env

Evidence status: static_source

- backend/app/alembic/env.py

### backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py

Python source file backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py; declared module/package: backend.app.alembic.versions.1a31ce608336_add_cascade_delete_relationships

Evidence status: static_source

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py

### backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py

Python source file backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py; declared module/package: backend.app.alembic.versions.9c0a54914c78_add_max_length_for_string_varchar_

Evidence status: static_source

- backend/app/alembic/versions/9c0a54914c78_add_max_length_for_string_varchar_.py

### backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_model…

Python source file backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py; declared module/package: backend.app.alembic.versions.d98dd8ec85a3_edit_replace_id_integers_in_all_models_

Evidence status: static_source

- backend/app/alembic/versions/d98dd8ec85a3_edit_replace_id_integers_in_all_models_.py

### backend/app/alembic/versions/e2412789c190_initialize_models.py

Python source file backend/app/alembic/versions/e2412789c190_initialize_models.py; declared module/package: backend.app.alembic.versions.e2412789c190_initialize_models

Evidence status: static_source

- backend/app/alembic/versions/e2412789c190_initialize_models.py

### backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py

Python source file backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py; declared module/package: backend.app.alembic.versions.fe56fa70289e_add_created_at_to_user_and_item

Evidence status: static_source

- backend/app/alembic/versions/fe56fa70289e_add_created_at_to_user_and_item.py

### backend/app/api/main.py

Python source file backend/app/api/main.py; declared module/package: backend.app.api.main

Evidence status: static_source

- backend/app/api/main.py

### backend/app/api/routes/items.py

Python source file backend/app/api/routes/items.py; declared module/package: backend.app.api.routes.items

Evidence status: static_source

- backend/app/api/routes/items.py

### backend/app/api/routes/login.py

Python source file backend/app/api/routes/login.py; declared module/package: backend.app.api.routes.login

Evidence status: static_source

- backend/app/api/routes/login.py

### backend/app/api/routes/private.py

Python source file backend/app/api/routes/private.py; declared module/package: backend.app.api.routes.private

Evidence status: static_source

- backend/app/api/routes/private.py

### backend/app/api/routes/users.py

Python source file backend/app/api/routes/users.py; declared module/package: backend.app.api.routes.users

Evidence status: static_source

- backend/app/api/routes/users.py

### backend/app/api/routes/utils.py

Python source file backend/app/api/routes/utils.py; declared module/package: backend.app.api.routes.utils

Evidence status: static_source

- backend/app/api/routes/utils.py

### backend/app/core/config.py

Python source file backend/app/core/config.py; declared module/package: backend.app.core.config

Evidence status: static_source

- backend/app/core/config.py

### backend/app/core/db.py

Python source file backend/app/core/db.py; declared module/package: backend.app.core.db

Evidence status: static_source

- backend/app/core/db.py

### backend/app/core/security.py

Python source file backend/app/core/security.py; declared module/package: backend.app.core.security

Evidence status: static_source

- backend/app/core/security.py

### backend/app/crud.py

Python source file backend/app/crud.py; declared module/package: backend.app.crud

Evidence status: static_source

- backend/app/crud.py

### backend/app/initial_data.py

Python source file backend/app/initial_data.py; declared module/package: backend.app.initial_data

Evidence status: static_source

- backend/app/initial_data.py

### backend/app/main.py

Python source file backend/app/main.py; declared module/package: backend.app.main

Evidence status: static_source

- backend/app/main.py

### backend/app/models.py

Python source file backend/app/models.py; declared module/package: backend.app.models

Evidence status: static_source

- backend/app/models.py

### backend/app/utils.py

Python source file backend/app/utils.py; declared module/package: backend.app.utils

Evidence status: static_source

- backend/app/utils.py

### scripts/prepare_release.py

Python source file scripts/prepare_release.py; declared module/package: scripts.prepare_release

Evidence status: static_source

- scripts/prepare_release.py

### frontend/src/routes/_layout/admin.tsx

TypeScript source file frontend/src/routes/_layout/admin.tsx; declared module/package: admin

Evidence status: static_source

- frontend/src/routes/_layout/admin.tsx

### frontend/src/routes/_layout/items.tsx

TypeScript source file frontend/src/routes/_layout/items.tsx; declared module/package: items

Evidence status: static_source

- frontend/src/routes/_layout/items.tsx

### frontend/src/utils.ts

TypeScript source file frontend/src/utils.ts; declared module/package: utils

Evidence status: static_source

- frontend/src/utils.ts

### Relationships

- **backend/app/alembic/env.py → backend/app/alembic/env.py**: Call candidate ×2
  - backend/app/alembic/env.py:49
  - backend/app/alembic/env.py:67
- **backend/app/core/config.py → backend/app/core/config.py**: Call candidate ×3
  - backend/app/core/config.py:81
  - backend/app/core/config.py:83
  - backend/app/core/config.py:84
- **backend/app/crud.py → backend/app/crud.py**: Call candidate ×1
  - backend/app/crud.py:46
- **backend/app/initial_data.py → backend/app/initial_data.py**: Call candidate ×1
  - backend/app/initial_data.py:18
- **backend/app/utils.py → backend/app/utils.py**: Call candidate ×3
  - backend/app/utils.py:63
  - backend/app/utils.py:74
  - backend/app/utils.py:92
- **scripts/prepare_release.py → scripts/prepare_release.py**: Call candidate ×11
  - scripts/prepare_release.py:129
  - scripts/prepare_release.py:147
  - scripts/prepare_release.py:167
  - scripts/prepare_release.py:169
  - scripts/prepare_release.py:34
  - scripts/prepare_release.py:51
  - scripts/prepare_release.py:52
  - scripts/prepare_release.py:95
  - scripts/prepare_release.py:97
- **frontend/src/routes/_layout/admin.tsx → frontend/src/routes/_layout/admin.tsx**: Call candidate ×1
  - frontend/src/routes/_layout/admin.tsx:41
- **frontend/src/routes/_layout/items.tsx → frontend/src/routes/_layout/items.tsx**: Call candidate ×1
  - frontend/src/routes/_layout/items.tsx:32
- **frontend/src/utils.ts → frontend/src/utils.ts**: Call candidate ×1
  - frontend/src/utils.ts:18

## Function-level call graph — 1/48

All edges on this page are static observations or resolution candidates; arrows are not runtime order.

### config.get_section

Python · Unresolved call: config.get_section. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:65

### connectable.connect

Python · Unresolved call: connectable.connect. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:74

### context.begin_transaction

Python · Unresolved call: context.begin_transaction. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:54

### context.begin_transaction

Python · Unresolved call: context.begin_transaction. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:79

### context.configure

Python · Unresolved call: context.configure. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:50

### context.configure

Python · Unresolved call: context.configure. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:75

### context.run_migrations

Python · Unresolved call: context.run_migrations. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:80

### context.run_migrations

Python · Unresolved call: context.run_migrations. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:55

### engine_from_config

Python · Unresolved call: engine_from_config. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:68

### get_url

get_url — Python · function · backend/app/alembic/env.py

Evidence status: static_source

- backend/app/alembic/env.py:33–34

### run_migrations_offline

run_migrations_offline — Python · function · backend/app/alembic/env.py

Evidence status: static_source

- backend/app/alembic/env.py:37–55

### run_migrations_online

run_migrations_online — Python · function · backend/app/alembic/env.py

Evidence status: static_source

- backend/app/alembic/env.py:58–80

### str

Python · Unresolved call: str. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/env.py:34

### downgrade

downgrade — Python · function · backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py

Evidence status: static_source

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:30–36

### op.alter_column

Python · Unresolved call: op.alter_column. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:34

### op.alter_column

Python · Unresolved call: op.alter_column. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:22

### op.create_foreign_key

Python · Unresolved call: op.create_foreign_key. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:26

### op.create_foreign_key

Python · Unresolved call: op.create_foreign_key. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:33

### op.drop_constraint

Python · Unresolved call: op.drop_constraint. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:25

### op.drop_constraint

Python · Unresolved call: op.drop_constraint. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:32

### sa.UUID

Python · Unresolved call: sa.UUID. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:35

### sa.UUID

Python · Unresolved call: sa.UUID. This is not a confirmed target.

Evidence status: unresolved

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:23

### upgrade

upgrade — Python · function · backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py

Evidence status: static_source

- backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:20–26

### Relationships

- **get_url → str**: Unresolved call ×1
  - backend/app/alembic/env.py:34
- **run_migrations_offline → context.begin_transaction**: Unresolved call ×1
  - backend/app/alembic/env.py:54
- **run_migrations_offline → context.configure**: Unresolved call ×1
  - backend/app/alembic/env.py:50
- **run_migrations_offline → context.run_migrations**: Unresolved call ×1
  - backend/app/alembic/env.py:55
- **run_migrations_offline → get_url**: Call candidate ×1
  - backend/app/alembic/env.py:49
- **run_migrations_online → config.get_section**: Unresolved call ×1
  - backend/app/alembic/env.py:65
- **run_migrations_online → connectable.connect**: Unresolved call ×1
  - backend/app/alembic/env.py:74
- **run_migrations_online → context.begin_transaction**: Unresolved call ×1
  - backend/app/alembic/env.py:79
- **run_migrations_online → context.configure**: Unresolved call ×1
  - backend/app/alembic/env.py:75
- **run_migrations_online → context.run_migrations**: Unresolved call ×1
  - backend/app/alembic/env.py:80
- **run_migrations_online → engine_from_config**: Unresolved call ×1
  - backend/app/alembic/env.py:68
- **run_migrations_online → get_url**: Call candidate ×1
  - backend/app/alembic/env.py:67
- **downgrade → op.alter_column**: Unresolved call ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:34
- **downgrade → op.create_foreign_key**: Unresolved call ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:33
- **downgrade → op.drop_constraint**: Unresolved call ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:32
- **downgrade → sa.UUID**: Unresolved call ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:35
- **upgrade → op.alter_column**: Unresolved call ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:22
- **upgrade → op.create_foreign_key**: Unresolved call ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:26
- **upgrade → op.drop_constraint**: Unresolved call ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:25
- **upgrade → sa.UUID**: Unresolved call ×1
  - backend/app/alembic/versions/1a31ce608336_add_cascade_delete_relationships.py:23

