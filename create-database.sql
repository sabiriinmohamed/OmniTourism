-- Run ONCE in pgAdmin as user postgres. OmniEducation is not touched.
-- IMPORTANT: run each statement SEPARATELY (select one line, press F5),
-- because CREATE DATABASE cannot run inside a transaction block.

-- Step 1:
CREATE USER omnitourism WITH PASSWORD 'omnitourism' CREATEDB;

-- Step 2:
CREATE DATABASE omnitourism OWNER omnitourism;