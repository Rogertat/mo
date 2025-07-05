-- Add xdr_excel_json and datalayer_json columns to projects table
-- Run this in phpMyAdmin SQL tab

-- Check if xdr_excel_json column exists, if not add it
SET @col_exists = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS 
                   WHERE TABLE_SCHEMA = DATABASE() 
                   AND TABLE_NAME = 'projects' 
                   AND COLUMN_NAME = 'xdr_excel_json');

SET @sql = IF(@col_exists = 0, 
              'ALTER TABLE projects ADD COLUMN xdr_excel_json JSON NULL', 
              'SELECT "xdr_excel_json column already exists" as message');

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- Check if datalayer_json column exists, if not add it
SET @col_exists = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS 
                   WHERE TABLE_SCHEMA = DATABASE() 
                   AND TABLE_NAME = 'projects' 
                   AND COLUMN_NAME = 'datalayer_json');

SET @sql = IF(@col_exists = 0, 
              'ALTER TABLE projects ADD COLUMN datalayer_json JSON NULL', 
              'SELECT "datalayer_json column already exists" as message');

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- Verify the columns were added
SELECT COLUMN_NAME, DATA_TYPE 
FROM INFORMATION_SCHEMA.COLUMNS 
WHERE TABLE_SCHEMA = DATABASE() 
AND TABLE_NAME = 'projects' 
AND COLUMN_NAME IN ('xdr_excel_json', 'datalayer_json'); 