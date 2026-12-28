from sqlalchemy import text

from .database import engine


def run_migrations() -> None:
  with engine.begin() as conn:
    columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()
    }
    if "llm_provider" not in columns:
      conn.execute(
        text("ALTER TABLE users ADD COLUMN llm_provider VARCHAR(32) DEFAULT 'server'")
      )
    if "llm_api_key" not in columns:
      conn.execute(text("ALTER TABLE users ADD COLUMN llm_api_key VARCHAR(512) DEFAULT ''"))
    if "llm_model" not in columns:
      conn.execute(text("ALTER TABLE users ADD COLUMN llm_model VARCHAR(120) DEFAULT ''"))
    if "assistant_tone" not in columns:
      conn.execute(text("ALTER TABLE users ADD COLUMN assistant_tone VARCHAR(32) DEFAULT 'balanced'"))
    if "assistant_extra_instructions" not in columns:
      conn.execute(text("ALTER TABLE users ADD COLUMN assistant_extra_instructions TEXT DEFAULT ''"))
    if "assistant_include_tracking" not in columns:
      conn.execute(
        text("ALTER TABLE users ADD COLUMN assistant_include_tracking BOOLEAN DEFAULT 1")
      )
    if "onboarding_completed" not in columns:
      conn.execute(
        text("ALTER TABLE users ADD COLUMN onboarding_completed BOOLEAN DEFAULT 0")
      )
    if "email" not in columns:
      conn.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR(255) DEFAULT ''"))
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_users_email ON users (email)"))

    tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "mfa_challenges" not in tables:
      conn.execute(
        text(
          "CREATE TABLE mfa_challenges ("
          "id VARCHAR(36) PRIMARY KEY, "
          "user_id VARCHAR(36) NOT NULL REFERENCES users(id), "
          "code_hash VARCHAR(255) NOT NULL, "
          "expires_at DATETIME NOT NULL, "
          "consumed_at DATETIME, "
          "created_at DATETIME)"
        )
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_mfa_challenges_user_id ON mfa_challenges (user_id)")
      )
    if "email_signin_challenges" not in tables:
      conn.execute(
        text(
          "CREATE TABLE email_signin_challenges ("
          "id VARCHAR(36) PRIMARY KEY, "
          "user_id VARCHAR(36) NOT NULL REFERENCES users(id), "
          "code_hash VARCHAR(255) NOT NULL, "
          "token_hash VARCHAR(255) NOT NULL, "
          "expires_at DATETIME NOT NULL, "
          "consumed_at DATETIME, "
          "created_at DATETIME)"
        )
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_email_signin_challenges_user_id "
          "ON email_signin_challenges (user_id)"
        )
      )

    membership_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(memberships)")).fetchall()
    }
    if "chastity_enabled" not in membership_columns:
      conn.execute(
        text("ALTER TABLE memberships ADD COLUMN chastity_enabled BOOLEAN DEFAULT 0")
      )
    if "chastity_max_lock_hours" not in membership_columns:
      conn.execute(
        text("ALTER TABLE memberships ADD COLUMN chastity_max_lock_hours INTEGER")
      )
    if "chastity_enrollment_requested" not in membership_columns:
      conn.execute(
        text("ALTER TABLE memberships ADD COLUMN chastity_enrollment_requested BOOLEAN DEFAULT 0")
      )
    # One-time: no enrollment approval — enable chastity for all submissives; clear request flags.
    try:
      done = conn.execute(
        text("SELECT 1 FROM ubetra_migrations WHERE name = 'chastity_no_enroll_v1' LIMIT 1")
      ).fetchone()
    except Exception:
      conn.execute(
        text(
          "CREATE TABLE IF NOT EXISTS ubetra_migrations ("
          "name VARCHAR(120) PRIMARY KEY, applied_at DATETIME)"
        )
      )
      done = None
    if not done:
      try:
        conn.execute(
          text(
            "UPDATE memberships SET chastity_enabled = 1 "
            "WHERE role = 'submissive'"
          )
        )
        conn.execute(
          text("UPDATE memberships SET chastity_enrollment_requested = 0")
        )
        conn.execute(
          text(
            "INSERT OR IGNORE INTO ubetra_migrations (name, applied_at) "
            "VALUES ('chastity_no_enroll_v1', CURRENT_TIMESTAMP)"
          )
        )
      except Exception:
        pass

    lockup_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(chastity_lockups)")).fetchall()
    }
    if lockup_columns:
      if "planned_end_at" not in lockup_columns:
        conn.execute(text("ALTER TABLE chastity_lockups ADD COLUMN planned_end_at DATETIME"))
      if "record_type" not in lockup_columns:
        conn.execute(
          text("ALTER TABLE chastity_lockups ADD COLUMN record_type VARCHAR(32) DEFAULT 'normal'")
        )
      if "tags" not in lockup_columns:
        conn.execute(text("ALTER TABLE chastity_lockups ADD COLUMN tags VARCHAR(500) DEFAULT ''"))
      if "ended_kind" not in lockup_columns:
        conn.execute(text("ALTER TABLE chastity_lockups ADD COLUMN ended_kind VARCHAR(32) DEFAULT ''"))
      if "timer_notified_at" not in lockup_columns:
        conn.execute(text("ALTER TABLE chastity_lockups ADD COLUMN timer_notified_at DATETIME"))
      # Backfill: ended lockups without a kind → unlocked (Released! reserved for orgasm/timer)
      conn.execute(
        text(
          "UPDATE chastity_lockups SET ended_kind = 'unlocked' "
          "WHERE status = 'ended' AND (ended_kind IS NULL OR ended_kind = '')"
        )
      )
      conn.execute(
        text(
          "UPDATE chastity_lockups SET ended_kind = 'historical' "
          "WHERE record_type = 'historical' AND (ended_kind IS NULL OR ended_kind = '' OR ended_kind = 'unlocked')"
        )
      )

    break_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(chastity_breaks)")).fetchall()
    }
    if break_columns and "tags" not in break_columns:
      conn.execute(text("ALTER TABLE chastity_breaks ADD COLUMN tags VARCHAR(500) DEFAULT ''"))

    org_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(org_tracking_entries)")).fetchall()
    }
    if org_columns and "tags" not in org_columns:
      conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN tags VARCHAR(500) DEFAULT ''"))
    if org_columns and "dominant_time_at" not in org_columns:
      conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN dominant_time_at DATETIME"))
    if org_columns and "submissive_time_at" not in org_columns:
      conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN submissive_time_at DATETIME"))
    if org_columns and "ended_at" not in org_columns:
      conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN ended_at DATETIME"))
    if org_columns and "dominant_duration_minutes" not in org_columns:
      conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN dominant_duration_minutes INTEGER"))
    if org_columns and "submissive_duration_minutes" not in org_columns:
      conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN submissive_duration_minutes INTEGER"))
    if org_columns and "duration_minutes" not in org_columns:
      conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN duration_minutes INTEGER"))
    if org_columns:
      conn.execute(
        text(
          "UPDATE org_tracking_entries SET duration_minutes = COALESCE("
          "dominant_duration_minutes, submissive_duration_minutes) "
          "WHERE duration_minutes IS NULL AND "
          "(dominant_duration_minutes IS NOT NULL OR submissive_duration_minutes IS NOT NULL)"
        )
      )

    tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "org_tracking_orgasms" not in tables:
      conn.execute(
        text(
          "CREATE TABLE org_tracking_orgasms ("
          "id VARCHAR(36) PRIMARY KEY, "
          "entry_id VARCHAR(36) NOT NULL REFERENCES org_tracking_entries(id), "
          "tags VARCHAR(500) DEFAULT '', "
          "position INTEGER DEFAULT 0, "
          "created_at DATETIME)"
        )
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_org_tracking_orgasms_entry_id "
          "ON org_tracking_orgasms (entry_id)"
        )
      )

    if org_columns:
      conn.execute(
        text("UPDATE org_tracking_entries SET event_type = 'no_orgasm' WHERE event_type = 'sex'")
      )
      conn.execute(
        text("UPDATE org_tracking_entries SET event_type = 'orgasm' WHERE event_type = 'both'")
      )
      legacy_orgasms = conn.execute(
        text(
          "SELECT e.id, e.tags, e.event_type FROM org_tracking_entries e "
          "LEFT JOIN org_tracking_orgasms o ON o.entry_id = e.id "
          "WHERE o.id IS NULL AND e.event_type IN ('orgasm', 'both')"
        )
      ).fetchall()
      import uuid

      for row in legacy_orgasms:
        conn.execute(
          text(
            "INSERT INTO org_tracking_orgasms (id, entry_id, tags, position, created_at) "
            "VALUES (:id, :entry_id, :tags, 0, datetime('now'))"
          ),
          {
            "id": str(uuid.uuid4()),
            "entry_id": row[0],
            "tags": row[1] or "",
          },
        )

    dynamic_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if dynamic_columns:
      if "tag_presets" not in dynamic_columns:
        conn.execute(
          text(
            "ALTER TABLE dynamics ADD COLUMN tag_presets TEXT DEFAULT "
            "'full orgasm,ruined orgasm,denied,milking,partial-milking,dildo,handjob,piv,"
            "finger,oral,vibrator,masturbation,cheated,anal,prostate'"
          )
        )
      if "chastity_tag_presets" not in dynamic_columns:
        conn.execute(
          text("ALTER TABLE dynamics ADD COLUMN chastity_tag_presets TEXT DEFAULT ''")
        )
      if "chat_retain_history" not in dynamic_columns:
        conn.execute(
          text("ALTER TABLE dynamics ADD COLUMN chat_retain_history BOOLEAN DEFAULT 0")
        )
      if "chat_e2e_enabled" not in dynamic_columns:
        conn.execute(
          text("ALTER TABLE dynamics ADD COLUMN chat_e2e_enabled BOOLEAN DEFAULT 0")
        )
      if "chat_shared_key" not in dynamic_columns:
        conn.execute(
          text("ALTER TABLE dynamics ADD COLUMN chat_shared_key TEXT DEFAULT ''")
        )
      # Seed shared keys from prior one-time transfer rows when possible.
      try:
        conn.execute(
          text(
            "UPDATE dynamics SET chat_shared_key = ("
            "  SELECT t.key_payload FROM chat_key_transfers t "
            "  WHERE t.dynamic_id = dynamics.id "
            "  ORDER BY COALESCE(t.redeemed_at, t.created_at) DESC LIMIT 1"
            ") "
            "WHERE chat_e2e_enabled = 1 "
            "AND (chat_shared_key IS NULL OR chat_shared_key = '') "
            "AND EXISTS (SELECT 1 FROM chat_key_transfers t2 WHERE t2.dynamic_id = dynamics.id)"
          )
        )
      except Exception:
        pass
      if "chat_expire_hours" not in dynamic_columns:
        conn.execute(
          text("ALTER TABLE dynamics ADD COLUMN chat_expire_hours INTEGER DEFAULT 720")
        )
      # One-time-ish: old auto-delete default was 24h — too short for offline / multi-device.
      # Only bump rows still on that short auto-delete default (not forever-history dynamics).
      try:
        conn.execute(
          text(
            "UPDATE dynamics SET chat_expire_hours = 720 "
            "WHERE chat_expire_hours = 24 AND chat_retain_history = 0"
          )
        )
      except Exception:
        pass
      if "chat_system_events" not in dynamic_columns:
        conn.execute(
          text("ALTER TABLE dynamics ADD COLUMN chat_system_events BOOLEAN DEFAULT 1")
        )
      if "chat_push_enabled" not in dynamic_columns:
        conn.execute(
          text("ALTER TABLE dynamics ADD COLUMN chat_push_enabled BOOLEAN DEFAULT 1")
        )
      if "chastity_sub_can_delete_breaks" not in dynamic_columns:
        conn.execute(
          text("ALTER TABLE dynamics ADD COLUMN chastity_sub_can_delete_breaks BOOLEAN DEFAULT 1")
        )
      if "act_categories" not in dynamic_columns:
        conn.execute(text("ALTER TABLE dynamics ADD COLUMN act_categories TEXT DEFAULT ''"))

    user_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()
    }
    if user_columns and "push_enabled" not in user_columns:
      conn.execute(text("ALTER TABLE users ADD COLUMN push_enabled BOOLEAN DEFAULT 1"))

    tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "push_subscriptions" not in tables:
      conn.execute(
        text(
          "CREATE TABLE push_subscriptions ("
          "id VARCHAR(36) PRIMARY KEY, "
          "user_id VARCHAR(36) NOT NULL REFERENCES users(id), "
          "endpoint VARCHAR(512) NOT NULL UNIQUE, "
          "p256dh VARCHAR(256) NOT NULL, "
          "auth VARCHAR(128) NOT NULL, "
          "created_at DATETIME)"
        )
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_push_subscriptions_user_id ON push_subscriptions (user_id)")
      )

    task_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(tasks)")).fetchall()
    }
    if task_columns:
      if "created_by_membership_id" not in task_columns:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN created_by_membership_id VARCHAR(36)"))
      if "tags" not in task_columns:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN tags VARCHAR(500) DEFAULT ''"))
      if "approval_status" not in task_columns:
        conn.execute(
          text("ALTER TABLE tasks ADD COLUMN approval_status VARCHAR(32) DEFAULT 'approved'")
        )
      if "source" not in task_columns:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN source VARCHAR(32) DEFAULT 'dom'"))
      if "recurrence" not in task_columns:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN recurrence VARCHAR(32) DEFAULT 'none'"))
      if "due_at" not in task_columns:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN due_at DATETIME"))
      if "next_due_at" not in task_columns:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN next_due_at DATETIME"))
      if "act_id" not in task_columns:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN act_id VARCHAR(36)"))
      if "assigned_to_membership_id" not in task_columns:
        conn.execute(
          text("ALTER TABLE tasks ADD COLUMN assigned_to_membership_id VARCHAR(36)")
        )
      if "is_private" not in task_columns:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN is_private BOOLEAN DEFAULT 0"))

    membership_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(memberships)")).fetchall()
    }
    if "inbox_acked_at" not in membership_columns:
      conn.execute(text("ALTER TABLE memberships ADD COLUMN inbox_acked_at DATETIME"))
    if "interview_completed" not in membership_columns:
      conn.execute(
        text("ALTER TABLE memberships ADD COLUMN interview_completed BOOLEAN DEFAULT 0")
      )
    if "interview_summary" not in membership_columns:
      conn.execute(text("ALTER TABLE memberships ADD COLUMN interview_summary TEXT DEFAULT ''"))
    if "spti_data" not in membership_columns:
      conn.execute(text("ALTER TABLE memberships ADD COLUMN spti_data TEXT DEFAULT ''"))
    if "spti_completed_at" not in membership_columns:
      conn.execute(text("ALTER TABLE memberships ADD COLUMN spti_completed_at DATETIME"))
    if "share_kinks" not in membership_columns:
      conn.execute(text("ALTER TABLE memberships ADD COLUMN share_kinks BOOLEAN DEFAULT 0"))
    if "survey_skipped" not in membership_columns:
      conn.execute(text("ALTER TABLE memberships ADD COLUMN survey_skipped BOOLEAN DEFAULT 0"))

    user_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()
    }
    if user_columns:
      if "google_refresh_token" not in user_columns:
        conn.execute(text("ALTER TABLE users ADD COLUMN google_refresh_token TEXT DEFAULT ''"))
      if "google_tasks_list_id" not in user_columns:
        conn.execute(
          text("ALTER TABLE users ADD COLUMN google_tasks_list_id VARCHAR(128) DEFAULT '@default'")
        )

    task_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(tasks)")).fetchall()
    }
    if task_columns:
      if "public_code_word" not in task_columns:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN public_code_word VARCHAR(200) DEFAULT ''"))
      if "google_task_id" not in task_columns:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN google_task_id VARCHAR(128) DEFAULT ''"))

    dynamic_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if dynamic_columns:
      if "shared_llm_provider" not in dynamic_columns:
        conn.execute(text("ALTER TABLE dynamics ADD COLUMN shared_llm_provider VARCHAR(32) DEFAULT ''"))
      if "shared_llm_api_key" not in dynamic_columns:
        conn.execute(text("ALTER TABLE dynamics ADD COLUMN shared_llm_api_key VARCHAR(512) DEFAULT ''"))
      if "shared_llm_model" not in dynamic_columns:
        conn.execute(text("ALTER TABLE dynamics ADD COLUMN shared_llm_model VARCHAR(120) DEFAULT ''"))
      if "shared_llm_set_by_membership_id" not in dynamic_columns:
        conn.execute(text("ALTER TABLE dynamics ADD COLUMN shared_llm_set_by_membership_id VARCHAR(36)"))
      if "enabled_features" not in dynamic_columns:
        conn.execute(text("ALTER TABLE dynamics ADD COLUMN enabled_features TEXT DEFAULT ''"))

    tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "chastity_limit_proposals" not in tables:
      conn.execute(
        text(
          "CREATE TABLE chastity_limit_proposals ("
          "id VARCHAR(36) PRIMARY KEY, "
          "dynamic_id VARCHAR(36) NOT NULL REFERENCES dynamics(id), "
          "for_membership_id VARCHAR(36) NOT NULL REFERENCES memberships(id), "
          "proposed_max_hours INTEGER NOT NULL, "
          "rationale TEXT DEFAULT '', "
          "status VARCHAR(32) DEFAULT 'pending', "
          "proposed_by_membership_id VARCHAR(36) NOT NULL REFERENCES memberships(id), "
          "reviewed_by_membership_id VARCHAR(36) REFERENCES memberships(id), "
          "created_at DATETIME, "
          "reviewed_at DATETIME)"
        )
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_chastity_limit_proposals_dynamic_id "
          "ON chastity_limit_proposals (dynamic_id)"
        )
      )

    act_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(acts_of_submission)")).fetchall()
    }
    if "knowledge_focus" not in act_columns:
      conn.execute(
        text("ALTER TABLE acts_of_submission ADD COLUMN knowledge_focus VARCHAR(255) DEFAULT ''")
      )
    if "act_type_id" not in act_columns:
      conn.execute(text("ALTER TABLE acts_of_submission ADD COLUMN act_type_id VARCHAR(80) DEFAULT ''"))
    if "act_type_title" not in act_columns:
      conn.execute(text("ALTER TABLE acts_of_submission ADD COLUMN act_type_title VARCHAR(120) DEFAULT ''"))

    tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "ground_rules" in tables and "agreements" in tables:
      existing = conn.execute(text("SELECT COUNT(*) FROM agreements")).scalar() or 0
      if existing == 0:
        legacy_rows = conn.execute(
          text(
            "SELECT dynamic_id, approved_content, pending_content, "
            "pending_by_membership_id, pending_at, approved_at, "
            "approved_by_membership_id, updated_at FROM ground_rules"
          )
        ).fetchall()
        for row in legacy_rows:
          approved = (row[1] or "").strip()
          pending = (row[2] or "").strip()
          if not approved and not pending:
            continue
          import uuid

          agreement_id = str(uuid.uuid4())
          created_by = row[3] or row[6]
          if not created_by:
            member = conn.execute(
              text(
                "SELECT id FROM memberships WHERE dynamic_id = :dynamic_id LIMIT 1"
              ),
              {"dynamic_id": row[0]},
            ).fetchone()
            created_by = member[0] if member else agreement_id
          conn.execute(
            text(
              "INSERT INTO agreements (id, dynamic_id, title, approved_content, "
              "pending_content, pending_by_membership_id, pending_at, approved_at, "
              "approved_by_membership_id, created_by_membership_id, position, "
              "created_at, updated_at) VALUES "
              "(:id, :dynamic_id, :title, :approved, :pending, :pending_by, "
              ":pending_at, :approved_at, :approved_by, :created_by, 1, "
              ":updated_at, :updated_at)"
            ),
            {
              "id": agreement_id,
              "dynamic_id": row[0],
              "title": "Ground rules",
              "approved": approved,
              "pending": pending,
              "pending_by": row[3],
              "pending_at": row[4],
              "approved_at": row[5],
              "approved_by": row[6],
              "created_by": created_by,
              "updated_at": row[7],
            },
          )

    # Remap retired Gemini model IDs saved on users / shared dynamics.
    deprecated_models = {
      "gemini-2.0-flash": "gemini-3.5-flash",
      "gemini-2.0-flash-001": "gemini-3.5-flash",
      "gemini-2.0-flash-lite": "gemini-3.1-flash-lite",
      "gemini-2.0-flash-lite-001": "gemini-3.1-flash-lite",
      "gemini-2.5-flash": "gemini-3.5-flash",
      "gemini-2.5-flash-lite": "gemini-3.1-flash-lite",
      "gemini-1.5-pro": "gemini-3.5-flash",
      "gemini-1.5-flash": "gemini-3.5-flash",
      "gemini-pro": "gemini-3.5-flash",
      "gemini-pro-latest": "gemini-3.5-flash",
    }
    for old, new in deprecated_models.items():
      conn.execute(
        text("UPDATE users SET llm_model = :new WHERE llm_model = :old"),
        {"old": old, "new": new},
      )
      if dynamic_columns and "shared_llm_model" in dynamic_columns:
        conn.execute(
          text("UPDATE dynamics SET shared_llm_model = :new WHERE shared_llm_model = :old"),
          {"old": old, "new": new},
        )

    tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "spin_game_sessions" not in tables:
      conn.execute(
        text(
          "CREATE TABLE spin_game_sessions ("
          "id VARCHAR(36) PRIMARY KEY, "
          "dynamic_id VARCHAR(36) NOT NULL REFERENCES dynamics(id), "
          "created_by_membership_id VARCHAR(36) NOT NULL REFERENCES memberships(id), "
          "status VARCHAR(32) DEFAULT 'active', "
          "started_at DATETIME, "
          "updated_at DATETIME, "
          "secret_json TEXT DEFAULT '{}', "
          "public_json TEXT DEFAULT '{}')"
        )
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_spin_game_sessions_dynamic_id "
          "ON spin_game_sessions (dynamic_id)"
        )
      )

    user_columns = {row[1] for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()}
    if "biological_sex" not in user_columns:
      conn.execute(text("ALTER TABLE users ADD COLUMN biological_sex VARCHAR(32) DEFAULT ''"))

    dynamic_columns = {
      row[1] for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if "feelings_prompt_mode" not in dynamic_columns:
      conn.execute(
        text("ALTER TABLE dynamics ADD COLUMN feelings_prompt_mode VARCHAR(16) DEFAULT 'soft'")
      )
    if "feelings_require_end_of_day" not in dynamic_columns:
      conn.execute(
        text("ALTER TABLE dynamics ADD COLUMN feelings_require_end_of_day BOOLEAN DEFAULT 1")
      )

    chat_columns = {
      row[1] for row in conn.execute(text("PRAGMA table_info(chat_messages)")).fetchall()
    }
    if "action" not in chat_columns:
      conn.execute(text("ALTER TABLE chat_messages ADD COLUMN action VARCHAR(64) DEFAULT ''"))
    if "payload_json" not in chat_columns:
      conn.execute(text("ALTER TABLE chat_messages ADD COLUMN payload_json TEXT DEFAULT ''"))

    tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "feeling_checkins" not in tables:
      conn.execute(
        text(
          "CREATE TABLE feeling_checkins ("
          "id VARCHAR(36) PRIMARY KEY, "
          "dynamic_id VARCHAR(36) NOT NULL REFERENCES dynamics(id), "
          "for_membership_id VARCHAR(36) NOT NULL REFERENCES memberships(id), "
          "logged_by_membership_id VARCHAR(36) NOT NULL REFERENCES memberships(id), "
          "context VARCHAR(32) DEFAULT 'ad_hoc', "
          "selections_json TEXT DEFAULT '[]', "
          "org_entry_id VARCHAR(36), "
          "chastity_lockup_id VARCHAR(36), "
          "spin_session_id VARCHAR(36), "
          "occurred_at DATETIME, "
          "created_at DATETIME)"
        )
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_feeling_checkins_dynamic_id "
          "ON feeling_checkins (dynamic_id)"
        )
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_feeling_checkins_for_membership_id "
          "ON feeling_checkins (for_membership_id)"
        )
      )

    tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "feeling_emotions" not in tables:
      conn.execute(
        text(
          "CREATE TABLE feeling_emotions ("
          "id VARCHAR(80) PRIMARY KEY, "
          "label VARCHAR(80) NOT NULL, "
          "level INTEGER DEFAULT 1, "
          "parent_id VARCHAR(80) REFERENCES feeling_emotions(id), "
          "color VARCHAR(16) DEFAULT '', "
          "description TEXT DEFAULT '', "
          "sort_order INTEGER DEFAULT 0)"
        )
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_feeling_emotions_parent_id "
          "ON feeling_emotions (parent_id)"
        )
      )
    else:
      emotion_cols = {
        row[1]
        for row in conn.execute(text("PRAGMA table_info(feeling_emotions)")).fetchall()
      }
      if "description" not in emotion_cols:
        conn.execute(
          text("ALTER TABLE feeling_emotions ADD COLUMN description TEXT DEFAULT ''")
        )
    if "feeling_checkin_selections" not in tables:
      conn.execute(
        text(
          "CREATE TABLE feeling_checkin_selections ("
          "id VARCHAR(36) PRIMARY KEY, "
          "checkin_id VARCHAR(36) NOT NULL REFERENCES feeling_checkins(id), "
          "emotion_id VARCHAR(80) NOT NULL REFERENCES feeling_emotions(id))"
        )
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_feeling_checkin_selections_checkin_id "
          "ON feeling_checkin_selections (checkin_id)"
        )
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_feeling_checkin_selections_emotion_id "
          "ON feeling_checkin_selections (emotion_id)"
        )
      )

    # Repair inverted chastity intervals that inflate % locked / hub subtitles
    chastity_tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "chastity_breaks" in chastity_tables:
      conn.execute(
        text(
          "UPDATE chastity_breaks SET ended_at = started_at "
          "WHERE ended_at IS NOT NULL AND ended_at < started_at"
        )
      )
    if "chastity_lockups" in chastity_tables:
      conn.execute(
        text(
          "UPDATE chastity_lockups SET ended_at = started_at "
          "WHERE ended_at IS NOT NULL AND ended_at < started_at"
        )
      )

    # Sex & orgasm tracking: couple fields + per-dynamic prefs
    dynamic_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if "org_tracking_prefs" not in dynamic_columns:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN org_tracking_prefs TEXT DEFAULT ''"))
    if "chastity_goals" not in dynamic_columns:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN chastity_goals TEXT DEFAULT ''"))

    # Self-reported punishments
    tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "punishment_reports" not in tables:
      conn.execute(
        text(
          """
          CREATE TABLE punishment_reports (
            id VARCHAR(36) PRIMARY KEY,
            dynamic_id VARCHAR(36) NOT NULL,
            reported_by_membership_id VARCHAR(36) NOT NULL,
            action_text TEXT DEFAULT '',
            status VARCHAR(32) DEFAULT 'pending',
            applied_changes TEXT DEFAULT '[]',
            ideas TEXT DEFAULT '[]',
            remind_at DATETIME,
            resolved_at DATETIME,
            resolved_by_membership_id VARCHAR(36),
            created_at DATETIME
          )
          """
        )
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_punishment_reports_dynamic_id ON punishment_reports (dynamic_id)")
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_punishment_reports_reported_by "
          "ON punishment_reports (reported_by_membership_id)"
        )
      )
    else:
      punish_cols = {
        row[1]
        for row in conn.execute(text("PRAGMA table_info(punishment_reports)")).fetchall()
      }
      if "remind_at" not in punish_cols:
        conn.execute(text("ALTER TABLE punishment_reports ADD COLUMN remind_at DATETIME"))
      if "resolved_at" not in punish_cols:
        conn.execute(text("ALTER TABLE punishment_reports ADD COLUMN resolved_at DATETIME"))
      if "resolved_by_membership_id" not in punish_cols:
        conn.execute(
          text("ALTER TABLE punishment_reports ADD COLUMN resolved_by_membership_id VARCHAR(36)")
        )
      # Older rows used logged/applied — normalize open confessions to pending
      conn.execute(
        text(
          "UPDATE punishment_reports SET status='pending' "
          "WHERE status IN ('logged') AND (applied_changes IS NULL OR applied_changes='' OR applied_changes='[]')"
        )
      )

    org_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(org_tracking_entries)")).fetchall()
    }
    if org_columns:
      if "location" not in org_columns:
        conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN location VARCHAR(120) DEFAULT ''"))
      if "initiated_by_membership_id" not in org_columns:
        conn.execute(
          text("ALTER TABLE org_tracking_entries ADD COLUMN initiated_by_membership_id VARCHAR(36)")
        )
      if "protection" not in org_columns:
        conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN protection VARCHAR(32) DEFAULT ''"))
      if "satisfaction" not in org_columns:
        conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN satisfaction INTEGER"))
      if "edging_count" not in org_columns:
        conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN edging_count INTEGER"))
      if "notes_private" not in org_columns:
        conn.execute(
          text("ALTER TABLE org_tracking_entries ADD COLUMN notes_private BOOLEAN DEFAULT 0")
        )

    # Feelings check-ins: optional horny intensity (0–10)
    checkin_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(feeling_checkins)")).fetchall()
    }
    if checkin_cols and "horny_level" not in checkin_cols:
      conn.execute(text("ALTER TABLE feeling_checkins ADD COLUMN horny_level INTEGER"))

    # Chat images: Dom lock / permission unlock
    chat_msg_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(chat_messages)")).fetchall()
    }
    if chat_msg_cols:
      if "image_locked" not in chat_msg_cols:
        conn.execute(
          text("ALTER TABLE chat_messages ADD COLUMN image_locked BOOLEAN DEFAULT 0")
        )
      if "image_unlock_granted" not in chat_msg_cols:
        conn.execute(
          text(
            "ALTER TABLE chat_messages ADD COLUMN image_unlock_granted BOOLEAN DEFAULT 0"
          )
        )
      if "edited_at" not in chat_msg_cols:
        conn.execute(text("ALTER TABLE chat_messages ADD COLUMN edited_at DATETIME"))

    dynamic_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if dynamic_columns:
      if "assistant_tone" not in dynamic_columns:
        conn.execute(
          text("ALTER TABLE dynamics ADD COLUMN assistant_tone VARCHAR(32) DEFAULT 'balanced'")
        )
      if "assistant_extra_instructions" not in dynamic_columns:
        conn.execute(
          text("ALTER TABLE dynamics ADD COLUMN assistant_extra_instructions TEXT DEFAULT ''")
        )

    # Context library: server files + AI subject tags
    context_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(context_links)")).fetchall()
    }
    if context_cols:
      if "subject" not in context_cols:
        conn.execute(text("ALTER TABLE context_links ADD COLUMN subject VARCHAR(32) DEFAULT 'other'"))
      if "filename" not in context_cols:
        conn.execute(text("ALTER TABLE context_links ADD COLUMN filename VARCHAR(255) DEFAULT ''"))
      if "mime_type" not in context_cols:
        conn.execute(text("ALTER TABLE context_links ADD COLUMN mime_type VARCHAR(120) DEFAULT ''"))
      if "file_size" not in context_cols:
        conn.execute(text("ALTER TABLE context_links ADD COLUMN file_size INTEGER DEFAULT 0"))
      if "use_for_ai" not in context_cols:
        conn.execute(text("ALTER TABLE context_links ADD COLUMN use_for_ai BOOLEAN DEFAULT 1"))
      if "partner_visible" not in context_cols:
        conn.execute(
          text("ALTER TABLE context_links ADD COLUMN partner_visible BOOLEAN DEFAULT 1")
        )
      # One-time backfill subject from legacy category
      try:
        conn.execute(
          text(
            "CREATE TABLE IF NOT EXISTS ubetra_migrations ("
            "name VARCHAR(120) PRIMARY KEY, applied_at DATETIME)"
          )
        )
        done = conn.execute(
          text("SELECT 1 FROM ubetra_migrations WHERE name = 'context_subject_v1' LIMIT 1")
        ).fetchone()
        if not done:
          conn.execute(
            text(
              "UPDATE context_links SET subject = CASE category "
              "WHEN 'fictional_story' THEN 'stories' "
              "WHEN 'scene_inspiration' THEN 'scenes' "
              "ELSE 'other' END "
              "WHERE subject IS NULL OR subject = '' OR subject = 'other'"
            )
          )
          conn.execute(
            text(
              "INSERT OR IGNORE INTO ubetra_migrations (name, applied_at) "
              "VALUES ('context_subject_v1', CURRENT_TIMESTAMP)"
            )
          )
      except Exception:
        pass

    conn.execute(
      text(
        """
        CREATE TABLE IF NOT EXISTS journal_entries (
          id VARCHAR(36) PRIMARY KEY,
          dynamic_id VARCHAR(36) NOT NULL,
          membership_id VARCHAR(36) NOT NULL,
          title VARCHAR(200) DEFAULT '',
          body TEXT DEFAULT '',
          use_for_ai BOOLEAN DEFAULT 1,
          llm_assisted BOOLEAN DEFAULT 0,
          partner_visible BOOLEAN DEFAULT 1,
          created_at DATETIME,
          updated_at DATETIME
        )
        """
      )
    )
    conn.execute(
      text("CREATE INDEX IF NOT EXISTS ix_journal_entries_dynamic_id ON journal_entries (dynamic_id)")
    )
    conn.execute(
      text(
        "CREATE INDEX IF NOT EXISTS ix_journal_entries_membership_id ON journal_entries (membership_id)"
      )
    )

    journal_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(journal_entries)")).fetchall()
    }
    if journal_cols and "partner_visible" not in journal_cols:
      conn.execute(
        text("ALTER TABLE journal_entries ADD COLUMN partner_visible BOOLEAN DEFAULT 1")
      )

    conn.execute(
      text(
        """
        CREATE TABLE IF NOT EXISTS native_push_tokens (
          id VARCHAR(36) PRIMARY KEY,
          user_id VARCHAR(36) NOT NULL,
          token VARCHAR(512) NOT NULL UNIQUE,
          platform VARCHAR(32) DEFAULT 'android',
          app_id VARCHAR(64) DEFAULT 'ubetra-android',
          created_at DATETIME,
          updated_at DATETIME
        )
        """
      )
    )
    conn.execute(
      text("CREATE INDEX IF NOT EXISTS ix_native_push_tokens_user_id ON native_push_tokens (user_id)")
    )
    conn.execute(
      text("CREATE INDEX IF NOT EXISTS ix_native_push_tokens_token ON native_push_tokens (token)")
    )

    # Core knowledge table (create_all normally creates it; ensure for older DBs)
    conn.execute(
      text(
        """
        CREATE TABLE IF NOT EXISTS core_knowledge (
          id VARCHAR(36) PRIMARY KEY,
          membership_id VARCHAR(36) NOT NULL UNIQUE,
          relationship_context TEXT DEFAULT '',
          distance TEXT DEFAULT '',
          space TEXT DEFAULT '',
          budget TEXT DEFAULT '',
          about_you TEXT DEFAULT '',
          desires TEXT DEFAULT '',
          submitted BOOLEAN DEFAULT 0,
          updated_at DATETIME
        )
        """
      )
    )
    conn.execute(
      text(
        "CREATE INDEX IF NOT EXISTS ix_core_knowledge_membership_id "
        "ON core_knowledge (membership_id)"
      )
    )

    dynamic_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if "task_tag_presets" not in dynamic_columns:
      conn.execute(
        text(
          "ALTER TABLE dynamics ADD COLUMN task_tag_presets TEXT DEFAULT "
          "'Domestic,Health / Hygiene,Sensual,Sexual'"
        )
      )

    task_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(tasks)")).fetchall()
    }
    if "paused" not in task_columns:
      conn.execute(text("ALTER TABLE tasks ADD COLUMN paused BOOLEAN DEFAULT 0"))
    if "makeup_status" not in task_columns:
      conn.execute(
        text("ALTER TABLE tasks ADD COLUMN makeup_status VARCHAR(16) DEFAULT 'none'")
      )
    if "makeup_note" not in task_columns:
      conn.execute(text("ALTER TABLE tasks ADD COLUMN makeup_note TEXT DEFAULT ''"))
    if "makeup_requested_at" not in task_columns:
      conn.execute(text("ALTER TABLE tasks ADD COLUMN makeup_requested_at DATETIME"))
    if "makeup_granted_at" not in task_columns:
      conn.execute(text("ALTER TABLE tasks ADD COLUMN makeup_granted_at DATETIME"))

    lockup_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(chastity_lockups)")).fetchall()
    }
    if "show_planned_end" not in lockup_columns:
      conn.execute(
        text("ALTER TABLE chastity_lockups ADD COLUMN show_planned_end BOOLEAN DEFAULT 0")
      )

    user_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()
    }
    for col, ddl in [
      ("llm_base_url", "ALTER TABLE users ADD COLUMN llm_base_url VARCHAR(512) DEFAULT ''"),
      ("google_fitness_scopes", "ALTER TABLE users ADD COLUMN google_fitness_scopes VARCHAR(255) DEFAULT ''"),
      ("garmin_access_token", "ALTER TABLE users ADD COLUMN garmin_access_token TEXT DEFAULT ''"),
      ("garmin_refresh_token", "ALTER TABLE users ADD COLUMN garmin_refresh_token TEXT DEFAULT ''"),
      ("garmin_token_expires_at", "ALTER TABLE users ADD COLUMN garmin_token_expires_at DATETIME"),
      ("apple_health_connected", "ALTER TABLE users ADD COLUMN apple_health_connected BOOLEAN DEFAULT 0"),
    ]:
      if col not in user_columns:
        conn.execute(text(ddl))

    dynamic_columns = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if "shared_llm_base_url" not in dynamic_columns:
      conn.execute(
        text("ALTER TABLE dynamics ADD COLUMN shared_llm_base_url VARCHAR(512) DEFAULT ''")
      )

    tables = {
      row[0]
      for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    }
    if "password_reset_challenges" not in tables:
      conn.execute(
        text(
          "CREATE TABLE password_reset_challenges ("
          "id VARCHAR(36) PRIMARY KEY,"
          "user_id VARCHAR(36) NOT NULL,"
          "code_hash VARCHAR(255) NOT NULL,"
          "token_hash VARCHAR(255) NOT NULL,"
          "expires_at DATETIME NOT NULL,"
          "consumed_at DATETIME,"
          "created_at DATETIME"
          ")"
        )
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_password_reset_challenges_user_id "
          "ON password_reset_challenges (user_id)"
        )
      )

    if "sleep_sessions" not in tables:
      conn.execute(
        text(
          "CREATE TABLE sleep_sessions ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "subject_membership_id VARCHAR(36) NOT NULL,"
          "source VARCHAR(32) DEFAULT 'manual',"
          "external_id VARCHAR(191) DEFAULT '',"
          "start_at DATETIME NOT NULL,"
          "end_at DATETIME NOT NULL,"
          "duration_min INTEGER DEFAULT 0,"
          "sleep_score INTEGER,"
          "stages_json TEXT DEFAULT '',"
          "notes TEXT DEFAULT '',"
          "synced_at DATETIME,"
          "created_at DATETIME"
          ")"
        )
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_sleep_sessions_dynamic_id ON sleep_sessions (dynamic_id)")
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_sleep_sessions_subject "
          "ON sleep_sessions (subject_membership_id)"
        )
      )

    if "manga_comics" not in tables:
      conn.execute(
        text(
          "CREATE TABLE manga_comics ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "created_by_membership_id VARCHAR(36) NOT NULL,"
          "year_month VARCHAR(7) NOT NULL,"
          "title VARCHAR(200) DEFAULT '',"
          "mode VARCHAR(32) DEFAULT 'script',"
          "status VARCHAR(32) DEFAULT 'draft',"
          "warnings_json TEXT DEFAULT '',"
          "created_at DATETIME,"
          "updated_at DATETIME"
          ")"
        )
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_manga_comics_dynamic_id ON manga_comics (dynamic_id)")
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_manga_comics_year_month ON manga_comics (year_month)")
      )

    if "manga_panels" not in tables:
      conn.execute(
        text(
          "CREATE TABLE manga_panels ("
          "id VARCHAR(36) PRIMARY KEY,"
          "comic_id VARCHAR(36) NOT NULL,"
          "position INTEGER DEFAULT 0,"
          "caption TEXT DEFAULT '',"
          "dialogue TEXT DEFAULT '',"
          "visual_prompt TEXT DEFAULT '',"
          "image_data TEXT DEFAULT '',"
          "image_error TEXT DEFAULT ''"
          ")"
        )
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_manga_panels_comic_id ON manga_panels (comic_id)")
      )

    # Multi AI connections + per-tool routing (v0.85)
    user_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()
    }
    if "default_ai_service_id" not in user_cols:
      conn.execute(text("ALTER TABLE users ADD COLUMN default_ai_service_id VARCHAR(36)"))
    if "adult_ai_service_id" not in user_cols:
      conn.execute(text("ALTER TABLE users ADD COLUMN adult_ai_service_id VARCHAR(36)"))

    dyn_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if "ai_tool_routes" not in dyn_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN ai_tool_routes TEXT DEFAULT '{}'"))

    tables = {
      row[0]
      for row in conn.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
      ).fetchall()
    }
    if "ai_services" not in tables:
      conn.execute(
        text(
          "CREATE TABLE ai_services ("
          "id VARCHAR(36) PRIMARY KEY,"
          "owner_user_id VARCHAR(36) NOT NULL,"
          "dynamic_id VARCHAR(36),"
          "name VARCHAR(120) DEFAULT 'AI connection',"
          "provider VARCHAR(32) DEFAULT 'gemini',"
          "api_key VARCHAR(512) DEFAULT '',"
          "model VARCHAR(120) DEFAULT '',"
          "image_model VARCHAR(120) DEFAULT '',"
          "base_url VARCHAR(512) DEFAULT '',"
          "purpose VARCHAR(32) DEFAULT 'general',"
          "cap_text BOOLEAN,"
          "cap_text_nsfw BOOLEAN,"
          "cap_image BOOLEAN,"
          "cap_image_nsfw BOOLEAN,"
          "last_tested_at DATETIME,"
          "test_log TEXT DEFAULT '',"
          "created_at DATETIME,"
          "updated_at DATETIME"
          ")"
        )
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_ai_services_owner_user_id ON ai_services (owner_user_id)")
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_ai_services_dynamic_id ON ai_services (dynamic_id)")
      )

    dyn_cols2 = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if "chat_clear_dom_only" not in dyn_cols2:
      conn.execute(
        text("ALTER TABLE dynamics ADD COLUMN chat_clear_dom_only BOOLEAN DEFAULT 0")
      )

    mem_cols_bubble = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(memberships)")).fetchall()
    }
    if "chat_bubble_color" not in mem_cols_bubble:
      conn.execute(
        text("ALTER TABLE memberships ADD COLUMN chat_bubble_color VARCHAR(16) DEFAULT ''")
      )

    tables_cycle = {
      row[0]
      for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    }
    if "cycle_logs" not in tables_cycle:
      conn.execute(
        text(
          "CREATE TABLE cycle_logs ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "subject_membership_id VARCHAR(36) NOT NULL,"
          "day VARCHAR(10) NOT NULL,"
          "flow VARCHAR(16) DEFAULT 'none',"
          "symptoms_json TEXT DEFAULT '[]',"
          "notes TEXT DEFAULT '',"
          "source VARCHAR(32) DEFAULT 'manual',"
          "external_id VARCHAR(191) DEFAULT '',"
          "created_at DATETIME,"
          "updated_at DATETIME,"
          "CONSTRAINT uq_cycle_person_day UNIQUE (dynamic_id, subject_membership_id, day)"
          ")"
        )
      )
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_cycle_logs_dynamic_id ON cycle_logs (dynamic_id)"))
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_cycle_logs_subject ON cycle_logs (subject_membership_id)")
      )

    task_cols_web = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(tasks)")).fetchall()
    }
    if "web_url" not in task_cols_web:
      conn.execute(text("ALTER TABLE tasks ADD COLUMN web_url VARCHAR(500) DEFAULT ''"))
    if "web_minutes" not in task_cols_web:
      conn.execute(text("ALTER TABLE tasks ADD COLUMN web_minutes INTEGER"))

    tables_kiosk = {
      row[0]
      for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    }
    if "kiosk_visits" not in tables_kiosk:
      conn.execute(
        text(
          "CREATE TABLE kiosk_visits ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "membership_id VARCHAR(36) NOT NULL,"
          "url VARCHAR(500) DEFAULT '',"
          "title VARCHAR(200) DEFAULT '',"
          "source VARCHAR(32) DEFAULT 'manual',"
          "started_at DATETIME,"
          "ended_at DATETIME,"
          "duration_sec INTEGER DEFAULT 0"
          ")"
        )
      )
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_kiosk_visits_dynamic_id ON kiosk_visits (dynamic_id)"))
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_kiosk_visits_membership_id ON kiosk_visits (membership_id)"))
    if "web_play_apps" not in tables_kiosk:
      conn.execute(
        text(
          "CREATE TABLE web_play_apps ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "created_by_membership_id VARCHAR(36) NOT NULL,"
          "title VARCHAR(120) DEFAULT '',"
          "url VARCHAR(500) DEFAULT '',"
          "notes TEXT DEFAULT '',"
          "duration_min INTEGER,"
          "position INTEGER DEFAULT 0,"
          "created_at DATETIME"
          ")"
        )
      )
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_web_play_apps_dynamic_id ON web_play_apps (dynamic_id)"))

    vault_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(vault_images)")).fetchall()
    }
    if vault_cols and "media_kind" not in vault_cols:
      conn.execute(text("ALTER TABLE vault_images ADD COLUMN media_kind VARCHAR(16) DEFAULT 'image'"))

    tables_video = {
      row[0]
      for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    }
    if "video_calls" not in tables_video:
      conn.execute(
        text(
          "CREATE TABLE video_calls ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "caller_membership_id VARCHAR(36) NOT NULL,"
          "callee_membership_id VARCHAR(36) NOT NULL,"
          "status VARCHAR(16) DEFAULT 'ringing',"
          "controls_json TEXT DEFAULT '{}',"
          "created_at DATETIME,"
          "answered_at DATETIME,"
          "ended_at DATETIME,"
          "ended_by_membership_id VARCHAR(36)"
          ")"
        )
      )
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_video_calls_dynamic_id ON video_calls (dynamic_id)"))
    if "video_call_signals" not in tables_video:
      conn.execute(
        text(
          "CREATE TABLE video_call_signals ("
          "id VARCHAR(36) PRIMARY KEY,"
          "call_id VARCHAR(36) NOT NULL,"
          "sender_membership_id VARCHAR(36) NOT NULL,"
          "kind VARCHAR(16) DEFAULT 'ice',"
          "payload TEXT DEFAULT '',"
          "created_at DATETIME"
          ")"
        )
      )
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_video_call_signals_call_id ON video_call_signals (call_id)"))

    user_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()
    }
    if "ai_enabled" not in user_cols:
      conn.execute(text("ALTER TABLE users ADD COLUMN ai_enabled BOOLEAN DEFAULT 1"))
    if "ai_share_flags" not in user_cols:
      conn.execute(text("ALTER TABLE users ADD COLUMN ai_share_flags TEXT DEFAULT ''"))

    dynamic_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if "auto_punish_rules" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN auto_punish_rules TEXT DEFAULT ''"))
    if "feelings_prompt_after_events" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN feelings_prompt_after_events BOOLEAN DEFAULT 1"))
    if "feelings_notify_inbox" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN feelings_notify_inbox BOOLEAN DEFAULT 0"))

    task_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(tasks)")).fetchall()
    }
    if task_cols:
      if "change_request_type" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN change_request_type VARCHAR(16) DEFAULT ''"))
      if "change_request_note" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN change_request_note TEXT DEFAULT ''"))
      if "change_request_proposed_content" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN change_request_proposed_content TEXT DEFAULT ''"))
      if "change_request_at" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN change_request_at DATETIME"))
      if "auto_punish_applied_at" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN auto_punish_applied_at DATETIME"))
      if "completed_late" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN completed_late BOOLEAN DEFAULT 0"))
      if "late_ack_at" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN late_ack_at DATETIME"))
      if "late_ack_action" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN late_ack_action VARCHAR(16) DEFAULT ''"))
      if "remind_at" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN remind_at DATETIME"))
      if "remind_every_minutes" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN remind_every_minutes INTEGER"))
      if "due_soon_notified_at" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN due_soon_notified_at DATETIME"))
      if "available_notified_at" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN available_notified_at DATETIME"))
      if "due_notify_lead_minutes" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN due_notify_lead_minutes INTEGER"))
      if "reminder_offsets" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN reminder_offsets TEXT"))
        conn.execute(
          text(
            "UPDATE tasks SET reminder_offsets = '[' || due_notify_lead_minutes || ']' "
            "WHERE due_notify_lead_minutes IS NOT NULL"
          )
        )
      if "due_reminders_sent" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN due_reminders_sent TEXT DEFAULT ''"))
      if "overdue_notified_at" not in task_cols:
        conn.execute(text("ALTER TABLE tasks ADD COLUMN overdue_notified_at DATETIME"))
        conn.execute(
          text(
            "UPDATE tasks SET overdue_notified_at = CURRENT_TIMESTAMP "
            "WHERE completed_at IS NULL "
            "AND COALESCE(next_due_at, due_at) IS NOT NULL "
            "AND COALESCE(next_due_at, due_at) < CURRENT_TIMESTAMP"
          )
        )

    user_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()
    }
    if "timezone" not in user_cols:
      conn.execute(text("ALTER TABLE users ADD COLUMN timezone VARCHAR(64) DEFAULT ''"))
    if "task_reminder_offsets" not in user_cols:
      conn.execute(text("ALTER TABLE users ADD COLUMN task_reminder_offsets TEXT DEFAULT '[15]'"))
      if "task_due_lead_minutes" in user_cols:
        conn.execute(
          text(
            "UPDATE users SET task_reminder_offsets = "
            "'[' || COALESCE(task_due_lead_minutes, 15) || ']'"
          )
        )

    dynamic_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if "task_push_enabled" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN task_push_enabled BOOLEAN DEFAULT 1"))
    if "task_reminder_offsets" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN task_reminder_offsets TEXT DEFAULT '[15]'"))
      if "task_due_lead_minutes" in dynamic_cols:
        conn.execute(
          text(
            "UPDATE dynamics SET task_reminder_offsets = "
            "'[' || COALESCE(task_due_lead_minutes, 15) || ']'"
          )
        )
    if "task_complete_notify" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN task_complete_notify BOOLEAN DEFAULT 1"))
    if "task_completed_history_days" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN task_completed_history_days INTEGER DEFAULT 9"))
    if "ml_censor_mode" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN ml_censor_mode VARCHAR(16) DEFAULT 'client'"))
    # One-time: old default was off. Flip remaining off/empty rows to on-device client.
    # Later deliberate "off" choices stay off because this runs only once.
    try:
      conn.execute(
        text(
          "CREATE TABLE IF NOT EXISTS ubetra_migrations ("
          "name VARCHAR(120) PRIMARY KEY, applied_at DATETIME)"
        )
      )
      censor_done = conn.execute(
        text("SELECT 1 FROM ubetra_migrations WHERE name = 'ml_censor_default_client_v1' LIMIT 1")
      ).fetchone()
      if not censor_done:
        conn.execute(
          text(
            "UPDATE dynamics SET ml_censor_mode = 'client' "
            "WHERE ml_censor_mode IS NULL OR ml_censor_mode = '' OR ml_censor_mode = 'off'"
          )
        )
        conn.execute(
          text(
            "INSERT OR IGNORE INTO ubetra_migrations (name, applied_at) "
            "VALUES ('ml_censor_default_client_v1', CURRENT_TIMESTAMP)"
          )
        )
    except Exception:
      pass
    if "training_regimen_state" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN training_regimen_state TEXT DEFAULT ''"))
    if "instructor_config" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN instructor_config TEXT DEFAULT ''"))
    if "instructor_live" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN instructor_live TEXT DEFAULT ''"))
    tables_instructor = {
      row[0]
      for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    }
    if "instructor_sessions" not in tables_instructor:
      conn.execute(
        text(
          "CREATE TABLE instructor_sessions ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "membership_id VARCHAR(36) NOT NULL,"
          "title VARCHAR(200) DEFAULT '',"
          "source VARCHAR(32) DEFAULT 'manual',"
          "started_at DATETIME,"
          "ended_at DATETIME,"
          "duration_sec INTEGER DEFAULT 0,"
          "task_id VARCHAR(36)"
          ")"
        )
      )
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_instructor_sessions_dynamic_id ON instructor_sessions (dynamic_id)"))
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_instructor_sessions_membership_id ON instructor_sessions (membership_id)"))

    dynamic_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if "standing_targets" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN standing_targets TEXT DEFAULT ''"))

    mem_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(memberships)")).fetchall()
    }
    if "interview_answers" not in mem_cols:
      conn.execute(text("ALTER TABLE memberships ADD COLUMN interview_answers TEXT DEFAULT ''"))

    tables_assistant = {
      row[0]
      for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    }
    if "assistant_threads" not in tables_assistant:
      conn.execute(
        text(
          "CREATE TABLE assistant_threads ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "membership_id VARCHAR(36) NOT NULL,"
          "subject_id VARCHAR(64) NOT NULL,"
          "related_entity_id VARCHAR(36) DEFAULT '',"
          "unread BOOLEAN DEFAULT 1,"
          "created_at DATETIME,"
          "updated_at DATETIME"
          ")"
        )
      )
      conn.execute(
        text(
          "CREATE UNIQUE INDEX IF NOT EXISTS uq_assistant_thread_subject "
          "ON assistant_threads (dynamic_id, membership_id, subject_id, related_entity_id)"
        )
      )
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_assistant_threads_dynamic_id ON assistant_threads (dynamic_id)"))
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_assistant_threads_membership_id ON assistant_threads (membership_id)"))
    if "assistant_messages" not in tables_assistant:
      conn.execute(
        text(
          "CREATE TABLE assistant_messages ("
          "id VARCHAR(36) PRIMARY KEY,"
          "thread_id VARCHAR(36) NOT NULL,"
          "role VARCHAR(16) DEFAULT 'assistant',"
          "content TEXT DEFAULT '',"
          "suggestions_json TEXT DEFAULT '[]',"
          "created_at DATETIME"
          ")"
        )
      )
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_assistant_messages_thread_id ON assistant_messages (thread_id)"))

    dynamic_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if "assistant_permissions" not in dynamic_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN assistant_permissions TEXT DEFAULT ''"))

    tables_change = {
      row[0]
      for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    }
    if "assistant_change_log" not in tables_change:
      conn.execute(
        text(
          "CREATE TABLE assistant_change_log ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "membership_id VARCHAR(36) NOT NULL,"
          "subject_id VARCHAR(64) DEFAULT '',"
          "action VARCHAR(64) DEFAULT '',"
          "summary VARCHAR(400) DEFAULT '',"
          "payload_json TEXT DEFAULT '{}',"
          "created_at DATETIME"
          ")"
        )
      )
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_assistant_change_log_dynamic_id ON assistant_change_log (dynamic_id)"))
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_assistant_change_log_membership_id ON assistant_change_log (membership_id)"))
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_assistant_change_log_created_at ON assistant_change_log (created_at)"))

    chat_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(chat_messages)")).fetchall()
    }
    if chat_cols and "cleared_at" not in chat_cols:
      conn.execute(text("ALTER TABLE chat_messages ADD COLUMN cleared_at DATETIME"))
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_messages_cleared_at ON chat_messages (cleared_at)"))

    asst_msg_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(assistant_messages)")).fetchall()
    }
    if asst_msg_cols and "cleared_at" not in asst_msg_cols:
      conn.execute(text("ALTER TABLE assistant_messages ADD COLUMN cleared_at DATETIME"))
      conn.execute(text("CREATE INDEX IF NOT EXISTS ix_assistant_messages_cleared_at ON assistant_messages (cleared_at)"))

    dyn_feat_cols = {
      row[1]
      for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
    }
    if dyn_feat_cols and "features_onboarded" not in dyn_feat_cols:
      conn.execute(text("ALTER TABLE dynamics ADD COLUMN features_onboarded BOOLEAN DEFAULT 0"))

    tables_edge = {
      row[0]
      for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    }
    if "edge_guard_domains" not in tables_edge:
      conn.execute(
        text(
          "CREATE TABLE edge_guard_domains ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "membership_id VARCHAR(36) NOT NULL,"
          "domain VARCHAR(253) NOT NULL,"
          "added_by VARCHAR(36) DEFAULT '',"
          "created_at DATETIME,"
          "removal_requested_at DATETIME"
          ")"
        )
      )
      conn.execute(
        text(
          "CREATE UNIQUE INDEX IF NOT EXISTS uq_edge_guard_domain "
          "ON edge_guard_domains (dynamic_id, membership_id, domain)"
        )
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_edge_guard_domains_dynamic_id ON edge_guard_domains (dynamic_id)")
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_edge_guard_domains_membership_id "
          "ON edge_guard_domains (membership_id)"
        )
      )
    if "edge_guard_policy" not in tables_edge:
      conn.execute(
        text(
          "CREATE TABLE edge_guard_policy ("
          "id VARCHAR(36) PRIMARY KEY,"
          "dynamic_id VARCHAR(36) NOT NULL,"
          "membership_id VARCHAR(36) NOT NULL,"
          "locked BOOLEAN DEFAULT 0,"
          "require_enabled BOOLEAN DEFAULT 0,"
          "last_heartbeat DATETIME,"
          "last_status TEXT DEFAULT '{}',"
          "off_notified_at DATETIME,"
          "stale_notified_at DATETIME,"
          "created_at DATETIME,"
          "updated_at DATETIME"
          ")"
        )
      )
      conn.execute(
        text(
          "CREATE UNIQUE INDEX IF NOT EXISTS uq_edge_guard_policy "
          "ON edge_guard_policy (dynamic_id, membership_id)"
        )
      )
      conn.execute(
        text("CREATE INDEX IF NOT EXISTS ix_edge_guard_policy_dynamic_id ON edge_guard_policy (dynamic_id)")
      )
      conn.execute(
        text(
          "CREATE INDEX IF NOT EXISTS ix_edge_guard_policy_membership_id "
          "ON edge_guard_policy (membership_id)"
        )
      )

    _migrate_1_14(conn)


