CREATE TABLE IF NOT EXISTS "settings" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "k" TEXT NULL,
  "v" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE UNIQUE INDEX IF NOT EXISTS ux_settings_k ON "settings" ("k");
--
CREATE TABLE IF NOT EXISTS "branches" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "note" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "users" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "username" TEXT NULL,
  "password_hash" TEXT NULL,
  "full_name" TEXT NULL,
  "role" TEXT NULL,
  "branch_id" INTEGER NULL,
  "active" INTEGER NULL,
  "failed_attempts" INTEGER NULL,
  "locked_until" TEXT NULL,
  "language" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE UNIQUE INDEX IF NOT EXISTS ux_users_username ON "users" ("username");
--
CREATE TABLE IF NOT EXISTS "currencies" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "code" TEXT NULL,
  "name" TEXT NULL,
  "symbol" TEXT NULL,
  "rate" TEXT NULL,
  "decimals" INTEGER NULL,
  "is_main" INTEGER NULL,
  "is_preferred" INTEGER NULL,
  "active" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE UNIQUE INDEX IF NOT EXISTS ux_currencies_code ON "currencies" ("code");
--
CREATE TABLE IF NOT EXISTS "taxes" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "pct" TEXT NULL,
  "active" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "owners" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "share_pct" TEXT NULL,
  "phone" TEXT NULL,
  "active" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "complexes" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "address" TEXT NULL,
  "owner_id" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "buildings" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "complex_id" INTEGER NULL,
  "name" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE INDEX IF NOT EXISTS ix_buildings_complex_id ON "buildings" ("complex_id");
--
CREATE TABLE IF NOT EXISTS "unit_types" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "floors" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "unit_groups" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "price_month" TEXT NULL,
  "price_day" TEXT NULL,
  "price_night" TEXT NULL,
  "price_hour" TEXT NULL,
  "currency_id" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "units" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "building_id" INTEGER NULL,
  "code" TEXT NULL,
  "type_id" INTEGER NULL,
  "floor_id" INTEGER NULL,
  "group_id" INTEGER NULL,
  "quantity" INTEGER NULL,
  "rent_kind" TEXT NULL,
  "price" TEXT NULL,
  "currency_id" INTEGER NULL,
  "status" TEXT NULL,
  "note" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE UNIQUE INDEX IF NOT EXISTS ux_units_building_id_code ON "units" ("building_id", "code");
--
CREATE INDEX IF NOT EXISTS ix_units_status ON "units" ("status");
--
CREATE INDEX IF NOT EXISTS ix_units_group_id ON "units" ("group_id");
--
CREATE TABLE IF NOT EXISTS "prop_defs" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "kind" TEXT NULL,
  "diff_type" TEXT NULL,
  "diff_value" TEXT NULL,
  "applies_to" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "unit_props" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "unit_id" INTEGER NULL,
  "prop_id" INTEGER NULL,
  "value" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE INDEX IF NOT EXISTS ix_unit_props_unit_id ON "unit_props" ("unit_id");
--
CREATE TABLE IF NOT EXISTS "tenants" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "phone" TEXT NULL,
  "national_id" TEXT NULL,
  "guarantor" TEXT NULL,
  "guarantor_phone" TEXT NULL,
  "address" TEXT NULL,
  "branch_id" INTEGER NULL,
  "collector_id" INTEGER NULL,
  "note" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE INDEX IF NOT EXISTS ix_tenants_name ON "tenants" ("name");
--
CREATE INDEX IF NOT EXISTS ix_tenants_phone ON "tenants" ("phone");
--
CREATE TABLE IF NOT EXISTS "attachments" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "owner_type" TEXT NULL,
  "owner_id" INTEGER NULL,
  "filename" TEXT NULL,
  "sha256" TEXT NULL,
  "path" TEXT NULL,
  "size" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE INDEX IF NOT EXISTS ix_attachments_owner_type_owner_id ON "attachments" ("owner_type", "owner_id");
