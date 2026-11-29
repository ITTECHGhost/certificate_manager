-- 0015: one row per signed-in user (login token). The server keeps only the SHA-256 of the
--   token, never the token itself. A token expires 12 h after its last use; logout deletes it.
--   (student_holds, if it ever comes to MySQL, now takes 0016.)
-- Rollback: sql/fixes/rollback_0015_user_sessions.sql

CREATE TABLE IF NOT EXISTS `user_sessions` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `token_sha256` char(64) NOT NULL,
  `personnel_id` int(11) NOT NULL,
  `client_ip` varchar(64) DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `last_used_at` timestamp NULL DEFAULT NULL,
  `expires_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ux_user_sessions_token` (`token_sha256`),
  KEY `ix_user_sessions_person` (`personnel_id`),
  CONSTRAINT `fk_user_sessions_person` FOREIGN KEY (`personnel_id`) REFERENCES `personnel` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