def _migrate_1_14(conn) -> None:
  import json
  import uuid

  def cols(table: str) -> set[str]:
    try:
      return {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()}
    except Exception:
      return set()

  task_cols = cols("tasks")
  if task_cols and "recurrence_interval" not in task_cols:
    conn.execute(text("ALTER TABLE tasks ADD COLUMN recurrence_interval INTEGER"))
  if task_cols and "occurrence_scheduled_at" not in task_cols:
    conn.execute(text("ALTER TABLE tasks ADD COLUMN occurrence_scheduled_at DATETIME"))

  membership_cols = cols("memberships")
  if membership_cols and "inbox_task_ack_at" not in membership_cols:
    conn.execute(text("ALTER TABLE memberships ADD COLUMN inbox_task_ack_at DATETIME"))
  if membership_cols and "inbox_late_ack_at" not in membership_cols:
    conn.execute(text("ALTER TABLE memberships ADD COLUMN inbox_late_ack_at DATETIME"))

  dynamic_cols = cols("dynamics")
  if dynamic_cols and "chastity_auto_relock_after_orgasm" not in dynamic_cols:
    conn.execute(
      text("ALTER TABLE dynamics ADD COLUMN chastity_auto_relock_after_orgasm BOOLEAN DEFAULT 1")
    )
  if dynamic_cols and "chastity_unlock_presets" not in dynamic_cols:
    conn.execute(text("ALTER TABLE dynamics ADD COLUMN chastity_unlock_presets TEXT DEFAULT ''"))
  if dynamic_cols and "task_tag_presets" in dynamic_cols:
    rows = conn.execute(text("SELECT id, task_tag_presets FROM dynamics")).fetchall()
    for dyn_id, raw in rows:
      current = [part.strip() for part in (raw or "").split(",") if part.strip()]
      if any(part.lower() == "submission" for part in current):
        continue
      current.append("Submission")
      conn.execute(
        text("UPDATE dynamics SET task_tag_presets = :presets WHERE id = :id"),
        {"presets": ",".join(current), "id": dyn_id},
      )

  org_cols = cols("org_tracking_entries")
  if org_cols and "goal_unmet" not in org_cols:
    conn.execute(text("ALTER TABLE org_tracking_entries ADD COLUMN goal_unmet BOOLEAN DEFAULT 0"))
  lock_cols = cols("chastity_lockups")
  if lock_cols and "goal_unmet" not in lock_cols:
    conn.execute(text("ALTER TABLE chastity_lockups ADD COLUMN goal_unmet BOOLEAN DEFAULT 0"))

  tables = {
    row[0]
    for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
  }
  if "task_completions" not in tables:
    conn.execute(
      text(
        "CREATE TABLE task_completions ("
        "id VARCHAR(36) PRIMARY KEY,"
        "task_id VARCHAR(36) NOT NULL,"
        "dynamic_id VARCHAR(36) NOT NULL,"
        "membership_id VARCHAR(36) NOT NULL,"
        "completed_at DATETIME,"
        "tags VARCHAR(500) DEFAULT '',"
        "late BOOLEAN DEFAULT 0,"
        "completed_by_membership_id VARCHAR(36),"
        "content_snippet VARCHAR(200) DEFAULT ''"
        ")"
      )
    )
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_task_completions_task_id ON task_completions (task_id)"))
    conn.execute(
      text("CREATE INDEX IF NOT EXISTS ix_task_completions_dynamic_id ON task_completions (dynamic_id)")
    )
    conn.execute(
      text("CREATE INDEX IF NOT EXISTS ix_task_completions_membership_id ON task_completions (membership_id)")
    )

  def sole_sub(dynamic_id: str, assignee: str | None, creator: str | None) -> str | None:
    if assignee:
      return assignee
    subs = conn.execute(
      text(
        "SELECT id FROM memberships WHERE dynamic_id = :did AND role IN ('submissive', 'SUBMISSIVE')"
      ),
      {"did": dynamic_id},
    ).fetchall()
    if len(subs) == 1:
      return subs[0][0]
    if creator:
      role = conn.execute(
        text("SELECT role FROM memberships WHERE id = :id"),
        {"id": creator},
      ).fetchone()
      if role and str(role[0]).lower() == "submissive":
        return creator
    return subs[0][0] if subs else assignee or creator

  def completion_near(task_id: str, at) -> bool:
    row = conn.execute(
      text(
        "SELECT 1 FROM task_completions WHERE task_id = :tid "
        "AND abs(strftime('%s', completed_at) - strftime('%s', :at)) <= 120 LIMIT 1"
      ),
      {"tid": task_id, "at": at},
    ).fetchone()
    return row is not None

  if "tasks" in tables and "task_lists" in tables:
    done = conn.execute(
      text(
        "SELECT t.id, t.completed_at, t.tags, t.completed_late, t.assigned_to_membership_id, "
        "t.created_by_membership_id, tl.dynamic_id, t.content "
        "FROM tasks t JOIN task_lists tl ON t.task_list_id = tl.id "
        "WHERE t.completed_at IS NOT NULL"
      )
    ).fetchall()
    for task_id, completed_at, tags, late, assignee, creator, dynamic_id, content in done:
      if completion_near(task_id, completed_at):
        continue
      subject = sole_sub(dynamic_id, assignee, creator) or assignee or creator or ""
      conn.execute(
        text(
          "INSERT INTO task_completions (id, task_id, dynamic_id, membership_id, completed_at, "
          "tags, late, completed_by_membership_id, content_snippet) "
          "VALUES (:id, :task_id, :dynamic_id, :membership_id, :completed_at, :tags, :late, :by, :snippet)"
        ),
        {
          "id": str(uuid.uuid4()),
          "task_id": task_id,
          "dynamic_id": dynamic_id,
          "membership_id": subject,
          "completed_at": completed_at,
          "tags": tags or "",
          "late": 1 if late else 0,
          "by": creator,
          "snippet": (content or "")[:200],
        },
      )

  if "chat_messages" in tables and "tasks" in tables:
    messages = conn.execute(
      text(
        "SELECT id, dynamic_id, body, payload_json, created_at, sender_membership_id, action "
        "FROM chat_messages WHERE message_type IN ('system', 'SYSTEM') "
        "AND body LIKE 'completed task:%'"
      )
    ).fetchall()
    for _mid, dynamic_id, body, payload_json, created_at, sender_id, action in messages:
      task_id = ""
      try:
        payload = json.loads(payload_json or "{}")
        task_id = str((payload or {}).get("task_id") or "")
      except (TypeError, ValueError):
        task_id = ""
      if not task_id:
        continue
      task = conn.execute(
        text(
          "SELECT t.tags, t.assigned_to_membership_id, t.created_by_membership_id, t.content, tl.dynamic_id "
          "FROM tasks t JOIN task_lists tl ON t.task_list_id = tl.id WHERE t.id = :id"
        ),
        {"id": task_id},
      ).fetchone()
      if task is None:
        continue
      tags, assignee, creator, content, task_dynamic = task
      if task_dynamic != dynamic_id:
        continue
      if completion_near(task_id, created_at):
        continue
      late = 1 if (action or "") == "task_completed_late" or "(late)" in (body or "").lower() else 0
      subject = sole_sub(dynamic_id, assignee, creator) or assignee or creator or sender_id or ""
      conn.execute(
        text(
          "INSERT INTO task_completions (id, task_id, dynamic_id, membership_id, completed_at, "
          "tags, late, completed_by_membership_id, content_snippet) "
          "VALUES (:id, :task_id, :dynamic_id, :membership_id, :completed_at, :tags, :late, :by, :snippet)"
        ),
        {
          "id": str(uuid.uuid4()),
          "task_id": task_id,
          "dynamic_id": dynamic_id,
          "membership_id": subject,
          "completed_at": created_at,
          "tags": tags or "",
          "late": late,
          "by": sender_id,
          "snippet": (content or "")[:200],
        },
      )

  library_tables = {
    row[0]
    for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
  }
  if "task_library" not in library_tables:
    conn.execute(
      text(
        "CREATE TABLE task_library ("
        "id VARCHAR(36) PRIMARY KEY,"
        "dynamic_id VARCHAR(36) NOT NULL,"
        "content_key VARCHAR(200) DEFAULT '',"
        "content TEXT DEFAULT '',"
        "tags VARCHAR(500) DEFAULT '',"
        "recurrence VARCHAR(16) DEFAULT 'none',"
        "recurrence_interval INTEGER,"
        "created_at DATETIME,"
        "last_used_at DATETIME"
        ")"
      )
    )
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_task_library_dynamic_id ON task_library (dynamic_id)"))
    conn.execute(
      text("CREATE UNIQUE INDEX IF NOT EXISTS uq_task_library_key ON task_library (dynamic_id, content_key)")
    )

  dynamic_columns = {
    row[1]
    for row in conn.execute(text("PRAGMA table_info(dynamics)")).fetchall()
  }
  if "check_in_invite_posted_at" not in dynamic_columns:
    conn.execute(text("ALTER TABLE dynamics ADD COLUMN check_in_invite_posted_at DATETIME"))
  if "sub_can_manage_settings" not in dynamic_columns:
    conn.execute(
      text("ALTER TABLE dynamics ADD COLUMN sub_can_manage_settings BOOLEAN DEFAULT 0")
    )

  tables = {
    row[0]
    for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
  }
  if "relationship_check_ins" not in tables:
    conn.execute(
      text(
        "CREATE TABLE relationship_check_ins ("
        "id VARCHAR(36) PRIMARY KEY, "
        "dynamic_id VARCHAR(36) NOT NULL REFERENCES dynamics(id), "
        "created_by_membership_id VARCHAR(36) NOT NULL REFERENCES memberships(id), "
        "report_text TEXT DEFAULT '', "
        "period_start DATETIME, "
        "period_end DATETIME, "
        "window_days INTEGER DEFAULT 90, "
        "created_at DATETIME"
        ")"
      )
    )
    conn.execute(
      text(
        "CREATE INDEX IF NOT EXISTS ix_relationship_check_ins_dynamic_id "
        "ON relationship_check_ins (dynamic_id)"
      )
    )

  tables = {
    row[0]
    for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
  }
  if "chastity_sleep_nights" not in tables:
    conn.execute(
      text(
        "CREATE TABLE chastity_sleep_nights ("
        "id VARCHAR(36) PRIMARY KEY, "
        "dynamic_id VARCHAR(36) NOT NULL REFERENCES dynamics(id), "
        "membership_id VARCHAR(36) NOT NULL REFERENCES memberships(id), "
        "night_date VARCHAR(10) NOT NULL, "
        "status VARCHAR(16) DEFAULT 'locked', "
        "source VARCHAR(16) DEFAULT 'manual', "
        "lockup_id VARCHAR(36), "
        "break_id VARCHAR(36), "
        "created_at DATETIME, "
        "updated_at DATETIME, "
        "UNIQUE (dynamic_id, membership_id, night_date)"
        ")"
      )
    )
    conn.execute(
      text(
        "CREATE INDEX IF NOT EXISTS ix_chastity_sleep_nights_dynamic_id "
        "ON chastity_sleep_nights (dynamic_id)"
      )
    )
    conn.execute(
      text(
        "CREATE INDEX IF NOT EXISTS ix_chastity_sleep_nights_membership_id "
        "ON chastity_sleep_nights (membership_id)"
      )
    )

  existing_library = {
    (row[0], row[1])
    for row in conn.execute(text("SELECT dynamic_id, content_key FROM task_library")).fetchall()
  }
  seen_library = set(existing_library)
  task_rows = conn.execute(
    text(
      "SELECT tl.dynamic_id, t.content, t.tags, t.recurrence, t.recurrence_interval "
      "FROM tasks t JOIN task_lists tl ON t.task_list_id = tl.id"
    )
  ).fetchall()
  for dynamic_id, content, tags, recurrence, interval in task_rows:
    key = " ".join((content or "").lower().split())[:200]
    if not key or (dynamic_id, key) in seen_library:
      continue
    seen_library.add((dynamic_id, key))
    conn.execute(
      text(
        "INSERT INTO task_library (id, dynamic_id, content_key, content, tags, recurrence, "
        "recurrence_interval, created_at, last_used_at) "
        "VALUES (:id, :dynamic_id, :content_key, :content, :tags, :recurrence, :interval, "
        "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
      ),
      {
        "id": str(uuid.uuid4()),
        "dynamic_id": dynamic_id,
        "content_key": key,
        "content": (content or "").strip()[:500],
        "tags": tags or "",
        "recurrence": recurrence or "none",
        "interval": interval,
      },
    )

  if "switch_sessions" not in tables:
    conn.execute(
      text(
        "CREATE TABLE switch_sessions ("
        "id VARCHAR(36) PRIMARY KEY, "
        "dynamic_id VARCHAR(36) NOT NULL REFERENCES dynamics(id), "
        "kind VARCHAR(32) DEFAULT 'timed', "
        "status VARCHAR(32) DEFAULT 'drafting', "
        "offered_by_membership_id VARCHAR(36) NOT NULL REFERENCES memberships(id), "
        "drafter_membership_id VARCHAR(36) NOT NULL REFERENCES memberships(id), "
        "subject_membership_id VARCHAR(36) NOT NULL REFERENCES memberships(id), "
        "end_rule VARCHAR(32) DEFAULT 'clock', "
        "ends_at DATETIME, "
        "draft_goal_json TEXT DEFAULT '', "
        "draft_scene_json TEXT DEFAULT '', "
        "source_goal_id VARCHAR(64) DEFAULT '', "
        "note TEXT DEFAULT '', "
        "approved_at DATETIME, "
        "started_at DATETIME, "
        "ended_at DATETIME, "
        "created_at DATETIME)"
      )
    )
    conn.execute(
      text("CREATE INDEX IF NOT EXISTS ix_switch_sessions_dynamic_id ON switch_sessions (dynamic_id)")
    )
    conn.execute(
      text("CREATE INDEX IF NOT EXISTS ix_switch_sessions_status ON switch_sessions (status)")
    )

  ensure_watch_tables(conn)
  ensure_client_sync_columns(conn)


