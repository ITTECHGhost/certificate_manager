-- Rollback of 0016: removes the user activity log (its rows are lost; dump it first if needed).
DROP TABLE IF EXISTS `user_activity`;
DELETE FROM `schema_migrations` WHERE `filename` = '0016_user_activity.sql';
