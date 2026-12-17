-- 0017: units (2026-12-15). Splits Student Affairs (شؤون الطلبة) from Certificates (وحدة الوثائق)
--   inside the same program and DB. Plan: docs/plans/split_student_affairs.md
--   A person may belong to several units (personnel_units, many rows). Removing a person from a
--   unit sets deleted_at (soft delete); the program never deletes rows here.
--   MySQL 5.7: a UNIQUE index allows many NULLs, so (personnel_id, unit_id, deleted_at) would not keep
--   active rows unique -> generated column active_key = 1 while active, NULL once removed.
--   Nothing changes for users until the server's "unit_enforce" switch (app_keys.json) is true.
-- Rollback: sql/fixes/rollback_0017_units.sql

CREATE TABLE IF NOT EXISTS `units` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `code` varchar(32) NOT NULL,             -- used by the program: student_affairs, certificates
  `name_ar` varchar(100) NOT NULL,
  `name_en` varchar(100) DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `deleted_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_units_code` (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT IGNORE INTO `units` (`code`, `name_ar`, `name_en`) VALUES
  ('student_affairs', 'شؤون الطلبة', 'Student Affairs'),
  ('certificates', 'وحدة الوثائق', 'Certificates');

CREATE TABLE IF NOT EXISTS `personnel_units` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `personnel_id` int(11) NOT NULL,
  `unit_id` int(11) NOT NULL,
  `is_unit_admin` tinyint(1) NOT NULL DEFAULT 0,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `deleted_at` datetime DEFAULT NULL,
  `active_key` tinyint(1) GENERATED ALWAYS AS (IF(`deleted_at` IS NULL, 1, NULL)) STORED,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_personnel_units_active` (`personnel_id`, `unit_id`, `active_key`),
  KEY `ix_personnel_units_unit` (`unit_id`),
  CONSTRAINT `fk_personnel_units_unit` FOREIGN KEY (`unit_id`) REFERENCES `units` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
