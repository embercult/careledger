"""Pipeline: pages, words, patients, reports, facts, review items, audit log, LLM cache and call log.

Frozen SQL (see 0001). The audit log is append-only by trigger (decision 051).

Revision ID: 0002
"""
from alembic import op

revision = "0002"
down_revision = "0001"

UPGRADE = r"""
ALTER TABLE steps ADD COLUMN deferrals INTEGER DEFAULT '0' NOT NULL;
CREATE INDEX ix_step_attempts_step ON step_attempts (step_id);
CREATE TYPE word_source AS ENUM ('text_layer', 'ocr');
CREATE TYPE fact_status AS ENUM ('extracted', 'auto_accepted', 'needs_review', 'verified', 'rejected', 'superseded', 'suppressed_duplicate');
CREATE TYPE review_kind AS ENUM ('fact', 'patient');
CREATE TABLE pages (
    id BIGSERIAL NOT NULL,
    document_id UUID NOT NULL,
    page_no INTEGER NOT NULL,
    image_ref TEXT NOT NULL,
    width_px INTEGER NOT NULL,
    height_px INTEGER NOT NULL,
    rotation INTEGER DEFAULT '0' NOT NULL,
    word_source word_source,
    text_layer_ok BOOLEAN,
    PRIMARY KEY (id),
    CONSTRAINT uq_pages_document_page UNIQUE (document_id, page_no),
    FOREIGN KEY(document_id) REFERENCES documents (id)
);
CREATE TABLE words (
    id BIGSERIAL NOT NULL,
    page_id BIGINT NOT NULL,
    word_id TEXT NOT NULL,
    text TEXT NOT NULL,
    norm_text TEXT NOT NULL,
    x0 FLOAT NOT NULL,
    y0 FLOAT NOT NULL,
    x1 FLOAT NOT NULL,
    y1 FLOAT NOT NULL,
    angle FLOAT DEFAULT '0' NOT NULL,
    ocr_confidence FLOAT,
    PRIMARY KEY (id),
    CONSTRAINT uq_words_page_word UNIQUE (page_id, word_id),
    FOREIGN KEY(page_id) REFERENCES pages (id)
);
CREATE TABLE patients (
    id SERIAL NOT NULL,
    display_name TEXT NOT NULL,
    name_variants TEXT[] DEFAULT '{}' NOT NULL,
    sex TEXT,
    birth_year INTEGER,
    PRIMARY KEY (id),
    UNIQUE (display_name)
);
CREATE TABLE reports (
    id UUID NOT NULL,
    document_id UUID NOT NULL,
    patient_id INTEGER,
    lab_name TEXT,
    collection_date DATE,
    report_date DATE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(document_id) REFERENCES documents (id),
    FOREIGN KEY(patient_id) REFERENCES patients (id)
);
CREATE TABLE report_pages (
    report_id UUID NOT NULL,
    page_id BIGINT NOT NULL,
    ord INTEGER NOT NULL,
    CONSTRAINT pk_report_pages PRIMARY KEY (report_id, page_id),
    FOREIGN KEY(report_id) REFERENCES reports (id),
    FOREIGN KEY(page_id) REFERENCES pages (id)
);
CREATE TABLE facts (
    id UUID NOT NULL,
    report_id UUID NOT NULL,
    page_id BIGINT NOT NULL,
    row_index INTEGER NOT NULL,
    label_raw TEXT NOT NULL,
    value_raw TEXT NOT NULL,
    unit_raw TEXT,
    range_raw TEXT,
    flag_raw TEXT,
    label_text TEXT,
    unit_text TEXT,
    provenance JSONB NOT NULL,
    read_a JSONB NOT NULL,
    gates JSONB NOT NULL,
    status fact_status NOT NULL,
    supersedes UUID,
    reviewed_by INTEGER,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    version INTEGER DEFAULT '1' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(report_id) REFERENCES reports (id),
    FOREIGN KEY(page_id) REFERENCES pages (id),
    FOREIGN KEY(supersedes) REFERENCES facts (id),
    FOREIGN KEY(reviewed_by) REFERENCES users (id)
);
CREATE TABLE review_items (
    id BIGSERIAL NOT NULL,
    kind review_kind NOT NULL,
    fact_id UUID,
    report_id UUID,
    reason TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    resolved_by INTEGER,
    resolved_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(fact_id) REFERENCES facts (id),
    FOREIGN KEY(report_id) REFERENCES reports (id),
    FOREIGN KEY(resolved_by) REFERENCES users (id)
);
CREATE TABLE audit_events (
    id BIGSERIAL NOT NULL,
    ts TIMESTAMP WITH TIME ZONE NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_ref TEXT NOT NULL,
    document_id UUID,
    before_hmac TEXT,
    after_hmac TEXT,
    reason TEXT,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL,
    PRIMARY KEY (id)
);
CREATE TABLE llm_cache (
    key TEXT NOT NULL,
    document_id UUID NOT NULL,
    response JSONB NOT NULL,
    model TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (key)
);
CREATE TABLE llm_calls (
    id BIGSERIAL NOT NULL,
    step_attempt_id BIGINT,
    document_id UUID NOT NULL,
    page_no INTEGER NOT NULL,
    model TEXT NOT NULL,
    cache_hit BOOLEAN NOT NULL,
    latency_s FLOAT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    finish_reason TEXT,
    outcome TEXT NOT NULL,
    error TEXT,
    ts TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(step_attempt_id) REFERENCES step_attempts (id)
);
CREATE INDEX ix_facts_report ON facts (report_id);
CREATE INDEX ix_review_items_open ON review_items (id) WHERE resolved_at IS NULL;
CREATE UNIQUE INDEX uq_reports_document ON reports (document_id);

CREATE FUNCTION audit_events_refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_events is append-only (% refused)', TG_OP;
END $$;
CREATE TRIGGER audit_events_append_only BEFORE UPDATE OR DELETE ON audit_events
    FOR EACH ROW EXECUTE FUNCTION audit_events_refuse_change();
CREATE TRIGGER audit_events_no_truncate BEFORE TRUNCATE ON audit_events
    FOR EACH STATEMENT EXECUTE FUNCTION audit_events_refuse_change();

INSERT INTO patients (display_name, name_variants, sex, birth_year) VALUES
    ('Sushila Devi', '{"Sushila Devi","Mrs. Sushila Devi","SUSHILA DEVI"}', 'F', 1958),
    ('Ramesh Kumar', '{"Ramesh Kumar","Mr. Ramesh Kumar","RAMESH KUMAR"}', 'M', 1954);
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute("DROP TABLE llm_calls, llm_cache, audit_events, review_items, facts, report_pages, reports, "
               "patients, words, pages; DROP FUNCTION audit_events_refuse_change(); "
               "DROP TYPE review_kind, fact_status, word_source; DROP INDEX ix_step_attempts_step; "
               "ALTER TABLE steps DROP COLUMN deferrals;")
