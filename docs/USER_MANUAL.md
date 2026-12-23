# EKIP User Manual

How to sign in, set up your organization, and use the Enterprise Knowledge Intelligence Platform (EKIP) to ask questions about your own documents.

This manual assumes the platform is already running locally. If it isn't, follow the Quickstart in the main [README](../README.md) first.

---

## Contents

1. [Key ideas: users, organizations and roles](#1-key-ideas-users-organizations-and-roles)
2. [Addresses you will use](#2-addresses-you-will-use)
3. [First-time setup](#3-first-time-setup)
4. [Signing in and out](#4-signing-in-and-out)
5. [Working in the app](#5-working-in-the-app)
6. [Managing your organization and members](#6-managing-your-organization-and-members)
7. [Roles and permissions](#7-roles-and-permissions)
8. [Using the API directly](#8-using-the-api-directly)
9. [Limits](#9-limits)
10. [Troubleshooting](#10-troubleshooting)

---

## 1. Key ideas: users, organizations and roles

EKIP is **multi-tenant**: several separate organizations share one installation, and none of them can see another's data.

| Term | What it means |
|---|---|
| **User** | A person with a login (email + password). A user belongs to no organization until one is created or they are added to one. |
| **Organization (tenant)** | A workspace that owns knowledge bases, documents, conversations and audit logs. Everything you see is scoped to the organization you are working in. |
| **Membership** | Links a user to an organization with a **role**. One user can belong to several organizations and have a different role in each. |
| **Role** | What the user may do inside that organization: `org_admin`, `kb_admin`, `editor` or `viewer` (see [section 7](#7-roles-and-permissions)). |
| **Knowledge base (KB)** | A collection of documents inside an organization. You ask questions against a knowledge base. |

**There are no default logins.** The platform starts with no users and no organizations. Every login is one you register yourself.

How access is checked: when you sign in you get a token that proves *who you are*. Each request also carries the **active organization's ID**, and the server checks your membership in that organization on every request. If an admin removes you from an organization, you lose access immediately, even if you are still signed in.

---

## 2. Addresses you will use

| What | Address | Login |
|---|---|---|
| **Web app** | http://localhost:4200 | Your registered email + password |
| API documentation (interactive) | http://localhost:8000/api/v1/docs | Paste an access token into **Authorize** (see [section 3](#step-2-create-your-organization)) |
| MinIO console (file storage) | http://localhost:9001 | `S3_ACCESS_KEY` / `S3_SECRET_KEY` from `.env` |
| Grafana (dashboards) | http://localhost:3000 | `admin` / `ekip_grafana_admin` |
| Prometheus (metrics) | http://localhost:9090 | none |
| Kafka UI (only if started with `--profile devtools`) | http://localhost:8080 | none |

Only the first two are for everyday use. The rest are for whoever runs the platform.

---

## 3. First-time setup

Do these steps once, in order. Step 2 currently has to be done through the API documentation page because the web app has no "create organization" screen yet.

### Step 1: Register your account

1. Open http://localhost:4200 and choose **Register organization**.
2. Enter your full name, an organization name, your email and a password (at least 8 characters).
3. Submit. You are registered and signed in.

> The **Organization Name** field on this form is not used yet: registering creates only your user account, not an organization. Do step 2 next.

### Step 2: Create your organization

The person who creates an organization automatically becomes its **org_admin**.

1. Open http://localhost:8000/api/v1/docs.
2. Get an access token: find **POST /api/v1/auth/login** under *Authentication*, click **Try it out**, send
   ```json
   { "email": "you@example.com", "password": "YourPassword1" }
   ```
   and copy the `access_token` value from the response (the long text between the quotes).
3. Click **Authorize** (top right), paste the token into the *Value* box, then click **Authorize** and **Close**. The token is valid for 60 minutes; repeat these two steps when requests start returning `401`.
4. Find **POST /api/v1/organizations** under *Organizations*, click **Try it out**, and send:
   ```json
   { "name": "Acme Corp", "description": "Our company workspace" }
   ```
   The name must be 3–100 characters.
5. You should get a `201` response. Note the `id` in the response; that is your organization ID.

### Step 3: Reload the web app

Go back to http://localhost:4200 and refresh the page (or sign out and back in). The app loads your organizations and makes the first one active. Its name now appears in the header and on the dashboard.

### Step 4: Invite your team (optional)

See [Adding a member](#adding-a-member). Each person must register their own account first (step 1); you then add them to your organization with a role.

---

## 4. Signing in and out

- **Sign in:** open http://localhost:4200/login and enter your email and password. Emails are not case-sensitive.
- **Session length:** you stay signed in for 60 minutes of token lifetime; the app renews the session automatically for up to 7 days. After that, sign in again. (These times are set by `ACCESS_TOKEN_EXPIRE_MINUTES` and `REFRESH_TOKEN_EXPIRE_DAYS` in `.env`.)
- **Sign out:** click the logout icon next to your name in the header.
- **Wrong password:** the message is always "Invalid email or password". The app does not say which one was wrong, on purpose.
- **Forgotten password:** there is no self-service reset yet. Ask whoever runs the platform.

### Switching organizations

If you belong to more than one organization, choose the one you want to work in from the organization menu in the header. Everything you see afterwards (knowledge bases, documents, chats) belongs to that organization. The app remembers your choice in this browser.

---

## 5. Working in the app

The left-hand menu has these sections.

### Dashboard

An overview of the active organization: its name, identifier and activity.

### Knowledge Bases

A knowledge base groups related documents, for example "HR Policies" or "Product Manuals".

- **Create:** give it a name (2–100 characters) and an optional description. Defaults for embedding, chunking and retrieval are fine for most uses.
- **Open** a knowledge base to see its documents and settings.
- **Edit / delete:** change its name, description or settings, or delete it. Deleting removes its documents from search.

Requires `kb_admin` or `org_admin` to create, edit or delete.

### Documents

1. Choose **Upload Document**, pick the knowledge base, and select a file.
2. Accepted types: **PDF, DOCX, TXT, CSV, MD**, up to **50 MB** each.
3. The document is processed in the background: text is extracted, split into passages, and indexed. Its status changes as it moves through these steps. Wait until it is shown as finished before asking questions about it; large files take longer.
4. You can delete a document to remove it from the knowledge base and from search.

Requires `editor` or higher to upload or delete.

### Chat

Ask questions in plain language and get answers drawn from your documents, with the sources they came from.

1. Start a **new conversation**.
2. Pick the **knowledge base** to ask against.
3. Type your question. The answer appears as it is generated.
4. Use 👍 / 👎 on an answer to give feedback.

Past conversations are listed on the left; open one to continue it or delete it. Every role, including `viewer`, can chat.

**Tips for good answers:** ask specific questions, use the words your documents use, and ask one thing at a time. If the answer says it could not find the information, the documents probably don't contain it, or they have not finished processing.

### Playground

Shows the raw passages the system finds for a query, without generating an answer. Use it to check whether a document was indexed and why an answer did or did not use it. Requires `kb_admin` or higher in the API.

---

## 6. Managing your organization and members

These actions currently need the API documentation page (http://localhost:8000/api/v1/docs), signed in through **Authorize** as described in [section 3](#step-2-create-your-organization). Requests that act on an organization take its ID in the path.

### Adding a member

Requires `org_admin`.

1. The person registers their own account first.
2. Call **POST /api/v1/organizations/{organization_id}/members** with:
   ```json
   { "email": "colleague@example.com", "role": "editor" }
   ```
   `role` is one of `org_admin`, `kb_admin`, `editor`, `viewer`. If you leave it out, the member gets `viewer`.

Errors you may see: *"is not registered"* means the person must register first; *"already a member"* means they are already in this organization.

### Other member tasks

| Task | Request | Needs |
|---|---|---|
| List members | `GET /api/v1/organizations/{organization_id}/members` | `kb_admin` or higher |
| Change a member's role | `PUT /api/v1/organizations/{organization_id}/members/{user_id}` with `{ "role": "kb_admin" }` | `org_admin` |
| Remove a member | `DELETE /api/v1/organizations/{organization_id}/members/{user_id}` | `org_admin` |
| Rename / describe the organization | `PUT /api/v1/organizations/{organization_id}` | `org_admin` |
| List your organizations | `GET /api/v1/organizations` | any member |

No one can be given the `super_admin` role through these requests.

### Your own profile

`GET /api/v1/auth/me` shows your account; `PUT /api/v1/auth/me` changes your display name.

---

## 7. Roles and permissions

Each role includes everything the roles below it can do.

| Can… | org_admin | kb_admin | editor | viewer |
|---|:-:|:-:|:-:|:-:|
| See the organization | ✅ | ✅ | ✅ | ✅ |
| View knowledge bases and documents | ✅ | ✅ | ✅ | ✅ |
| Ask questions (chat) | ✅ | ✅ | ✅ | ✅ |
| Upload and delete documents | ✅ | ✅ | ✅ | |
| See the member list | ✅ | ✅ | | |
| Create, edit, delete knowledge bases | ✅ | ✅ | | |
| Reprocess documents | ✅ | ✅ | | |
| Use the retrieval playground | ✅ | ✅ | | |
| Run and view evaluations | ✅ | ✅ | | |
| Add, remove members and change roles | ✅ | | | |
| Edit organization settings | ✅ | | | |
| View audit logs and usage | ✅ | | | |
| Manage data governance (retention, purge) | ✅ | | | |

A fifth role, **super_admin**, has every permission across the platform. It cannot be assigned through the app or the API; it is reserved for platform operators.

**Choosing roles:** give most people `viewer` (ask questions only) or `editor` (also maintain documents). Keep `kb_admin` for whoever owns the knowledge bases, and `org_admin` for one or two administrators.

> The role shown in the web app header may read "viewer" even for administrators; the API does not yet send your role with the organization list. Your real permissions are always checked by the server.

---

## 8. Using the API directly

Everything in the app can also be done through the API, which is useful for scripts and integrations. The interactive documentation at http://localhost:8000/api/v1/docs lists every request.

1. **Sign in:** `POST /api/v1/auth/login` with `{ "email": "...", "password": "..." }`. The response contains an `access_token` and a `refresh_token`.
2. **Send the token** on every request: `Authorization: Bearer <access_token>`.
3. **Choose the organization** for requests that don't have it in the path (knowledge bases, documents, chat, retrieval, evaluation, audit, governance): add the header `X-Organization-ID: <organization id>`.
4. **Renew** with `POST /api/v1/auth/refresh` when the access token expires, and **sign out** with `POST /api/v1/auth/logout`.

Example with curl (on Windows PowerShell, type `curl.exe` instead of `curl`):

```bash
# Sign in
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"YourPassword1"}'

# List knowledge bases in an organization
curl http://localhost:8000/api/v1/knowledge-bases \
  -H "Authorization: Bearer <access_token>" \
  -H "X-Organization-ID: <organization id>"
```

Every response has the same shape: `success` (true/false), `data` (the result) and `error` (a `code` and `message` when something went wrong).

See [API_REFERENCE.md](API_REFERENCE.md) for the full list of requests.

---

## 9. Limits

Defaults for a new organization on the free plan:

| Limit | Default |
|---|---|
| Knowledge bases per organization | 10 |
| Documents per knowledge base | 1,000 |
| File size | 50 MB |
| File types | PDF, DOCX, TXT, CSV, MD |
| Password length | 8–128 characters |
| Display name | 2–100 characters |
| Organization name | 3–100 characters |

---

## 10. Troubleshooting

| Problem | What to do |
|---|---|
| "Invalid email or password" | Check the email and password. If you never registered, register first. |
| Pages are empty, or show "X-Organization-ID header is required" or "not an active member of organization" | You have no organization yet, or none is selected. Create one ([section 3, step 2](#step-2-create-your-organization)) or ask an admin to add you, then refresh the app. |
| "Your role … does not have the required permission" | Your role in this organization doesn't allow that action. Ask an `org_admin` to change your role. |
| "User with email … is not registered" when adding a member | The person must register their own account first. |
| A document stays in processing | Large files take longer. If it never finishes, the platform operator should check the document and embedding workers (`docker compose logs ekip-doc-worker ekip-embed-worker`). |
| Chat says it can't find the answer | Make sure you selected the right knowledge base and its documents have finished processing. Use the Playground to see what the search finds. |
| Everything fails, or the login page shows a server error | The API may be down. The operator should run `docker compose ps` and check `docker compose logs ekip-api`. |
| Signed out unexpectedly | Your session expired (after 7 days at most) or you signed out elsewhere. Sign in again. |