--
CREATE TABLE IF NOT EXISTS "contracts" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "no" TEXT NULL,
  "unit_id" INTEGER NULL,
  "tenant_id" INTEGER NULL,
  "unit_numbers" TEXT NULL,
  "start_date" TEXT NULL,
  "end_date" TEXT NULL,
  "rent_kind" TEXT NULL,
  "qty" INTEGER NULL,
  "unit_count" INTEGER NULL,
  "price" TEXT NULL,
  "currency_id" INTEGER NULL,
  "tax_pct" TEXT NULL,
  "service_fee" TEXT NULL,
  "service_kind" TEXT NULL,
  "deposit" TEXT NULL,
  "grace_days" INTEGER NULL,
  "late_fee_enabled" INTEGER NULL,
  "late_fee_type" TEXT NULL,
  "late_fee_value" TEXT NULL,
  "status" TEXT NULL,
  "renewed_from" INTEGER NULL,
  "collector_id" INTEGER NULL,
  "branch_id" INTEGER NULL,
  "note" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE UNIQUE INDEX IF NOT EXISTS ux_contracts_no ON "contracts" ("no");
--
CREATE INDEX IF NOT EXISTS ix_contracts_unit_id ON "contracts" ("unit_id");
--
CREATE INDEX IF NOT EXISTS ix_contracts_tenant_id ON "contracts" ("tenant_id");
--
CREATE INDEX IF NOT EXISTS ix_contracts_status ON "contracts" ("status");
--
CREATE INDEX IF NOT EXISTS ix_contracts_end_date ON "contracts" ("end_date");
--
CREATE TABLE IF NOT EXISTS "contract_amendments" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "contract_id" INTEGER NULL,
  "effective_date" TEXT NULL,
  "new_price" TEXT NULL,
  "note" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE INDEX IF NOT EXISTS ix_contract_amendments_contract_id ON "contract_amendments" ("contract_id");
--
CREATE TABLE IF NOT EXISTS "installments" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "contract_id" INTEGER NULL,
  "seq" INTEGER NULL,
  "due_date" TEXT NULL,
  "rent" TEXT NULL,
  "tax" TEXT NULL,
  "service" TEXT NULL,
  "paid" TEXT NULL,
  "late_fee" TEXT NULL,
  "late_fee_waived" INTEGER NULL,
  "waived_by" INTEGER NULL,
  "waive_reason" TEXT NULL,
  "status" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE INDEX IF NOT EXISTS ix_installments_contract_id ON "installments" ("contract_id");
--
CREATE INDEX IF NOT EXISTS ix_installments_due_date ON "installments" ("due_date");
--
CREATE INDEX IF NOT EXISTS ix_installments_status ON "installments" ("status");
--
CREATE TABLE IF NOT EXISTS "bookings" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "unit_id" INTEGER NULL,
  "tenant_id" INTEGER NULL,
  "unit_count" INTEGER NULL,
  "start_dt" TEXT NULL,
  "end_dt" TEXT NULL,
  "status" TEXT NULL,
  "deposit" TEXT NULL,
  "contract_id" INTEGER NULL,
  "branch_id" INTEGER NULL,
  "note" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE INDEX IF NOT EXISTS ix_bookings_unit_id_start_dt ON "bookings" ("unit_id", "start_dt");
--
CREATE TABLE IF NOT EXISTS "expense_categories" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "kind" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "employees" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "job" TEXT NULL,
  "pay_kind" TEXT NULL,
  "base_amount" TEXT NULL,
  "currency_id" INTEGER NULL,
  "active" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "vouchers" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "no" TEXT NULL,
  "kind" TEXT NULL,
  "vdate" TEXT NULL,
  "currency_id" INTEGER NULL,
  "amount" TEXT NULL,
  "rate" TEXT NULL,
  "contract_id" INTEGER NULL,
  "installment_id" INTEGER NULL,
  "tenant_id" INTEGER NULL,
  "category_id" INTEGER NULL,
  "owner_id" INTEGER NULL,
  "employee_id" INTEGER NULL,
  "description" TEXT NULL,
  "user_id" INTEGER NULL,
  "branch_id" INTEGER NULL,
  "status" TEXT NULL,
  "cancel_reason" TEXT NULL,
  "approved_by" INTEGER NULL,
  "created_at" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE UNIQUE INDEX IF NOT EXISTS ux_vouchers_no ON "vouchers" ("no");
