PRAGMA foreign_keys = ON;

CREATE TABLE metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL CHECK (json_valid(value))
) WITHOUT ROWID;

CREATE TABLE seasons (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    game_version TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT
) WITHOUT ROWID;

CREATE TABLE categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    group_name TEXT NOT NULL,
    description TEXT NOT NULL,
    sort_order INTEGER NOT NULL
) WITHOUT ROWID;

CREATE TABLE sources (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('official','community','client')),
    revision TEXT,
    checked_on TEXT NOT NULL
) WITHOUT ROWID;

CREATE TABLE entries (
    id TEXT PRIMARY KEY,
    season_id TEXT NOT NULL REFERENCES seasons(id),
    category_id TEXT NOT NULL REFERENCES categories(id),
    name TEXT NOT NULL,
    summary TEXT,
    verification TEXT NOT NULL CHECK (verification IN ('official','community','pending','mixed','client')),
    game_version TEXT,
    properties TEXT NOT NULL CHECK (json_valid(properties)),
    aliases TEXT NOT NULL CHECK (json_valid(aliases)),
    UNIQUE (season_id, category_id, id)
) WITHOUT ROWID;

CREATE INDEX entries_lookup ON entries(season_id, category_id, name);

CREATE TABLE entry_sources (
    entry_id TEXT NOT NULL REFERENCES entries(id),
    source_id TEXT NOT NULL REFERENCES sources(id),
    locator TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (entry_id, source_id, locator)
) WITHOUT ROWID;

CREATE TABLE facts (
    entry_id TEXT NOT NULL REFERENCES entries(id),
    sort_order INTEGER NOT NULL,
    label TEXT NOT NULL,
    value TEXT NOT NULL CHECK (json_valid(value)),
    source_id TEXT NOT NULL REFERENCES sources(id),
    locator TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (entry_id, sort_order)
) WITHOUT ROWID;

CREATE TABLE relations (
    entry_id TEXT NOT NULL REFERENCES entries(id),
    target_id TEXT NOT NULL REFERENCES entries(id),
    relation_type TEXT NOT NULL,
    PRIMARY KEY (entry_id, target_id, relation_type)
) WITHOUT ROWID;

CREATE INDEX relations_reverse ON relations(target_id, relation_type);

CREATE TABLE coverage (
    season_id TEXT NOT NULL REFERENCES seasons(id),
    category_id TEXT NOT NULL REFERENCES categories(id),
    scope TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('indexed','partial','pending')),
    note TEXT NOT NULL,
    done TEXT NOT NULL,
    todo TEXT NOT NULL,
    PRIMARY KEY (season_id, category_id, scope)
) WITHOUT ROWID;
