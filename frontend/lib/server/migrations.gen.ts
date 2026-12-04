// AVTOMATIK YARATILGAN — tahrirlamang. Manba: drizzle/*.sql (scripts/embed-migrations.mjs).
export interface EmbeddedMigration {
  tag: string;
  when: number;
  hash: string;
  statements: string[];
}

export const MIGRATIONS: EmbeddedMigration[] = [
  {
    "tag": "0000_init",
    "when": 1791527033676,
    "hash": "b56fb213a23f85fdc57d2d6605c105a90bf636869d1bfc5ee33def2065bbb419",
    "statements": [
      "CREATE TABLE IF NOT EXISTS \"audit_log\" (\n\t\"id\" bigserial PRIMARY KEY NOT NULL,\n\t\"at\" timestamp with time zone DEFAULT now() NOT NULL,\n\t\"user_id\" text,\n\t\"role\" text,\n\t\"org_id\" text,\n\t\"command\" text NOT NULL,\n\t\"command_id\" text,\n\t\"args\" jsonb,\n\t\"ok\" boolean NOT NULL,\n\t\"error\" text,\n\t\"changed\" jsonb,\n\t\"version\" bigint\n);",
      "CREATE TABLE IF NOT EXISTS \"meta\" (\n\t\"id\" integer PRIMARY KEY NOT NULL,\n\t\"version\" bigint DEFAULT 0 NOT NULL,\n\t\"epoch\" timestamp with time zone DEFAULT now() NOT NULL\n);",
      "CREATE TABLE IF NOT EXISTS \"records\" (\n\t\"kind\" text NOT NULL,\n\t\"id\" text NOT NULL,\n\t\"data\" jsonb,\n\t\"version\" bigint NOT NULL,\n\t\"seq\" integer DEFAULT 0 NOT NULL,\n\t\"created_version\" bigint NOT NULL,\n\t\"created_seq\" integer DEFAULT 0 NOT NULL,\n\t\"updated_at\" timestamp with time zone DEFAULT now() NOT NULL,\n\t\"updated_by\" text,\n\tCONSTRAINT \"records_kind_id_pk\" PRIMARY KEY(\"kind\",\"id\")\n);",
      "CREATE TABLE IF NOT EXISTS \"sessions\" (\n\t\"id\" text PRIMARY KEY NOT NULL,\n\t\"user_id\" text NOT NULL,\n\t\"role\" text,\n\t\"created_at\" timestamp with time zone DEFAULT now() NOT NULL,\n\t\"last_seen_at\" timestamp with time zone DEFAULT now() NOT NULL,\n\t\"expires_at\" timestamp with time zone NOT NULL,\n\t\"ip\" text,\n\t\"user_agent\" text\n);",
      "CREATE INDEX IF NOT EXISTS \"audit_log_at_idx\" ON \"audit_log\" USING btree (\"at\");",
      "CREATE UNIQUE INDEX IF NOT EXISTS \"audit_log_command_ok_uq\" ON \"audit_log\" USING btree (\"command_id\") WHERE \"audit_log\".\"ok\" and \"audit_log\".\"command_id\" is not null;",
      "CREATE INDEX IF NOT EXISTS \"records_version_idx\" ON \"records\" USING btree (\"version\");",
      "CREATE INDEX IF NOT EXISTS \"sessions_user_idx\" ON \"sessions\" USING btree (\"user_id\");"
    ]
  }
];