def ensure_watch_tables(conn) -> None:
  """Create Wear pairing tables when create_all has not already done so."""
  conn.execute(
    text(
      "CREATE TABLE IF NOT EXISTS watch_pair_codes ("
      "id VARCHAR(36) PRIMARY KEY, "
      "user_id VARCHAR(36) NOT NULL REFERENCES users(id), "
      "code_hash VARCHAR(64) NOT NULL, "
      "api_base VARCHAR(300) DEFAULT '', "
      "expires_at DATETIME NOT NULL, "
      "consumed_at DATETIME, "
      "created_at DATETIME)"
    )
  )
  conn.execute(
    text("CREATE INDEX IF NOT EXISTS ix_watch_pair_codes_user_id ON watch_pair_codes (user_id)")
  )
  conn.execute(
    text("CREATE INDEX IF NOT EXISTS ix_watch_pair_codes_code_hash ON watch_pair_codes (code_hash)")
  )
  conn.execute(
    text(
      "CREATE TABLE IF NOT EXISTS watch_devices ("
      "id VARCHAR(36) PRIMARY KEY, "
      "user_id VARCHAR(36) NOT NULL REFERENCES users(id), "
      "label VARCHAR(64) DEFAULT 'Wear OS', "
      "refresh_token_hash VARCHAR(64), "
      "api_base VARCHAR(300) DEFAULT '', "
      "created_at DATETIME, "
      "last_seen_at DATETIME, "
      "revoked_at DATETIME)"
    )
  )
  conn.execute(
    text("CREATE INDEX IF NOT EXISTS ix_watch_devices_user_id ON watch_devices (user_id)")
  )
  conn.execute(
    text(
      "CREATE UNIQUE INDEX IF NOT EXISTS ix_watch_devices_refresh_token_hash "
      "ON watch_devices (refresh_token_hash)"
    )
  )


