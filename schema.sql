CREATE TABLE IF NOT EXISTS repo_files (
    id BIGSERIAL PRIMARY KEY,
    repo TEXT NOT NULL,
    file_path TEXT NOT NULL,
    sha TEXT NOT NULL,
    status TEXT DEFAULT 'pending',
    last_error TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (repo, file_path)
);

CREATE TABLE IF NOT EXISTS files (
    id UUID PRIMARY KEY,
    repo TEXT,
    commit_sha TEXT,
    file_path TEXT,
    language TEXT,
    file_type TEXT,
    namespace TEXT,
    loc INTEGER
);

CREATE TABLE IF NOT EXISTS types (
    id BIGSERIAL PRIMARY KEY,
    file_id UUID REFERENCES files(id) ON DELETE CASCADE,

    type_name TEXT NOT NULL,
    type_kind TEXT NOT NULL,

    -- Raw parsed base list (syntax-level truth)
    base_types TEXT[],

    -- Semantic interpretation
    extends TEXT,
    implements TEXT[]
);

CREATE TABLE IF NOT EXISTS methods (
    id BIGSERIAL PRIMARY KEY,
    file_id UUID REFERENCES files(id) ON DELETE CASCADE,
    method_name TEXT,
    declaring_type TEXT,
    parameters JSONB,
    return_type TEXT,
    is_async BOOLEAN
);

CREATE TABLE IF NOT EXISTS imports (
    id BIGSERIAL PRIMARY KEY,
    file_id UUID REFERENCES files(id) ON DELETE CASCADE,
    import_name TEXT
);

CREATE TABLE IF NOT EXISTS type_usage (
    id BIGSERIAL PRIMARY KEY,
    file_id UUID REFERENCES files(id) ON DELETE CASCADE,
    type_name TEXT
);
