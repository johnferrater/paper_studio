# Paper Studio — Database Design

This document describes the database layer of Paper Studio: the tables, their
relationships, the constraints that protect them, the indexes that keep the
application fast, and the migrations that build them.

- Engine: **MySQL 8** (development), Django ORM with an SQLite fallback for
  the test suite.
- ORM: **Django 5.2** (`AbstractUser` based custom user model).
- Every table is created by a migration — the schema is never edited by hand.

---

## 1. Entity Relationship Diagram

```mermaid
erDiagram
    USER ||--o{ PROJECT : "owns"
    USER ||--o{ PROJECT : "advises"
    USER ||--o{ PROJECT_MEMBERSHIP : "joins"
    USER ||--o{ CHAPTER_DRAFT : "authors"
    USER ||--o{ CHAPTER_REVIEW : "reviews"
    USER ||--o{ NOTIFICATION : "receives"
    USER ||--o{ ASSISTANT_MESSAGE : "sends"
    USER ||--o{ SUPERVISION : "teacher"
    USER ||--o{ SUPERVISION : "student"

    PROJECT ||--o{ CHAPTER : "contains"
    PROJECT ||--o{ SOURCE : "collects"
    PROJECT ||--o{ CITATION : "cites"
    PROJECT ||--o{ PROJECT_MEMBERSHIP : "team"
    PROJECT ||--o{ SUPERVISION : "supervised in"
    PROJECT ||--o{ ASSISTANT_MESSAGE : "thread"

    CHAPTER ||--o{ CHAPTER_DRAFT : "versions"
    CHAPTER ||--o{ CHAPTER_REVIEW : "receives"
    CHAPTER_DRAFT o|--o{ CHAPTER_REVIEW : "reviewed version"

    SOURCE ||--o{ CITATION : "formatted as"
```

### Relationship summary

| Relationship | Cardinality | Implementation |
|---|---|---|
| User → Project (owner) | 1:N | `Project.owner` FK, `CASCADE` |
| User → Project (adviser) | 1:N | `Project.adviser` FK, `SET_NULL`, limited to teachers |
| Project ↔ User (team) | N:M | `ProjectMembership` with a `role` (LEADER / MEMBER) |
| Project → Chapter | 1:N | `Chapter.project` FK, `CASCADE` |
| Project → Source | 1:N | `Source.project` FK, `CASCADE` |
| Project → Citation | 1:N | `Citation.project` FK, `CASCADE` |
| Project → Supervision | 1:N | `Supervision.project` FK, `SET_NULL` (history survives) |
| Project → AssistantMessage | 1:N | `AssistantMessage.project` FK, `CASCADE` |
| Chapter → ChapterDraft | 1:N | `ChapterDraft.chapter` FK, `CASCADE` (versions) |
| Chapter → ChapterReview | 1:N | `ChapterReview.chapter` FK, `CASCADE` |
| ChapterDraft → ChapterReview | 1:N | `ChapterReview.draft` FK, `SET_NULL` (reviewed version) |
| Source → Citation | 1:N | `Citation.source` FK, `CASCADE` |
| User → Notification | 1:N | `Notification.recipient` FK, `CASCADE` |

---

## 2. Tables

### `accounts_user` — people and roles

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `username` | VARCHAR(150) | unique |
| `email` | VARCHAR(254) | **unique, nullable** — `NULL` = no address |
| `password` | VARCHAR(128) | hashed |
| `first_name` / `last_name` | VARCHAR(150) | |
| `role` | VARCHAR(20) | `STUDENT` / `TEACHER` / `ADMIN` |
| `is_active` / `is_staff` / `is_superuser` | BOOLEAN | Django defaults |
| `date_joined` / `last_login` | DATETIME | |

Inherits the Django auth tables (`auth_group`, `auth_permission`,
`accounts_user_groups`, `accounts_user_user_permissions`).

> **Why a nullable unique email?** MySQL cannot express "unique when the
> column is not empty". A nullable column with a plain unique index gives the
> same guarantee: `NULL` may repeat, a real address may not. Accounts without
> an address store `NULL` (the model normalises `""` on save).

### `research_project` — a research paper

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `title` | VARCHAR(255) | required |
| `abstract` | TEXT | optional |
| `owner_id` | BIGINT FK → `accounts_user` | `CASCADE`, required |
| `adviser_id` | BIGINT FK → `accounts_user` | `SET_NULL`, nullable, teachers only |
| `status` | VARCHAR(20) | `DRAFT`, `IN_PROGRESS`, `FOR_REVIEW`, `APPROVED`, `ARCHIVED` |
| `deadline` | DATE | nullable |
| `created_at` / `updated_at` | DATETIME | auto |

Indexes: `status`, `deadline`, `(owner, -updated_at)`.