def ensure_client_sync_columns(conn) -> None:
  """client_event_id dedupes phone retries. Tables stay if Edge Guard is unused."""
  conn.execute(
    text(
      "CREATE TABLE IF NOT EXISTS client_events ("
      "client_event_id VARCHAR(64) PRIMARY KEY, "
      "dynamic_id VARCHAR(36) NOT NULL, "
      "kind VARCHAR(32) DEFAULT '', "
      "resource_id VARCHAR(36) DEFAULT '', "
      "updated_at DATETIME)"
    )
  )
  conn.execute(
    text("CREATE INDEX IF NOT EXISTS ix_client_events_dynamic_id ON client_events (dynamic_id)")
  )
  for table in ("org_tracking_entries", "chastity_lockups"):
    cols = {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()}
    if not cols:
      continue
    if "client_event_id" not in cols:
      conn.execute(text(f"ALTER TABLE {table} ADD COLUMN client_event_id VARCHAR(64)"))
    if "updated_at" not in cols:
      conn.execute(text(f"ALTER TABLE {table} ADD COLUMN updated_at DATETIME"))
    conn.execute(
      text(
        f"CREATE UNIQUE INDEX IF NOT EXISTS uq_{table}_client_event_id "
        f"ON {table} (client_event_id)"
      )
    )
