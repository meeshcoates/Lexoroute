-- bootstrap.sql — run ONCE by the migration role (owner) after create_all().
-- Applied by: python -m app.scripts.provision
-- Idempotent: uses IF NOT EXISTS / CREATE OR REPLACE / DROP POLICY IF EXISTS.
-- NEVER run as app_login (it has no DDL privileges).

-- ============================================================
-- Custom roles
-- ============================================================

DO $$
BEGIN
    -- app_login is the LOGIN role the backend connects as (NOINHERIT NOBYPASSRLS).
    -- Password must be set separately: ALTER ROLE app_login PASSWORD '...';
    -- DATABASE_URL must use this role, not postgres (postgres is superuser → bypasses RLS).
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_login') THEN
        CREATE ROLE app_login LOGIN NOINHERIT NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_authenticated') THEN
        CREATE ROLE app_authenticated NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_public') THEN
        CREATE ROLE app_public NOLOGIN;
    END IF;
END$$;

-- Ensure correct attributes regardless of how/when the role was first created.
-- (Fixes any prior creation as NOLOGIN that would prevent the backend from connecting.)
ALTER ROLE app_login LOGIN NOINHERIT NOBYPASSRLS;

-- app_login can SET LOCAL ROLE into the two functional roles.
GRANT app_authenticated TO app_login WITH SET TRUE;
GRANT app_public        TO app_login WITH SET TRUE;

-- ============================================================
-- Schema usage
-- ============================================================

GRANT USAGE ON SCHEMA public TO app_login, app_authenticated, app_public;

-- ============================================================
-- Revoke PostgREST surface from Supabase built-in roles
-- (keeps the auto-exposed Data API closed for our tables)
-- ============================================================

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['profiles', 'stories', 'daily_usage', 'feedback', 'comic_books', 'story_stars'] LOOP
        EXECUTE format('REVOKE ALL ON %I FROM anon, authenticated', t);
    END LOOP;
END$$;

-- ============================================================
-- Enable + Force RLS on every app table
-- ============================================================

ALTER TABLE profiles    ENABLE ROW LEVEL SECURITY;
ALTER TABLE profiles    FORCE  ROW LEVEL SECURITY;
ALTER TABLE stories     ENABLE ROW LEVEL SECURITY;
ALTER TABLE stories     FORCE  ROW LEVEL SECURITY;
ALTER TABLE daily_usage ENABLE ROW LEVEL SECURITY;
ALTER TABLE daily_usage FORCE  ROW LEVEL SECURITY;
ALTER TABLE feedback    ENABLE ROW LEVEL SECURITY;
ALTER TABLE feedback    FORCE  ROW LEVEL SECURITY;
ALTER TABLE comic_books  ENABLE ROW LEVEL SECURITY;
ALTER TABLE comic_books  FORCE  ROW LEVEL SECURITY;
ALTER TABLE story_stars  ENABLE ROW LEVEL SECURITY;
ALTER TABLE story_stars  FORCE  ROW LEVEL SECURITY;

-- Free-tier stories that have passed moderation are public by invariant.
-- Pending free rows may exist when moderation fails closed, but an approved
-- free story cannot later be flipped private.
ALTER TABLE stories
    DROP CONSTRAINT IF EXISTS stories_free_approved_public_chk;
ALTER TABLE stories
    ADD CONSTRAINT stories_free_approved_public_chk
    CHECK (tier <> 'free' OR moderation_status <> 'approved' OR is_public = true);

-- ============================================================
-- Grants on tables to custom roles
-- ============================================================

-- profiles — authenticated owner only
GRANT SELECT, INSERT, UPDATE ON profiles TO app_authenticated;

-- stories — authenticated full CRUD; public column-scoped SELECT on approved rows
GRANT SELECT, INSERT, UPDATE, DELETE ON stories TO app_authenticated;
GRANT SELECT (id, word, lang, source, title, beats, prose, created_at)
    ON stories TO app_public;

