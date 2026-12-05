CREATE TABLE accounts (
    id uuid PRIMARY KEY,
    username varchar(32) NOT NULL UNIQUE,
    password_hash bytea NOT NULL CHECK (octet_length(password_hash) = 48),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    token_hash bytea PRIMARY KEY CHECK (octet_length(token_hash) = 32),
    user_id uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);
CREATE INDEX sessions_owner ON sessions (user_id, created_at);
CREATE INDEX sessions_expiry ON sessions (expires_at);

CREATE TABLE assessment_history (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    kind varchar(8) NOT NULL CHECK (kind IN ('text', 'url')),
    band varchar(8) NOT NULL CHECK (band IN ('low', 'review', 'high')),
    version varchar(32) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX history_owner ON assessment_history (user_id, created_at DESC, id DESC);
CREATE INDEX history_expiry ON assessment_history (created_at);
