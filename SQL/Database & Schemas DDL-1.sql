/*
============================================================
Create Database and Schemas
============================================================

Script Purpose:
    This script creates a new database named 'FAERS_DataWarehouse' after checking if it already exists.
    If the database exists, it is dropped and recreated. Additionally, the script sets up three schemas
    within the database: 'bronze', 'silver', and 'gold'.

WARNING:
    Running this script will drop the entire 'FAERS_DataWarehouse' database if it exists.
    All data in the database will be permanently deleted. Proceed with caution
    and ensure you have proper backups before running this script.
*/

USE master;
GO

-- 1) Drop the 'FAERS_DataWarehouse' database
IF EXISTS (SELECT 1 FROM sys.databases WHERE NAME = 'FAERS_DataWarehouse')
BEGIN
	ALTER DATABASE FAERS_DataWarehouse SET SINGLE_USER WITH ROLLBACK IMMEDIATE
	DROP DATABASE FAERS_DataWarehouse
END;

-- 2) Create the 'FAERS_DataWarehouse' database
CREATE DATABASE FAERS_DataWarehouse;

USE FAERS_DataWarehouse;
GO

-- 3) Create the layers Schemas
IF NOT EXISTS (
    SELECT 1
    FROM sys.schemas
    WHERE name = 'Bronze'
)
BEGIN
    EXEC('CREATE SCHEMA Bronze');
END;

IF NOT EXISTS (
    SELECT 1
    FROM sys.schemas
    WHERE name = 'Silver'
)
BEGIN
    EXEC('CREATE SCHEMA Silver');
END;

IF NOT EXISTS (
    SELECT 1
    FROM sys.schemas
    WHERE name = 'Gold'
)
BEGIN
    EXEC('CREATE SCHEMA Gold');
END;
GO