-- daily_usage schema migration: add 'kind' column if it doesn't exist yet.
-- On a fresh DB, create_all() already has the column; on an existing DB this adds it.
ALTER TABLE daily_usage
    ADD COLUMN IF NOT EXISTS kind VARCHAR(20) NOT NULL DEFAULT 'story';

-- Older deployments created daily_usage with PRIMARY KEY (owner_id, day).
-- The quota upsert now targets (owner_id, day, kind), so repair the primary key
-- in-place; create_all() cannot alter constraints on existing tables.
DO $$
DECLARE
    pk_name text;
    pk_cols text[];
BEGIN
    SELECT c.conname, array_agg(a.attname ORDER BY key_cols.ordinality)
      INTO pk_name, pk_cols
      FROM pg_constraint c
      JOIN unnest(c.conkey) WITH ORDINALITY AS key_cols(attnum, ordinality)
        ON true
      JOIN pg_attribute a
        ON a.attrelid = c.conrelid
       AND a.attnum = key_cols.attnum
     WHERE c.conrelid = 'daily_usage'::regclass
       AND c.contype = 'p'
     GROUP BY c.conname;

    IF pk_name IS NULL THEN
        ALTER TABLE daily_usage
            ADD CONSTRAINT daily_usage_pkey PRIMARY KEY (owner_id, day, kind);
    ELSIF pk_cols <> ARRAY['owner_id', 'day', 'kind'] THEN
        EXECUTE format('ALTER TABLE daily_usage DROP CONSTRAINT %I', pk_name);
        ALTER TABLE daily_usage
            ADD CONSTRAINT daily_usage_pkey PRIMARY KEY (owner_id, day, kind);
    END IF;
END$$;

-- daily_usage — authenticated owner only (INSERT + UPDATE + SELECT needed for atomic upsert)
GRANT SELECT, INSERT, UPDATE ON daily_usage TO app_authenticated;

-- feedback — authenticated users (RLS restricts further)
GRANT SELECT, INSERT ON feedback TO app_authenticated;

-- comic_books — private owner-only derivative artifacts
GRANT SELECT, INSERT, DELETE ON comic_books TO app_authenticated;

GRANT SELECT, INSERT, DELETE ON story_stars TO app_authenticated;
GRANT SELECT (story_id) ON story_stars TO app_public;

-- ============================================================
-- RLS Policies
-- ============================================================

-- ------ profiles ------

