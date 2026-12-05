CREATE TABLE login_budget (
    bucket integer PRIMARY KEY CHECK (bucket BETWEEN 0 AND 65535),
    expires_at timestamptz NOT NULL,
    attempts integer NOT NULL CHECK (attempts BETWEEN 1 AND 10)
);
CREATE INDEX login_budget_expiry ON login_budget (expires_at);