### `research_chapter` — one chapter of a project

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `project_id` | BIGINT FK → `research_project` | `CASCADE` |
| `number` | POSITIVE INT | `CHECK (number >= 1)` |
| `title` | VARCHAR(255) | required |
| `status` | VARCHAR(20) | `DRAFT`, `FOR_REVIEW`, `APPROVED`, `REVISION` |
| `created_at` / `updated_at` | DATETIME | auto |

Constraints: `UNIQUE (project_id, number)` — one chapter number per project.
Indexes: `(project, status)`, `(status)`.

### `sources_source` — a reference in the library

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `project_id` | BIGINT FK → `research_project` | `CASCADE` |
| `title` / `authors` | VARCHAR(255) | required |
| `year` | SMALLINT | nullable, `CHECK (year >= 1500)`, never in the future |
| `source_type` | VARCHAR(20) | `BOOK`, `JOURNAL`, `WEBSITE`, `REPORT`, `THESIS` |
| `publisher` | VARCHAR(255) | optional |
| `url` | VARCHAR(200) | optional |
| `doi` | VARCHAR(255) | **nullable**, `UNIQUE (project_id, doi)` |
| `notes` | TEXT | optional |
| `created_by_id` | BIGINT FK → `accounts_user` | `SET_NULL` |
| `created_at` / `updated_at` | DATETIME | auto |

### `citations_citation` — a formatted reference

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `project_id` | BIGINT FK → `research_project` | `CASCADE` |
| `source_id` | BIGINT FK → `sources_source` | `CASCADE` |
| `style` | VARCHAR(10) | `APA` / `MLA` |
| `formatted_text` | TEXT | generated on save, refreshed when the source changes |
| `created_by_id` | BIGINT FK → `accounts_user` | `SET_NULL` |
| `created_at` / `updated_at` | DATETIME | auto |

Constraint: `UNIQUE (source_id, style)` — one citation per source and style.

### `writing_chapterdraft` — a saved version of a chapter

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `chapter_id` | BIGINT FK → `research_chapter` | `CASCADE` |
| `author_id` | BIGINT FK → `accounts_user` | `SET_NULL`, nullable |
| `content` | TEXT | the chapter text |
| `version` | POSITIVE INT | `CHECK (version >= 1)`, `UNIQUE (chapter_id, version)` |
| `is_submitted` | BOOLEAN | submitted for review |
| `submitted_at` | DATETIME | nullable |
| `created_at` / `updated_at` | DATETIME | auto |

Every save appends a **new version**; earlier versions are never overwritten.
Index: `(chapter, -version)`.

### `writing_chapterreview` — adviser feedback

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `chapter_id` | BIGINT FK → `research_chapter` | `CASCADE` |
| `draft_id` | BIGINT FK → `writing_chapterdraft` | `SET_NULL`, the reviewed version |
| `reviewer_id` | BIGINT FK → `accounts_user` | `SET_NULL`, nullable |
| `decision` | VARCHAR(20) | `APPROVED` / `REVISION` |
| `feedback` | TEXT | optional |
| `created_at` | DATETIME | auto |

### `collaboration_projectmembership` — the project team

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `project_id` | BIGINT FK → `research_project` | `CASCADE` |
| `user_id` | BIGINT FK → `accounts_user` | `CASCADE` |
| `role` | VARCHAR(10) | `LEADER` (the owner) / `MEMBER` |
| `joined_at` | DATETIME | auto |

Constraint: `UNIQUE (project_id, user_id)`.
The project owner always holds the single `LEADER` membership — created and
maintained automatically (see *Automation* below).

### `supervision_supervision` — teacher/student pairings

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `teacher_id` | BIGINT FK → `accounts_user` | `CASCADE`, teachers only |
| `student_id` | BIGINT FK → `accounts_user` | `CASCADE`, students only |
| `project_id` | BIGINT FK → `research_project` | `SET_NULL`, nullable |
| `status` | VARCHAR(20) | `ACTIVE` / `COMPLETED` |
| `created_at` / `updated_at` | DATETIME | auto |

Constraint: `UNIQUE (teacher_id, student_id, project_id)`.
A pairing is `ACTIVE` while the project has an adviser and the student is on
the team; it becomes `COMPLETED` when the adviser is removed or the student
leaves.

### `notifications_notification`

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `recipient_id` | BIGINT FK → `accounts_user` | `CASCADE` |
| `message` | VARCHAR(255) | required |
| `url` | VARCHAR(255) | internal path, optional |
| `is_read` | BOOLEAN | default `False` |
| `created_at` / `updated_at` | DATETIME | auto |

Indexes: `(recipient, is_read)` for the unread badge, `(recipient, -created_at)`
for the list.

### `assistant_assistantmessage`

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT PK | |
| `project_id` | BIGINT FK → `research_project` | `CASCADE` |
| `user_id` | BIGINT FK → `accounts_user` | `SET_NULL`, nullable |
| `role` | VARCHAR(20) | `user` / `assistant` |
| `content` | TEXT | required |
| `created_at` | DATETIME | auto |

Index: `(project, user, created_at)` for chat history.