DROP POLICY IF EXISTS profiles_owner ON profiles;
CREATE POLICY profiles_owner ON profiles
    TO app_authenticated
    USING      (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

-- ------ stories ------

DROP POLICY IF EXISTS stories_public_read ON stories;
CREATE POLICY stories_public_read ON stories
    FOR SELECT
    TO app_public
    USING (is_public = true AND moderation_status = 'approved');

DROP POLICY IF EXISTS stories_auth_read ON stories;
CREATE POLICY stories_auth_read ON stories
    FOR SELECT
    TO app_authenticated
    USING (
        (is_public = true AND moderation_status = 'approved')
        OR owner_id = auth.uid()
    );

DROP POLICY IF EXISTS stories_auth_insert ON stories;
CREATE POLICY stories_auth_insert ON stories
    FOR INSERT
    TO app_authenticated
    WITH CHECK (owner_id = auth.uid());

DROP POLICY IF EXISTS stories_auth_update ON stories;
CREATE POLICY stories_auth_update ON stories
    FOR UPDATE
    TO app_authenticated
    USING      (owner_id = auth.uid())
    WITH CHECK (owner_id = auth.uid());

DROP POLICY IF EXISTS stories_auth_delete ON stories;
CREATE POLICY stories_auth_delete ON stories
    FOR DELETE
    TO app_authenticated
    USING (owner_id = auth.uid());

-- ------ daily_usage ------

DROP POLICY IF EXISTS daily_usage_owner ON daily_usage;
CREATE POLICY daily_usage_owner ON daily_usage
    TO app_authenticated
    USING      (owner_id = auth.uid())
    WITH CHECK (owner_id = auth.uid());

-- ------ feedback ------

-- SELECT: the feedback author or the story owner can see it.
DROP POLICY IF EXISTS feedback_read ON feedback;
CREATE POLICY feedback_read ON feedback
    FOR SELECT
    TO app_authenticated
    USING (
        user_id = auth.uid()
        OR EXISTS (
            SELECT 1 FROM stories s
            WHERE s.id = feedback.story_id
              AND s.owner_id = auth.uid()
        )
    );

-- INSERT: authenticated user, and the target story must be visible to them.
DROP POLICY IF EXISTS feedback_insert ON feedback;
CREATE POLICY feedback_insert ON feedback
    FOR INSERT
    TO app_authenticated
    WITH CHECK (
        user_id = auth.uid()
        AND EXISTS (
            SELECT 1 FROM stories s
            WHERE s.id = story_id
              AND (
                  (s.is_public = true AND s.moderation_status = 'approved')
                  OR s.owner_id = auth.uid()
              )
        )
    );

-- ------ comic_books ------

DROP POLICY IF EXISTS comic_books_owner ON comic_books;
CREATE POLICY comic_books_owner ON comic_books
    TO app_authenticated
    USING      (owner_id = auth.uid())
    WITH CHECK (owner_id = auth.uid());

-- ------ story_stars ------

DROP POLICY IF EXISTS story_stars_public_read ON story_stars;
CREATE POLICY story_stars_public_read ON story_stars
    FOR SELECT
    TO app_public
    USING (true);

-- Authenticated users can see their own stars and count stars on visible stories.
DROP POLICY IF EXISTS story_stars_auth_read ON story_stars;
CREATE POLICY story_stars_auth_read ON story_stars
    FOR SELECT
    TO app_authenticated
    USING (
        user_id = auth.uid()
        OR EXISTS (
            SELECT 1 FROM stories s
            WHERE s.id = story_stars.story_id
              AND (
                  (s.is_public = true AND s.moderation_status = 'approved')
                  OR s.owner_id = auth.uid()
              )
        )
    );

-- Only star public approved stories; one row per (story, user).
DROP POLICY IF EXISTS story_stars_insert ON story_stars;
CREATE POLICY story_stars_insert ON story_stars
    FOR INSERT
    TO app_authenticated
    WITH CHECK (
        user_id = auth.uid()
        AND EXISTS (
            SELECT 1 FROM stories s
            WHERE s.id = story_id
              AND s.is_public = true
              AND s.moderation_status = 'approved'
        )
    );

-- Users can only remove their own stars.
DROP POLICY IF EXISTS story_stars_delete ON story_stars;
CREATE POLICY story_stars_delete ON story_stars
    FOR DELETE
    TO app_authenticated
    USING (user_id = auth.uid());

-- ============================================================
-- updated_at trigger
-- ============================================================

CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS stories_updated_at ON stories;
CREATE TRIGGER stories_updated_at
    BEFORE UPDATE ON stories
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS comic_books_updated_at ON comic_books;
CREATE TRIGGER comic_books_updated_at
    BEFORE UPDATE ON comic_books
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ============================================================
-- Indexes
-- ============================================================

CREATE INDEX IF NOT EXISTS stories_owner_idx
    ON stories (owner_id);

CREATE INDEX IF NOT EXISTS stories_gallery_idx
    ON stories (is_public, moderation_status, created_at DESC)
    WHERE is_public = true AND moderation_status = 'approved';

CREATE INDEX IF NOT EXISTS feedback_story_idx
    ON feedback (story_id);

DROP INDEX IF EXISTS daily_usage_owner_day_idx;

CREATE INDEX IF NOT EXISTS comic_books_owner_idx
    ON comic_books (owner_id);

CREATE INDEX IF NOT EXISTS comic_books_story_idx
    ON comic_books (story_id);

CREATE INDEX IF NOT EXISTS story_stars_story_idx
    ON story_stars (story_id);
