# Deploying FlowViz Studio to Snowflake

## 1. Prerequisites

* A role able to run `sql/setup.sql` (ACCOUNTADMIN, or a role with CREATE DATABASE/ROLE/WAREHOUSE
  and MANAGE CALLER GRANTS).
* Streamlit in Snowflake **container runtime** (`SYSTEM$ST_CONTAINER_RUNTIME_PY3_11`) and a compute
  pool (this account's default is `SYSTEM_COMPUTE_POOL_CPU`).
* Snowflake CLI ≥ 3.14 for `snow streamlit deploy` (or use the Snowsight/SQL path in step 3b).

## 2. Create the storage, roles and grants

Review, then run `sql/setup.sql`. It creates:

| Object | Purpose |
| --- | --- |
| `FLOWVIZ_APP_OWNER` role | owns the app and its tables |
| `FLOWVIZ_USER` role | grants viewers access to the app |
| `FLOWVIZ_WH` (X-Small, auto-suspend 60 s) | query warehouse |
| `FLOWVIZ_DB.APP.PROJECTS`, `THEMES` | per-user project/theme storage (VARIANT) |
| `SNOWFLAKE.PYPI_REPOSITORY_USER` database role | install pinned packages from Snowflake's PyPI mirror (no internet egress) |
| caller grants | let the app use the *viewer's* USAGE/SELECT privileges for the Snowflake data source |

Narrow the `INHERITED CALLER … IN ACCOUNT` grants to specific databases if you prefer.

## 3a. Deploy with the Snowflake CLI

```bash
snow streamlit deploy flowviz_studio --replace --role FLOWVIZ_APP_OWNER --connection <conn>
snow sql -f sql/post_deploy.sql --connection <conn>     # attaches the PyPI artifact repository, grants viewer access
snow sql -q "SHOW STREAMLITS LIKE 'FLOWVIZ_STUDIO' IN SCHEMA FLOWVIZ_DB.APP" --connection <conn>
```

`snowflake.yml` targets `FLOWVIZ_DB.APP.FLOWVIZ_STUDIO`, warehouse `FLOWVIZ_WH`, compute pool
`SYSTEM_COMPUTE_POOL_CPU` and ships `streamlit_app.py`, `pyproject.toml`, `.streamlit/config.toml`,
`app_pages/` and `flowviz/` (including the bundled map and thumbnails).

## 3b. Deploy with SQL only

```sql
USE ROLE FLOWVIZ_APP_OWNER;
CREATE STAGE IF NOT EXISTS FLOWVIZ_DB.APP.SRC;
-- upload the project files keeping their folders, e.g. from SnowSQL / the connector:
--   PUT file://streamlit_app.py @FLOWVIZ_DB.APP.SRC AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
--   PUT file://flowviz/*.py     @FLOWVIZ_DB.APP.SRC/flowviz AUTO_COMPRESS=FALSE OVERWRITE=TRUE;   (repeat per folder)
CREATE OR REPLACE STREAMLIT FLOWVIZ_DB.APP.FLOWVIZ_STUDIO
  FROM '@FLOWVIZ_DB.APP.SRC'
  MAIN_FILE = 'streamlit_app.py'
  QUERY_WAREHOUSE = FLOWVIZ_WH
  RUNTIME_NAME = 'SYSTEM$ST_CONTAINER_RUNTIME_PY3_11'
  COMPUTE_POOL = SYSTEM_COMPUTE_POOL_CPU
  ARTIFACT_REPOSITORIES = (snowflake.snowpark.pypi_shared_repository)
  TITLE = 'FlowViz Studio';
```

Then run the grants in `sql/post_deploy.sql`.

## 4. Give users access

```sql
GRANT ROLE FLOWVIZ_USER TO USER <user>;
```

Viewers need no privileges on the project tables. Their identity is taken from a restricted
caller's-rights session (`CURRENT_USER()`); if that cannot be established the app disables
saving rather than falling back to a shared identity.

## 5. Verify

1. Open the app (Snowsight → Projects → Streamlit → FLOWVIZ_STUDIO). The sidebar should show
   *Identity source: caller's rights*.
2. Save a project, reopen it, and confirm a second user cannot see it.
3. Open *Export*: if server-side images are unavailable, the dialog says so and explains the
   browser-side alternative (see COMPATIBILITY.md).

## Costs (estimates, confirm against Snowflake's current credit consumption table)

* **App container**: one node on `SYSTEM_COMPUTE_POOL_CPU` (`CPU_X64_S`) while the app is in use;
  the pool auto-suspends after 600 s idle. Billed at the compute-pool rate for that instance family.
* **Warehouse `FLOWVIZ_WH`** (X-Small, 1 credit/hour while running): only resumes for project storage
  and Snowflake-source queries; suspends after 60 s idle. Typical use is a few minutes per day.
* **Storage**: projects are small JSON documents (configuration + optional data up to 8 MB each).
* No Cortex AI calls, external API calls or external network access are used.

## Local development against Snowflake

Run `sql/setup.sql`, then `SNOWFLAKE_DEFAULT_CONNECTION_NAME=<conn> streamlit run streamlit_app.py`.
Locally there is no caller's-rights connection, so the identity is your connection's user.
Without Snowflake (or with `FLOWVIZ_OFFLINE=1`) projects are stored in `~/.flowviz/` per OS user.
