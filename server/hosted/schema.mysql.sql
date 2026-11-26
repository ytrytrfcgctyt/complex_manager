CREATE TABLE IF NOT EXISTS `settings` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `k` VARCHAR(190) NULL,
  `v` TEXT NULL,
  `version` INT NULL,
  UNIQUE KEY ux_settings_k (`k`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `branches` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `note` TEXT NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `users` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `username` VARCHAR(190) NULL,
  `password_hash` VARCHAR(190) NULL,
  `full_name` VARCHAR(190) NULL,
  `role` VARCHAR(190) NULL,
  `branch_id` INT NULL,
  `active` TINYINT(1) NULL,
  `failed_attempts` INT NULL,
  `locked_until` DATETIME NULL,
  `language` VARCHAR(190) NULL,
  `version` INT NULL,
  UNIQUE KEY ux_users_username (`username`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `currencies` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `code` VARCHAR(190) NULL,
  `name` VARCHAR(190) NULL,
  `symbol` VARCHAR(190) NULL,
  `rate` DECIMAL(18,6) NULL,
  `decimals` INT NULL,
  `is_main` TINYINT(1) NULL,
  `is_preferred` TINYINT(1) NULL,
  `active` TINYINT(1) NULL,
  `version` INT NULL,
  UNIQUE KEY ux_currencies_code (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `taxes` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `pct` DECIMAL(18,6) NULL,
  `active` TINYINT(1) NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `owners` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `share_pct` DECIMAL(18,6) NULL,
  `phone` VARCHAR(190) NULL,
  `active` TINYINT(1) NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `complexes` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `address` TEXT NULL,
  `owner_id` INT NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `buildings` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `complex_id` INT NULL,
  `name` VARCHAR(190) NULL,
  `version` INT NULL,
  KEY ix_buildings_complex_id (`complex_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `unit_types` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `floors` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `unit_groups` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `price_month` DECIMAL(18,4) NULL,
  `price_day` DECIMAL(18,4) NULL,
  `price_night` DECIMAL(18,4) NULL,
  `price_hour` DECIMAL(18,4) NULL,
  `currency_id` INT NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `units` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `building_id` INT NULL,
  `code` VARCHAR(190) NULL,
  `type_id` INT NULL,
  `floor_id` INT NULL,
  `group_id` INT NULL,
  `quantity` INT NULL,
  `rent_kind` VARCHAR(190) NULL,
  `price` DECIMAL(18,4) NULL,
  `currency_id` INT NULL,
  `status` VARCHAR(190) NULL,
  `note` TEXT NULL,
  `version` INT NULL,
  UNIQUE KEY ux_units_building_id_code (`building_id`, `code`),
  KEY ix_units_status (`status`),
  KEY ix_units_group_id (`group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `prop_defs` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `kind` VARCHAR(190) NULL,
  `diff_type` VARCHAR(190) NULL,
  `diff_value` DECIMAL(18,4) NULL,
  `applies_to` VARCHAR(190) NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `unit_props` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `unit_id` INT NULL,
  `prop_id` INT NULL,
  `value` VARCHAR(190) NULL,
  `version` INT NULL,
  KEY ix_unit_props_unit_id (`unit_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `tenants` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `phone` VARCHAR(190) NULL,
  `national_id` VARCHAR(190) NULL,
  `guarantor` VARCHAR(190) NULL,
  `guarantor_phone` VARCHAR(190) NULL,
  `address` TEXT NULL,
  `branch_id` INT NULL,
  `collector_id` INT NULL,
  `note` TEXT NULL,
  `version` INT NULL,
  KEY ix_tenants_name (`name`),
  KEY ix_tenants_phone (`phone`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `attachments` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `owner_type` VARCHAR(190) NULL,
  `owner_id` INT NULL,
  `filename` VARCHAR(190) NULL,
  `sha256` VARCHAR(190) NULL,
  `path` VARCHAR(190) NULL,
  `size` INT NULL,
  `version` INT NULL,
  KEY ix_attachments_owner_type_owner_id (`owner_type`, `owner_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `contracts` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `no` VARCHAR(190) NULL,
  `unit_id` INT NULL,
  `tenant_id` INT NULL,
  `unit_numbers` TEXT NULL,
  `start_date` DATE NULL,
  `end_date` DATE NULL,
  `rent_kind` VARCHAR(190) NULL,
  `qty` INT NULL,
  `unit_count` INT NULL,
  `price` DECIMAL(18,4) NULL,
  `currency_id` INT NULL,
  `tax_pct` DECIMAL(18,6) NULL,
  `service_fee` DECIMAL(18,4) NULL,
  `service_kind` VARCHAR(190) NULL,
  `deposit` DECIMAL(18,4) NULL,
  `grace_days` INT NULL,
  `late_fee_enabled` TINYINT(1) NULL,
  `late_fee_type` VARCHAR(190) NULL,
  `late_fee_value` DECIMAL(18,4) NULL,
  `status` VARCHAR(190) NULL,
  `renewed_from` INT NULL,
  `collector_id` INT NULL,
  `branch_id` INT NULL,
  `note` TEXT NULL,
  `version` INT NULL,
  UNIQUE KEY ux_contracts_no (`no`),
  KEY ix_contracts_unit_id (`unit_id`),
  KEY ix_contracts_tenant_id (`tenant_id`),
  KEY ix_contracts_status (`status`),
  KEY ix_contracts_end_date (`end_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `contract_amendments` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `contract_id` INT NULL,
  `effective_date` DATE NULL,
  `new_price` DECIMAL(18,4) NULL,
  `note` TEXT NULL,
  `version` INT NULL,
  KEY ix_contract_amendments_contract_id (`contract_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `installments` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `contract_id` INT NULL,
  `seq` INT NULL,
  `due_date` DATE NULL,
  `rent` DECIMAL(18,4) NULL,
  `tax` DECIMAL(18,4) NULL,
  `service` DECIMAL(18,4) NULL,
  `paid` DECIMAL(18,4) NULL,
  `late_fee` DECIMAL(18,4) NULL,
  `late_fee_waived` TINYINT(1) NULL,
  `waived_by` INT NULL,
  `waive_reason` VARCHAR(190) NULL,
  `status` VARCHAR(190) NULL,
  `version` INT NULL,
  KEY ix_installments_contract_id (`contract_id`),
  KEY ix_installments_due_date (`due_date`),
  KEY ix_installments_status (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `bookings` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `unit_id` INT NULL,
  `tenant_id` INT NULL,
  `unit_count` INT NULL,
  `start_dt` DATETIME NULL,
  `end_dt` DATETIME NULL,
  `status` VARCHAR(190) NULL,
  `deposit` DECIMAL(18,4) NULL,
  `contract_id` INT NULL,
  `branch_id` INT NULL,
  `note` TEXT NULL,
  `version` INT NULL,
  KEY ix_bookings_unit_id_start_dt (`unit_id`, `start_dt`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `expense_categories` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `kind` VARCHAR(190) NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `employees` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `job` VARCHAR(190) NULL,
  `pay_kind` VARCHAR(190) NULL,
  `base_amount` DECIMAL(18,4) NULL,
  `currency_id` INT NULL,
  `active` TINYINT(1) NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `vouchers` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `no` VARCHAR(190) NULL,
  `kind` VARCHAR(190) NULL,
  `vdate` DATE NULL,
  `currency_id` INT NULL,
  `amount` DECIMAL(18,4) NULL,
  `rate` DECIMAL(18,6) NULL,
  `contract_id` INT NULL,
  `installment_id` INT NULL,
  `tenant_id` INT NULL,
  `category_id` INT NULL,
  `owner_id` INT NULL,
  `employee_id` INT NULL,
  `description` TEXT NULL,
  `user_id` INT NULL,
  `branch_id` INT NULL,
  `status` VARCHAR(190) NULL,
  `cancel_reason` VARCHAR(190) NULL,
  `approved_by` INT NULL,
  `created_at` DATETIME NULL,
  `version` INT NULL,
  UNIQUE KEY ux_vouchers_no (`no`),
  KEY ix_vouchers_vdate (`vdate`),
  KEY ix_vouchers_kind (`kind`),
  KEY ix_vouchers_status (`status`),
  KEY ix_vouchers_contract_id (`contract_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `payroll_lines` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `pay_month` VARCHAR(190) NULL,
  `employee_id` INT NULL,
  `base` DECIMAL(18,4) NULL,
  `qty` DOUBLE NULL,
  `bonus` DECIMAL(18,4) NULL,
  `deduction` DECIMAL(18,4) NULL,
  `net` DECIMAL(18,4) NULL,
  `status` VARCHAR(190) NULL,
  `voucher_id` INT NULL,
  `version` INT NULL,
  KEY ix_payroll_lines_pay_month (`pay_month`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `owner_draws` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `owner_id` INT NULL,
  `ddate` DATE NULL,
  `currency_id` INT NULL,
  `amount` DECIMAL(18,4) NULL,
  `voucher_id` INT NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `maintenance` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `unit_id` INT NULL,
  `unit_count` INT NULL,
  `title` VARCHAR(190) NULL,
  `priority` VARCHAR(190) NULL,
  `status` VARCHAR(190) NULL,
  `tech_name` VARCHAR(190) NULL,
  `cost` DECIMAL(18,4) NULL,
  `currency_id` INT NULL,
  `opened` DATETIME NULL,
  `closed` DATETIME NULL,
  `voucher_id` INT NULL,
  `charge_tenant` TINYINT(1) NULL,
  `branch_id` INT NULL,
  `version` INT NULL,
  KEY ix_maintenance_status (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `periods` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `pyear` INT NULL,
  `pmonth` INT NULL,
  `status` VARCHAR(190) NULL,
  `locked_at` DATETIME NULL,
  `rates` TEXT NULL,
  `version` INT NULL,
  UNIQUE KEY ux_periods_pyear_pmonth (`pyear`, `pmonth`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `cash_counts` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `cdate` DATE NULL,
  `currency_id` INT NULL,
  `book_balance` DECIMAL(18,4) NULL,
  `actual` DECIMAL(18,4) NULL,
  `diff` DECIMAL(18,4) NULL,
  `user_id` INT NULL,
  `version` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `sequences` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(190) NULL,
  `value` INT NULL,
  UNIQUE KEY ux_sequences_name (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `audit_log` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `ts` DATETIME NULL,
  `user_id` INT NULL,
  `action` VARCHAR(190) NULL,
  `table_name` VARCHAR(190) NULL,
  `record_id` INT NULL,
  `before_json` TEXT NULL,
  `after_json` TEXT NULL,
  KEY ix_audit_log_table_name_record_id (`table_name`, `record_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
--
CREATE TABLE IF NOT EXISTS `change_log` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `ts` DATETIME NULL,
  `table_name` VARCHAR(190) NULL,
  `record_id` INT NULL,
  `op` VARCHAR(190) NULL,
  `user_id` INT NULL,
  `branch_id` INT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