--
CREATE INDEX IF NOT EXISTS ix_vouchers_vdate ON "vouchers" ("vdate");
--
CREATE INDEX IF NOT EXISTS ix_vouchers_kind ON "vouchers" ("kind");
--
CREATE INDEX IF NOT EXISTS ix_vouchers_status ON "vouchers" ("status");
--
CREATE INDEX IF NOT EXISTS ix_vouchers_contract_id ON "vouchers" ("contract_id");
--
CREATE TABLE IF NOT EXISTS "payroll_lines" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "pay_month" TEXT NULL,
  "employee_id" INTEGER NULL,
  "base" TEXT NULL,
  "qty" REAL NULL,
  "bonus" TEXT NULL,
  "deduction" TEXT NULL,
  "net" TEXT NULL,
  "status" TEXT NULL,
  "voucher_id" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE INDEX IF NOT EXISTS ix_payroll_lines_pay_month ON "payroll_lines" ("pay_month");
--
CREATE TABLE IF NOT EXISTS "owner_draws" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "owner_id" INTEGER NULL,
  "ddate" TEXT NULL,
  "currency_id" INTEGER NULL,
  "amount" TEXT NULL,
  "voucher_id" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "maintenance" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "unit_id" INTEGER NULL,
  "unit_count" INTEGER NULL,
  "title" TEXT NULL,
  "priority" TEXT NULL,
  "status" TEXT NULL,
  "tech_name" TEXT NULL,
  "cost" TEXT NULL,
  "currency_id" INTEGER NULL,
  "opened" TEXT NULL,
  "closed" TEXT NULL,
  "voucher_id" INTEGER NULL,
  "charge_tenant" INTEGER NULL,
  "branch_id" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE INDEX IF NOT EXISTS ix_maintenance_status ON "maintenance" ("status");
--
CREATE TABLE IF NOT EXISTS "periods" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "pyear" INTEGER NULL,
  "pmonth" INTEGER NULL,
  "status" TEXT NULL,
  "locked_at" TEXT NULL,
  "rates" TEXT NULL,
  "version" INTEGER NULL
);
--
CREATE UNIQUE INDEX IF NOT EXISTS ux_periods_pyear_pmonth ON "periods" ("pyear", "pmonth");
--
CREATE TABLE IF NOT EXISTS "cash_counts" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "cdate" TEXT NULL,
  "currency_id" INTEGER NULL,
  "book_balance" TEXT NULL,
  "actual" TEXT NULL,
  "diff" TEXT NULL,
  "user_id" INTEGER NULL,
  "version" INTEGER NULL
);
--
CREATE TABLE IF NOT EXISTS "sequences" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "name" TEXT NULL,
  "value" INTEGER NULL
);
--
CREATE UNIQUE INDEX IF NOT EXISTS ux_sequences_name ON "sequences" ("name");
--
CREATE TABLE IF NOT EXISTS "audit_log" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "ts" TEXT NULL,
  "user_id" INTEGER NULL,
  "action" TEXT NULL,
  "table_name" TEXT NULL,
  "record_id" INTEGER NULL,
  "before_json" TEXT NULL,
  "after_json" TEXT NULL
);
--
CREATE INDEX IF NOT EXISTS ix_audit_log_table_name_record_id ON "audit_log" ("table_name", "record_id");
--
CREATE TABLE IF NOT EXISTS "change_log" (
  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
  "ts" TEXT NULL,
  "table_name" TEXT NULL,
  "record_id" INTEGER NULL,
  "op" TEXT NULL,
  "user_id" INTEGER NULL,
  "branch_id" INTEGER NULL
);
