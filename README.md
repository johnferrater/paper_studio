# Paper Studio

A research workspace for students, teachers and advisers: plan projects,
collect sources, write chapters and get feedback.

## Stack

Django 5.2 · MySQL 8 · plain CSS design system (no build step)

## Getting started

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Copy `.env` values (secret key, database credentials, optional
`OPENAI_API_KEY` for the writing assistant) before running the server.

## Tests

```bash
python manage.py test --settings=config.settings_test
```

The test settings use an isolated in-memory SQLite database, so the
development database is never touched.

## Database

The data model, relationships, constraints, indexes and migrations are
documented in [`docs/DATABASE.md`](docs/DATABASE.md).

```bash
python manage.py sync_project_relations   # repair leader/supervision records
```

## Layout

| Path | Contents |
|---|---|
| `apps/` | Django apps: accounts, research, sources, citations, writing, collaboration, supervision, notifications, assistant, analytics, core |
| `templates/` | shared layouts and partials (`partials/` holds the design-system building blocks) |
| `static/css/app.css` | the design system (tokens, components, responsive rules) |
| `docs/DATABASE.md` | database reference and ERD |
