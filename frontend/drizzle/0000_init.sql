CREATE TABLE IF NOT EXISTS "audit_log" (
	"id" bigserial PRIMARY KEY NOT NULL,
	"at" timestamp with time zone DEFAULT now() NOT NULL,
	"user_id" text,
	"role" text,
	"org_id" text,
	"command" text NOT NULL,
	"command_id" text,
	"args" jsonb,
	"ok" boolean NOT NULL,
	"error" text,
	"changed" jsonb,
	"version" bigint
);
--> statement-breakpoint
CREATE TABLE IF NOT EXISTS "meta" (
	"id" integer PRIMARY KEY NOT NULL,
	"version" bigint DEFAULT 0 NOT NULL,
	"epoch" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE IF NOT EXISTS "records" (
	"kind" text NOT NULL,
	"id" text NOT NULL,
	"data" jsonb,
	"version" bigint NOT NULL,
	"seq" integer DEFAULT 0 NOT NULL,
	"created_version" bigint NOT NULL,
	"created_seq" integer DEFAULT 0 NOT NULL,
	"updated_at" timestamp with time zone DEFAULT now() NOT NULL,
	"updated_by" text,
	CONSTRAINT "records_kind_id_pk" PRIMARY KEY("kind","id")
);
--> statement-breakpoint
CREATE TABLE IF NOT EXISTS "sessions" (
	"id" text PRIMARY KEY NOT NULL,
	"user_id" text NOT NULL,
	"role" text,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	"last_seen_at" timestamp with time zone DEFAULT now() NOT NULL,
	"expires_at" timestamp with time zone NOT NULL,
	"ip" text,
	"user_agent" text
);
--> statement-breakpoint
CREATE INDEX IF NOT EXISTS "audit_log_at_idx" ON "audit_log" USING btree ("at");--> statement-breakpoint
CREATE UNIQUE INDEX IF NOT EXISTS "audit_log_command_ok_uq" ON "audit_log" USING btree ("command_id") WHERE "audit_log"."ok" and "audit_log"."command_id" is not null;--> statement-breakpoint
CREATE INDEX IF NOT EXISTS "records_version_idx" ON "records" USING btree ("version");--> statement-breakpoint
CREATE INDEX IF NOT EXISTS "sessions_user_idx" ON "sessions" USING btree ("user_id");