---

## 3. Automation (signals and services)

| Trigger | Effect | Code |
|---|---|---|
| Project saved | Owner gets the `LEADER` membership; supervisions are synced | `apps/core/signals.py` |
| Membership saved | Supervision created for the new team member | `apps/core/signals.py` |
| Membership deleted | Supervision closed (`COMPLETED`) | `apps/core/signals.py` |
| Source saved | Every citation of that source is re-formatted | `apps/citations/signals.py` |

Services:

- `apps/supervision/services.py`
  - `sync_project_supervision(project)` — create/refresh/close pairings.
  - `close_supervision(project, student_id)` — close one pairing.
  - `sync_all_supervisions()` — rebuild every pairing.
- `apps/core/management/commands/sync_project_relations.py` — repair legacy
  projects (`python manage.py sync_project_relations`).

---

## 4. Deletion rules

| Deleted row | Effect |
|---|---|
| Project | Chapters, sources, citations, memberships, drafts, reviews and assistant messages are removed. Supervision rows are kept with `project = NULL` (history). |
| Chapter | Its draft versions and reviews are removed. |
| Source | Its citations are removed. |
| User | Notifications are removed. Drafts, reviews and assistant messages are kept with a `NULL` author so the work is not lost. Projects owned by the user are removed with them. |

---

## 5. Authentication

`apps/accounts/backends.py` provides `UsernameOrEmailBackend`, which accepts
either the username or the email address. It is listed first in
`AUTHENTICATION_BACKENDS`:

```python
AUTHENTICATION_BACKENDS = [
    "apps.accounts.backends.UsernameOrEmailBackend",
    "django.contrib.auth.backends.ModelBackend",
]
```

Because more than one backend is configured, `django.contrib.auth.login()` must
name a backend explicitly — the registration view passes
`settings.AUTHENTICATION_BACKENDS[0]`.

---

## 6. Migrations

| App | Migration | Purpose |
|---|---|---|
| accounts | `0003_resolve_duplicate_emails` | data migration: give duplicate addresses a numbered variant |
| accounts | `0004_user_unique_email_when_set` | conditional unique constraint (ignored by MySQL) |
| accounts | `0005_user_email_unique_null` | nullable unique email index for every engine |
| research | `0002_chapter_..._and_more` | project/chapter indexes + `number >= 1` check |
| sources | `0002_source_...` | `updated_at`, year check, indexes |
| sources | `0003_source_doi_unique_null` | nullable DOI + `UNIQUE (project, doi)` |
| citations | `0002_citation_...` | `updated_at`, `UNIQUE (source, style)`, index |
| writing | `0004_alter_chapterdraft_options_...` | draft versioning constraints, review → draft link |
| collaboration | `0002_projectmembership_...` | membership indexes |
| supervision | `0002_supervision_...` | `updated_at`, indexes |
| notifications | `0002_notification_...` | `updated_at`, unread indexes |
| assistant | `0002_alter_assistantmessage_user_and_more` | `SET_NULL` author, index |
| core | `0001_backfill_project_relations` | data migration: leader memberships + supervisions for existing projects |

All migrations are additive: no table was dropped and no row was deleted.

Useful commands:

```bash
python manage.py makemigrations --check --dry-run   # schema and models in sync?
python manage.py migrate                            # apply
python manage.py showmigrations                     # what is applied?
python manage.py sync_project_relations             # repair project relations
```

---

## 7. Testing

The database layer is covered by `apps/core/tests_database.py` (constraints,
cascades, signals, versioning, authentication) in addition to the existing
page and workflow tests.

```bash
python manage.py test --settings=config.settings_test
```

The test settings use an in-memory SQLite database and the fast MD5 password
hasher so the suite runs in seconds. `config/settings_test.py` never touches
the MySQL development database.

---

## 8. Django Admin

Every model is registered with search, filters and (where useful) autocomplete
and inlines:

| Model | Admin features |
|---|---|
| User | role filter, search by name/email, date hierarchy |
| Project | status/deadline filters, adviser & owner autocomplete, chapter/membership/supervision inlines |
| Chapter | status/project filters, project autocomplete |
| Source | type filters, DOI search, project autocomplete |
| Citation | style filters, source/project autocomplete, formatted text readonly |
| ChapterDraft | submitted filter, version readonly, chapter/author autocomplete |
| ChapterReview | decision filter, chapter/draft/reviewer autocomplete |
| ProjectMembership | role filters, user/project autocomplete |
| Supervision | status and teacher/student filters, autocomplete |
| Notification | read filter, date hierarchy, recipient autocomplete |
| AssistantMessage | role filter, project/user autocomplete |

---

## 9. Backups

A dump of the development database is stored in `backups/` (git-ignored):

```bash
mysqldump --host=127.0.0.1 --user=paper_user --password --single-transaction \
          --no-tablespaces --databases paper_studio > backups/paper_studio_$(date +%F).sql
```
