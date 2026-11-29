-- Rollback of 0015: removes login tokens (everyone simply signs in again).
DROP TABLE IF EXISTS `user_sessions`;
DELETE FROM `schema_migrations` WHERE `filename` = '0015_user_sessions.sql';
