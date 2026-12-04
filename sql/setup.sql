-- =====================================================================================
-- FlowViz Studio — Snowflake setup
-- Creates: FLOWVIZ_DB.APP (project + theme tables), an X-Small auto-suspending warehouse,
-- an owner role for the Streamlit app and a viewer role, plus the caller grants that let the
-- app read *the viewer's own* data under restricted caller's rights.
-- Review and run as ACCOUNTADMIN (or a role with CREATE DATABASE / ROLE / WAREHOUSE and
-- MANAGE CALLER GRANTS). Idempotent: safe to re-run.
-- =====================================================================================
USE ROLE ACCOUNTADMIN;

-- ---------- roles --------------------------------------------------------------------
CREATE ROLE IF NOT EXISTS FLOWVIZ_APP_OWNER COMMENT = 'Owns the FlowViz Studio Streamlit app and its storage tables';
CREATE ROLE IF NOT EXISTS FLOWVIZ_USER      COMMENT = 'Can open FlowViz Studio';
GRANT ROLE FLOWVIZ_APP_OWNER TO ROLE SYSADMIN;
GRANT ROLE FLOWVIZ_USER      TO ROLE SYSADMIN;

-- ---------- compute (smallest size, suspends after 60 s idle) -------------------------
CREATE WAREHOUSE IF NOT EXISTS FLOWVIZ_WH
  WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE
  COMMENT = 'FlowViz Studio queries (project storage, Snowflake data source)';
GRANT USAGE ON WAREHOUSE FLOWVIZ_WH TO ROLE FLOWVIZ_APP_OWNER;
GRANT USAGE ON WAREHOUSE FLOWVIZ_WH TO ROLE FLOWVIZ_USER;

-- Container runtime: the app runs on the account's Streamlit compute pool.
GRANT USAGE ON COMPUTE POOL SYSTEM_COMPUTE_POOL_CPU TO ROLE FLOWVIZ_APP_OWNER;
-- Python packages (plotly, networkx, ...) come from Snowflake's built-in PyPI mirror — no outbound internet / EAI.
GRANT DATABASE ROLE SNOWFLAKE.PYPI_REPOSITORY_USER TO ROLE FLOWVIZ_APP_OWNER;

-- ---------- storage ------------------------------------------------------------------
CREATE DATABASE IF NOT EXISTS FLOWVIZ_DB COMMENT = 'FlowViz Studio';
CREATE SCHEMA IF NOT EXISTS FLOWVIZ_DB.APP WITH MANAGED ACCESS;
GRANT OWNERSHIP ON DATABASE FLOWVIZ_DB TO ROLE FLOWVIZ_APP_OWNER COPY CURRENT GRANTS;
GRANT OWNERSHIP ON SCHEMA FLOWVIZ_DB.APP TO ROLE FLOWVIZ_APP_OWNER COPY CURRENT GRANTS;

USE ROLE FLOWVIZ_APP_OWNER;
USE WAREHOUSE FLOWVIZ_WH;

CREATE TABLE IF NOT EXISTS FLOWVIZ_DB.APP.PROJECTS (
  PROJECT_ID      STRING        NOT NULL PRIMARY KEY,
  OWNER           STRING        NOT NULL COMMENT 'CURRENT_USER() of the viewer, resolved via restricted caller''s rights',
  NAME            STRING        NOT NULL,
  DESCRIPTION     STRING,
  CHART_TYPE      STRING        NOT NULL,
  CONFIG          VARIANT       NOT NULL COMMENT 'mapping, transforms, options, style',
  DATA            VARIANT                COMMENT 'optional embedded dataset {columns, kinds, rows}',
  DATA_REF        VARIANT                COMMENT 'sample id / Snowflake table reference / none',
  THUMBNAIL       STRING                 COMMENT 'data: URI PNG preview',
  SCHEMA_VERSION  NUMBER(5,0)   NOT NULL DEFAULT 1,
  CREATED_AT      TIMESTAMP_TZ  NOT NULL,
  UPDATED_AT      TIMESTAMP_TZ  NOT NULL
) CHANGE_TRACKING = FALSE COMMENT = 'FlowViz Studio projects (one row per project, scoped by OWNER)';

CREATE TABLE IF NOT EXISTS FLOWVIZ_DB.APP.THEMES (
  OWNER       STRING NOT NULL,
  NAME        STRING NOT NULL,
  STYLE       VARIANT NOT NULL,
  UPDATED_AT  TIMESTAMP_TZ NOT NULL DEFAULT CURRENT_TIMESTAMP(),
  PRIMARY KEY (OWNER, NAME)
) COMMENT = 'FlowViz Studio saved color/typography themes';

-- Viewers get no privileges on these tables: they can only reach them through the app, which adds
-- OWNER = <verified viewer> (from restricted caller's rights) to every statement.

-- ---------- app access for viewers ----------------------------------------------------
-- After deploying (see docs/DEPLOYMENT.md):
--   GRANT USAGE ON DATABASE FLOWVIZ_DB TO ROLE FLOWVIZ_USER;
--   GRANT USAGE ON SCHEMA FLOWVIZ_DB.APP TO ROLE FLOWVIZ_USER;
--   GRANT USAGE ON STREAMLIT FLOWVIZ_DB.APP.FLOWVIZ_STUDIO TO ROLE FLOWVIZ_USER;
--   GRANT ROLE FLOWVIZ_USER TO USER <user>;

-- ---------- restricted caller's rights (Snowflake data source) -------------------------
-- The app identifies viewers with CURRENT_USER() (needs no caller grant). To let viewers browse
-- and chart *their own* tables, allow the app to use these caller privileges. The viewer still
-- needs the underlying privileges themselves; caller grants only cap what the app may use.
USE ROLE ACCOUNTADMIN;
GRANT INHERITED CALLER USAGE ON ALL DATABASES IN ACCOUNT TO ROLE FLOWVIZ_APP_OWNER;
GRANT INHERITED CALLER USAGE ON ALL SCHEMAS IN ACCOUNT TO ROLE FLOWVIZ_APP_OWNER;
GRANT INHERITED CALLER SELECT ON ALL TABLES IN ACCOUNT TO ROLE FLOWVIZ_APP_OWNER;
GRANT INHERITED CALLER SELECT ON ALL VIEWS IN ACCOUNT TO ROLE FLOWVIZ_APP_OWNER;
GRANT CALLER USAGE ON WAREHOUSE FLOWVIZ_WH TO ROLE FLOWVIZ_APP_OWNER;
-- To restrict the data source to specific databases, replace the IN ACCOUNT grants above with e.g.:
--   GRANT INHERITED CALLER SELECT ON ALL TABLES IN DATABASE SALES_DB TO ROLE FLOWVIZ_APP_OWNER;
