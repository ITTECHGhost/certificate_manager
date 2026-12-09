-- 0016: user activity log (2026-12-09). One row per sign-in, failed sign-in, sign-out,
--   expired session, write request and refused/would-be-refused call. Rows are only ever
--   added: the program has no route that edits or deletes them («مسح السجلات» does not touch it).
--   No password is ever stored; for a failed sign-in only the typed user name.
-- Rollback: sql/fixes/rollback_0016_user_activity.sql

CREATE TABLE IF NOT EXISTS `user_activity` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `event` varchar(24) NOT NULL,            -- login, login_failed, logout, session_expired, action, refused, audit_refused
  `personnel_id` int(11) DEFAULT NULL,     -- NULL for a failed sign-in or an unknown caller
  `username` varchar(100) DEFAULT NULL,
  `client_ip` varchar(64) DEFAULT NULL,
  `client_host` varchar(100) DEFAULT NULL, -- PC name sent by the program
  `app_version` varchar(20) DEFAULT NULL,
  `method` varchar(8) DEFAULT NULL,
  `path` varchar(255) DEFAULT NULL,
  `detail` varchar(500) DEFAULT NULL,      -- stored procedure, permission key, reason
  `status_code` smallint(6) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_user_activity_time` (`created_at`),
  KEY `ix_user_activity_person` (`personnel_id`, `created_at`),
  KEY `ix_user_activity_event` (`event`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
