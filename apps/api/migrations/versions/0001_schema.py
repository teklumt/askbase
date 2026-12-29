"""Schema, app role and row-level security

Revision ID: 0001
Revises:
"""

from alembic import op
from psycopg import sql

from askbase.config import get_settings

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Every table here has a tenant_id column and gets the same isolation policy.
TENANT_TABLES = [
    "documents",
    "chunks",
    "products",
    "orders",
    "order_items",
    "conversations",
    "messages",
    "tickets",
    "pending_actions",
    "requests",
    "llm_calls",
    "response_cache",
    "api_keys",
]

TABLES = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE tenants (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug text NOT NULL UNIQUE,
    name text NOT NULL,
    monthly_token_budget bigint NOT NULL,
    -- Bumped whenever documents or the catalog change. Part of the response-cache key.
    kb_version bigint NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL,
    name text NOT NULL,
    password_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_email_key ON users (lower(email));

CREATE TABLE memberships (
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    role text NOT NULL CHECK (role IN ('owner', 'member')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id)
);

CREATE TABLE documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    title text NOT NULL,
    source_type text NOT NULL CHECK (source_type IN ('markdown', 'pdf', 'url')),
    -- Stable identity of the source: file name or URL. Re-uploading it replaces the document.
    source_key text NOT NULL,
    raw bytea,
    content_hash text,
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'processing', 'ready', 'failed')),
    error text,
    chunk_count int NOT NULL DEFAULT 0,
    flagged boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, source_key),
    UNIQUE (tenant_id, id)
);

CREATE TABLE chunks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL,
    document_id uuid NOT NULL,
    ord int NOT NULL,
    title text NOT NULL,
    heading text NOT NULL DEFAULT '',
    content text NOT NULL,
    token_count int NOT NULL,
    flagged boolean NOT NULL DEFAULT false,
    embedding vector(384) NOT NULL,
    tsv tsvector GENERATED ALWAYS AS (
        to_tsvector('english', title || ' ' || heading || ' ' || content)
    ) STORED,
    UNIQUE (tenant_id, document_id, ord),
    FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id) ON DELETE CASCADE
);
CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);

CREATE TABLE products (
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    sku text NOT NULL,
    name text NOT NULL,
    category text NOT NULL,
    brand text NOT NULL,
    description text NOT NULL DEFAULT '',
    specs jsonb NOT NULL DEFAULT '{}',
    price numeric(10, 2) NOT NULL CHECK (price >= 0),
    stock int NOT NULL CHECK (stock >= 0),
    PRIMARY KEY (tenant_id, sku)
);
CREATE INDEX products_category_idx ON products (tenant_id, category, price);

CREATE TABLE orders (
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    order_id text NOT NULL,
    customer_name text NOT NULL,
    customer_email text NOT NULL,
    status text NOT NULL,
    shipping_method text NOT NULL,
    tracking_number text,
    placed_on date NOT NULL,
    shipped_on date,
    delivered_on date,
    total numeric(10, 2) NOT NULL,
    PRIMARY KEY (tenant_id, order_id)
);

CREATE TABLE order_items (
    tenant_id uuid NOT NULL,
    order_id text NOT NULL,
    line int NOT NULL,
    sku text NOT NULL,
    name text NOT NULL,
    quantity int NOT NULL CHECK (quantity > 0),
    unit_price numeric(10, 2) NOT NULL,
    PRIMARY KEY (tenant_id, order_id, line),
    FOREIGN KEY (tenant_id, order_id) REFERENCES orders ON DELETE CASCADE
);

CREATE TABLE conversations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    title text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id)
);
CREATE INDEX conversations_user_idx ON conversations (tenant_id, user_id, updated_at DESC);

CREATE TABLE messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    role text NOT NULL CHECK (role IN ('user', 'assistant')),
    content text NOT NULL,
    result jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, conversation_id)
        REFERENCES conversations (tenant_id, id) ON DELETE CASCADE
);
CREATE INDEX messages_conversation_idx ON messages (conversation_id, id);

CREATE TABLE tickets (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    number bigint GENERATED ALWAYS AS IDENTITY,
    summary text NOT NULL,
    priority text NOT NULL CHECK (priority IN ('low', 'normal', 'high')),
    status text NOT NULL DEFAULT 'open',
    created_by uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id)
);

-- A write the agent proposed. Nothing happens until the user confirms it.
CREATE TABLE pending_actions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('create_ticket')),
    payload jsonb NOT NULL,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'confirmed', 'dismissed')),
    ticket_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, ticket_id) REFERENCES tickets (tenant_id, id)
);

