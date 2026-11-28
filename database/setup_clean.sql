CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE TYPE user_role AS ENUM ('crm_admin', 'sales_manager', 'sales_rep', 'marketing_user', 'support_user');
CREATE TYPE lead_status AS ENUM ('new', 'contacted', 'qualified', 'unqualified', 'converted');

CREATE TABLE organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE teams (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, name)
);

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    team_id UUID REFERENCES teams(id) ON DELETE SET NULL,
    email TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role user_role NOT NULL DEFAULT 'sales_rep',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_users_org_email ON users (organization_id, lower(email));

CREATE TABLE companies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    owner_id UUID NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    domain TEXT,
    industry TEXT,
    annual_revenue NUMERIC(15, 2) CHECK (annual_revenue >= 0),
    version INT NOT NULL DEFAULT 1,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE contacts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    owner_id UUID NOT NULL REFERENCES users(id),
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT,
    phone_e164 TEXT,
    version INT NOT NULL DEFAULT 1,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE contact_companies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    contact_id UUID NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    company_id UUID NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    job_title TEXT,
    role_type TEXT NOT NULL DEFAULT 'employee',
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (organization_id, contact_id, company_id)
);

CREATE TABLE leads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    owner_id UUID REFERENCES users(id),
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT,
    phone_e164 TEXT,
    company_name TEXT,
    source TEXT NOT NULL DEFAULT 'manual',
    status lead_status NOT NULL DEFAULT 'new',
    score INT NOT NULL DEFAULT 0 CHECK (score BETWEEN 0 AND 100),
    score_breakdown JSONB NOT NULL DEFAULT '[]'::jsonb,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pipelines (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (organization_id, name)
);

CREATE TABLE pipeline_stages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    pipeline_id UUID NOT NULL REFERENCES pipelines(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    stage_order INT NOT NULL,
    win_probability INT NOT NULL CHECK (win_probability BETWEEN 0 AND 100),
    is_closed_won BOOLEAN NOT NULL DEFAULT FALSE,
    is_closed_lost BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (pipeline_id, stage_order)
);

CREATE TABLE opportunities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    pipeline_id UUID NOT NULL REFERENCES pipelines(id),
    stage_id UUID NOT NULL REFERENCES pipeline_stages(id),
    company_id UUID NOT NULL REFERENCES companies(id),
    owner_id UUID NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    amount NUMERIC(15, 2) NOT NULL DEFAULT 0 CHECK (amount >= 0),
    expected_close_date DATE,
    closed_at TIMESTAMPTZ,
    forecast_category TEXT NOT NULL DEFAULT 'pipeline',
    margin_pct NUMERIC(5, 2),
    version INT NOT NULL DEFAULT 1,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE opportunity_team_members (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    opportunity_id UUID NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    member_role TEXT NOT NULL DEFAULT 'co_seller',
    access_level TEXT NOT NULL DEFAULT 'read_write',
    split_pct NUMERIC(5, 2) NOT NULL DEFAULT 0 CHECK (split_pct >= 0 AND split_pct <= 100),
    UNIQUE (opportunity_id, user_id)
);

