-- Rollback of 0017: removes units and who belongs to which unit (rows are lost; dump first if needed).
-- Set "unit_enforce": false in app_keys.json BEFORE running this.
DROP TABLE IF EXISTS `personnel_units`;
DROP TABLE IF EXISTS `units`;
DELETE FROM `schema_migrations` WHERE `filename` = '0017_units.sql';