CREATE TABLE requests (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    user_id uuid REFERENCES users ON DELETE SET NULL,
    question text NOT NULL,
    status text NOT NULL,
    model text NOT NULL,
    verified boolean NOT NULL DEFAULT false,
    cached boolean NOT NULL DEFAULT false,
    input_tokens int NOT NULL DEFAULT 0,
    output_tokens int NOT NULL DEFAULT 0,
    cost_usd numeric(12, 6) NOT NULL DEFAULT 0,
    latency_ms int NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX requests_time_idx ON requests (tenant_id, created_at);

CREATE TABLE llm_calls (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    request_id uuid NOT NULL,
    purpose text NOT NULL,
    provider text NOT NULL,
    model text NOT NULL,
    input_tokens int NOT NULL,
    output_tokens int NOT NULL,
    cache_read_tokens int NOT NULL,
    cache_write_tokens int NOT NULL,
    cost_usd numeric(12, 6) NOT NULL,
    latency_ms int NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX llm_calls_time_idx ON llm_calls (tenant_id, created_at);

CREATE TABLE response_cache (
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    key text NOT NULL,
    result jsonb NOT NULL,
    expires_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, key)
);

CREATE TABLE api_keys (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenants ON DELETE CASCADE,
    name text NOT NULL,
    prefix text NOT NULL,
    key_hash text NOT NULL UNIQUE,
    created_by uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_used_at timestamptz,
    revoked_at timestamptz
);
"""

# The app sets these two values at the start of each transaction (see askbase/db.py).
# When they are missing the functions return NULL, every policy is false, and queries
# return no rows. Forgetting to set the tenant fails closed.
CONTEXT = """
CREATE FUNCTION current_tenant() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.tenant_id', true), '')::uuid $$;

CREATE FUNCTION current_app_user() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$;
"""

# A few operations happen before a tenant is known (login, API keys) or need to look
# across tenants (the global spend cap). Each one is a narrow SECURITY DEFINER function
# instead of a hole in the policies.
FUNCTIONS = """
CREATE FUNCTION auth_find_login(p_email text)
RETURNS TABLE (user_id uuid, name text, password_hash text,
               tenant_id uuid, tenant_name text, role text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT u.id, u.name, u.password_hash, t.id, t.name, m.role
    FROM users u
    JOIN memberships m ON m.user_id = u.id
    JOIN tenants t ON t.id = m.tenant_id
    WHERE lower(u.email) = lower(p_email)
    ORDER BY m.created_at
$$;

CREATE FUNCTION auth_find_api_key(p_hash text)
RETURNS TABLE (key_id uuid, tenant_id uuid, tenant_name text, created_by uuid)
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    UPDATE api_keys k SET last_used_at = now()
    FROM tenants t
    WHERE k.key_hash = p_hash AND k.revoked_at IS NULL AND t.id = k.tenant_id
    RETURNING k.id, t.id, t.name, k.created_by
$$;

CREATE FUNCTION auth_create_org(p_email text, p_name text, p_hash text,
                                p_org text, p_slug text, p_budget bigint)
RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_user uuid; v_tenant uuid;
BEGIN
    INSERT INTO users (email, name, password_hash) VALUES (p_email, p_name, p_hash)
        RETURNING id INTO v_user;
    INSERT INTO tenants (slug, name, monthly_token_budget) VALUES (p_slug, p_org, p_budget)
        RETURNING id INTO v_tenant;
    INSERT INTO memberships (tenant_id, user_id, role) VALUES (v_tenant, v_user, 'owner');
    RETURN v_tenant;
END $$;

CREATE FUNCTION auth_add_member(p_email text, p_name text, p_hash text, p_role text)
RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_user uuid;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM memberships WHERE tenant_id = current_tenant()
                   AND user_id = current_app_user() AND role = 'owner') THEN
        RAISE EXCEPTION 'only an owner can add members' USING ERRCODE = '42501';
    END IF;
    -- An existing account is refused, so an owner can't pull someone else's login into
    -- their organization or learn anything about it.
    INSERT INTO users (email, name, password_hash) VALUES (p_email, p_name, p_hash)
        RETURNING id INTO v_user;
    INSERT INTO memberships (tenant_id, user_id, role)
        VALUES (current_tenant(), v_user, p_role);
    RETURN v_user;
END $$;

CREATE FUNCTION global_month_spend_usd() RETURNS numeric
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT coalesce(sum(cost_usd), 0) FROM llm_calls
    WHERE created_at >= date_trunc('month', now())
$$;
"""


def upgrade() -> None:
    op.execute(TABLES)
    op.execute(CONTEXT)
    op.execute(FUNCTIONS)

    connection = op.get_bind().connection.driver_connection
    exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = 'askbase_app'").fetchone()
    verb = "ALTER" if exists else "CREATE"
    connection.execute(
        sql.SQL(verb + " ROLE askbase_app LOGIN PASSWORD {} NOCREATEDB NOCREATEROLE").format(
            sql.Literal(get_settings().app_db_password)
        )
    )

    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = current_tenant()) WITH CHECK (tenant_id = current_tenant())"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO askbase_app")

    op.execute("""
        ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
        CREATE POLICY own_tenant ON tenants USING (id = current_tenant());
        GRANT SELECT, UPDATE (kb_version) ON tenants TO askbase_app;

        ALTER TABLE memberships ENABLE ROW LEVEL SECURITY;
        CREATE POLICY own_tenant ON memberships USING (tenant_id = current_tenant());
        GRANT SELECT ON memberships TO askbase_app;

        -- Password hashes are never readable by the app role; login goes through a function.
        ALTER TABLE users ENABLE ROW LEVEL SECURITY;
        CREATE POLICY same_tenant ON users USING (
            EXISTS (SELECT 1 FROM memberships m WHERE m.user_id = users.id)
        );
        GRANT SELECT (id, email, name, created_at) ON users TO askbase_app;

        REVOKE EXECUTE ON FUNCTION auth_find_login, auth_find_api_key, auth_create_org,
            auth_add_member, global_month_spend_usd FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION auth_find_login, auth_find_api_key, auth_create_org,
            auth_add_member, global_month_spend_usd TO askbase_app;
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE api_keys, response_cache, llm_calls, requests, pending_actions, tickets,
            messages, conversations, order_items, orders, products, chunks, documents,
            memberships, users, tenants CASCADE;
        DROP FUNCTION auth_find_login, auth_find_api_key, auth_create_org, auth_add_member,
            global_month_spend_usd, current_tenant, current_app_user;
        DROP OWNED BY askbase_app;
        DROP ROLE askbase_app;
    """)