CREATE TABLE activities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    entity_type TEXT NOT NULL,
    entity_id UUID NOT NULL,
    actor_id UUID NOT NULL REFERENCES users(id),
    activity_type TEXT NOT NULL,
    subject TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_logs (
    id BIGSERIAL PRIMARY KEY,
    organization_id UUID NOT NULL,
    actor_id UUID,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id UUID,
    before_state JSONB,
    after_state JSONB,
    request_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO organizations (id, name, slug) VALUES
('11111111-1111-1111-1111-111111111111', 'Acme Enterprise', 'acme-enterprise');

INSERT INTO teams (id, organization_id, name) VALUES
('22222222-2222-2222-2222-222222222222', '11111111-1111-1111-1111-111111111111', 'North America Enterprise');

INSERT INTO users (id, organization_id, team_id, email, password_hash, full_name, role) VALUES
('33333333-3333-3333-3333-333333333331', '11111111-1111-1111-1111-111111111111', '22222222-2222-2222-2222-222222222222', 'admin@acme.io', 'demo_hash', 'Priya Sharma (Admin)', 'crm_admin'),
('33333333-3333-3333-3333-333333333332', '11111111-1111-1111-1111-111111111111', '22222222-2222-2222-2222-222222222222', 'alex@acme.io', 'demo_hash', 'Alex Rivera (AE)', 'sales_rep'),
('33333333-3333-3333-3333-333333333333', '11111111-1111-1111-1111-111111111111', '22222222-2222-2222-2222-222222222222', 'maya@acme.io', 'demo_hash', 'Maya Chen (SE)', 'sales_rep');

INSERT INTO companies (id, organization_id, owner_id, name, domain, industry, annual_revenue) VALUES
('44444444-4444-4444-4444-444444444441', '11111111-1111-1111-1111-111111111111', '33333333-3333-3333-3333-333333333332', 'Northstar Logistics', 'northstar.io', 'Supply Chain', 45000000),
('44444444-4444-4444-4444-444444444442', '11111111-1111-1111-1111-111111111111', '33333333-3333-3333-3333-333333333332', 'Helios FinTech', 'heliosfin.com', 'Financial Services', 120000000),
('44444444-4444-4444-4444-444444444443', '11111111-1111-1111-1111-111111111111', '33333333-3333-3333-3333-333333333333', 'Vertex BioLabs', 'vertexbio.org', 'Biotech', 85000000);

INSERT INTO pipelines (id, organization_id, name, is_default) VALUES
('55555555-5555-5555-5555-555555555551', '11111111-1111-1111-1111-111111111111', 'Enterprise Sales Pipeline', TRUE);

INSERT INTO pipeline_stages (id, pipeline_id, name, stage_order, win_probability, is_closed_won, is_closed_lost) VALUES
('66666666-6666-6666-6666-666666666661', '55555555-5555-5555-5555-555555555551', 'Discovery', 1, 20, FALSE, FALSE),
('66666666-6666-6666-6666-666666666662', '55555555-5555-5555-5555-555555555551', 'Proposal', 2, 50, FALSE, FALSE),
('66666666-6666-6666-6666-666666666663', '55555555-5555-5555-5555-555555555551', 'Negotiation', 3, 80, FALSE, FALSE),
('66666666-6666-6666-6666-666666666664', '55555555-5555-5555-5555-555555555551', 'Closed Won', 4, 100, TRUE, FALSE);

INSERT INTO opportunities (id, organization_id, pipeline_id, stage_id, company_id, owner_id, title, amount, expected_close_date, closed_at, forecast_category, margin_pct) VALUES
('77777777-7777-7777-7777-777777777771', '11111111-1111-1111-1111-111111111111', '55555555-5555-5555-5555-555555555551', '66666666-6666-6666-6666-666666666661', '44444444-4444-4444-4444-444444444441', '33333333-3333-3333-3333-333333333332', 'Northstar Global Fleet CRM', 85000, CURRENT_DATE + 45, NULL, 'pipeline', 32.5),
('77777777-7777-7777-7777-777777777772', '11111111-1111-1111-1111-111111111111', '55555555-5555-5555-5555-555555555551', '66666666-6666-6666-6666-666666666662', '44444444-4444-4444-4444-444444444442', '33333333-3333-3333-3333-333333333332', 'Helios Multi-Region Expansion', 140000, CURRENT_DATE + 20, NULL, 'best_case', 41.0),
('77777777-7777-7777-7777-777777777773', '11111111-1111-1111-1111-111111111111', '55555555-5555-5555-5555-555555555551', '66666666-6666-6666-6666-666666666663', '44444444-4444-4444-4444-444444444443', '33333333-3333-3333-3333-333333333333', 'Vertex Lab Automation Suite', 210000, CURRENT_DATE + 10, NULL, 'commit', 38.0),
('77777777-7777-7777-7777-777777777774', '11111111-1111-1111-1111-111111111111', '55555555-5555-5555-5555-555555555551', '66666666-6666-6666-6666-666666666664', '44444444-4444-4444-4444-444444444441', '33333333-3333-3333-3333-333333333332', 'Northstar Pilot Phase 1', 60000, CURRENT_DATE - 15, now() - interval '15 days', 'closed', 35.0);

INSERT INTO leads (id, organization_id, owner_id, first_name, last_name, email, phone_e164, company_name, source, status, score) VALUES
('88888888-8888-8888-8888-888888888881', '11111111-1111-1111-1111-111111111111', '33333333-3333-3333-3333-333333333332', 'Elena', 'Vance', 'elena@orbitalcloud.io', '+14155550199', 'Orbital Cloud', 'demo_request', 'qualified', 95),
('88888888-8888-8888-8888-888888888882', '11111111-1111-1111-1111-111111111111', '33333333-3333-3333-3333-333333333333', 'Marcus', 'Cole', 'marcus@kinetix.ai', '+14155550142', 'Kinetix AI', 'pricing_page', 'contacted', 80);
