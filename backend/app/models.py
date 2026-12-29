import enum
import secrets
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _invite_code() -> str:
    return secrets.token_urlsafe(6).upper().replace("-", "")[:8]


class PartnerRole(str, enum.Enum):
    dominant = "dominant"
    submissive = "submissive"


class InterestValue(str, enum.Enum):
    want = "want"
    if_partner = "if_partner"
    not_into = "not_into"
    no_answer = "no_answer"


class TaskVisibility(str, enum.Enum):
    visible = "visible"
    after_prior = "after_prior"


class TaskApprovalStatus(str, enum.Enum):
    approved = "approved"
    pending = "pending"
    rejected = "rejected"


class TaskSource(str, enum.Enum):
    dom = "dom"
    sub = "sub"
    assistant = "assistant"
    act = "act"


class TaskRecurrence(str, enum.Enum):
    none = "none"
    daily = "daily"
    weekly = "weekly"
    monthly = "monthly"


class ChatMessageType(str, enum.Enum):
    text = "text"
    image = "image"
    system = "system"


class ActStatus(str, enum.Enum):
    active = "active"
    completed = "completed"
    verified = "verified"
    cancelled = "cancelled"


class LlmProvider(str, enum.Enum):
    server = "server"
    gemini = "gemini"
    openai = "openai"
    openrouter = "openrouter"
    lmstudio = "lmstudio"
    openai_compatible = "openai_compatible"


class ContextLinkCategory(str, enum.Enum):
    fictional_story = "fictional_story"
    contract = "contract"
    reference_guide = "reference_guide"
    scene_inspiration = "scene_inspiration"
    other = "other"


class OrgEventType(str, enum.Enum):
    orgasm = "orgasm"
    no_orgasm = "no_orgasm"
    sex = "sex"
    both = "both"


class LockupStatus(str, enum.Enum):
    active = "active"
    ended = "ended"


class ChastityRecordType(str, enum.Enum):
    normal = "normal"
    historical = "historical"


class ChastityEndedKind(str, enum.Enum):
    """How a lockup period ended — drives timeline title."""

    unlocked = "unlocked"  # ordinary end → "Unlocked"
    released_orgasm = "released_orgasm"  # full orgasm → "Granted Orgasm!"
    cheated_orgasm = "cheated_orgasm"  # ruined + cheated → "Cheated Orgasm!"
    released_timer = "released_timer"  # planned end confirmed → "Released!"
    historical = "historical"


class ProposalStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class ChastityBreakType(str, enum.Enum):
    authorized_hygiene = "authorized_hygiene"
    authorized_sleep = "authorized_sleep"
    authorized_play = "authorized_play"
    authorized_denial = "authorized_denial"
    authorized_ruin = "authorized_ruin"
    authorized_other = "authorized_other"
    authorized_undecided = "authorized_undecided"
    emergency_hygiene = "emergency_hygiene"
    emergency_sleep = "emergency_sleep"
    emergency_medical = "emergency_medical"
    emergency_discomfort = "emergency_discomfort"
    emergency_security = "emergency_security"
    emergency_other = "emergency_other"
    unauthorized_misbehavior = "unauthorized_misbehavior"


class InterviewRole(str, enum.Enum):
    assistant = "assistant"
    user = "user"


class GearCategory(str, enum.Enum):
    vanilla_toys = "vanilla_toys"
    kinky_stuff = "kinky_stuff"
    outfits = "outfits"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), default="", index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    llm_provider: Mapped[str] = mapped_column(String(32), default=LlmProvider.server.value)
    llm_api_key: Mapped[str] = mapped_column(String(512), default="")
    llm_model: Mapped[str] = mapped_column(String(120), default="")
    llm_base_url: Mapped[str] = mapped_column(String(512), default="")
    # Preferred default text / adult-image services (optional overrides)
    default_ai_service_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    adult_ai_service_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    assistant_tone: Mapped[str] = mapped_column(String(32), default="balanced")
    assistant_extra_instructions: Mapped[str] = mapped_column(Text, default="")
    assistant_include_tracking: Mapped[bool] = mapped_column(Boolean, default=True)
    # When False, AI buttons are hidden and interview is a fill-in table.
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # JSON: journals, stories, scenes, agreements, tracking
    ai_share_flags: Mapped[str] = mapped_column(Text, default="")
    push_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # IANA zone from the last signed-in device, e.g. America/Los_Angeles
    timezone: Mapped[str] = mapped_column(String(64), default="")
    # JSON list of minutes before due, e.g. [30, 10]
    task_reminder_offsets: Mapped[str] = mapped_column(Text, default="[15]")
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    google_refresh_token: Mapped[str] = mapped_column(Text, default="")
    google_tasks_list_id: Mapped[str] = mapped_column(String(128), default="@default")
    google_fitness_scopes: Mapped[str] = mapped_column(String(255), default="")
    garmin_access_token: Mapped[str] = mapped_column(Text, default="")
    garmin_refresh_token: Mapped[str] = mapped_column(Text, default="")
    garmin_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    apple_health_connected: Mapped[bool] = mapped_column(Boolean, default=False)
    # male | female | intersex | prefer_not_to_say | "" (unset)
    biological_sex: Mapped[str] = mapped_column(String(32), default="")

    memberships: Mapped[list["Membership"]] = relationship(back_populates="user")
    push_subscriptions: Mapped[list["PushSubscription"]] = relationship(back_populates="user")
    native_push_tokens: Mapped[list["NativePushToken"]] = relationship(back_populates="user")
    watch_devices: Mapped[list["WatchDevice"]] = relationship(back_populates="user")
    watch_pair_codes: Mapped[list["WatchPairCode"]] = relationship(back_populates="user")
    mfa_challenges: Mapped[list["MfaChallenge"]] = relationship(back_populates="user")
    password_reset_challenges: Mapped[list["PasswordResetChallenge"]] = relationship(
        back_populates="user"
    )
    email_signin_challenges: Mapped[list["EmailSignInChallenge"]] = relationship(
        back_populates="user"
    )


class CensorBrowserToken(Base):
    """Per-user token for the Edge/Tampermonkey browser censor server fallback."""

    __tablename__ = "censor_browser_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), unique=True, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class MfaChallenge(Base):
    __tablename__ = "mfa_challenges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="mfa_challenges")


class PasswordResetChallenge(Base):
    __tablename__ = "password_reset_challenges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(255))
    token_hash: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="password_reset_challenges")


class EmailSignInChallenge(Base):
    """One-time email code or link that signs the account in without a password."""

    __tablename__ = "email_signin_challenges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(255))
    token_hash: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="email_signin_challenges")


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(String(512), unique=True, index=True)
    p256dh: Mapped[str] = mapped_column(String(256))
    auth: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="push_subscriptions")


class NativePushToken(Base):
    """FCM device tokens from the Capacitor Android APK (not Web Push endpoints)."""

    __tablename__ = "native_push_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token: Mapped[str] = mapped_column(String(512), unique=True, index=True)
    platform: Mapped[str] = mapped_column(String(32), default="android")
    app_id: Mapped[str] = mapped_column(String(64), default="ubetra-android")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="native_push_tokens")


class Dynamic(Base):
    __tablename__ = "dynamics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), default="Our dynamic")
    invite_code: Mapped[str] = mapped_column(String(12), unique=True, default=_invite_code)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    tag_presets: Mapped[str] = mapped_column(
        Text,
        default=(
            "full orgasm,ruined orgasm,denied,milking,partial-milking,dildo,handjob,piv,"
            "finger,oral,vibrator,masturbation,cheated,anal,prostate"
        ),
    )
    # Shared chastity lockup tag chips — starts empty; custom tags become permanent for both partners.
    chastity_tag_presets: Mapped[str] = mapped_column(Text, default="")
    # Task category chips (separate from orgasm tag_presets)
    task_tag_presets: Mapped[str] = mapped_column(
        Text,
        default="Domestic,Health / Hygiene,Sensual,Sexual,Submission",
    )
    chat_retain_history: Mapped[bool] = mapped_column(Boolean, default=False)
    chat_e2e_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Shared AES key (base64) for encrypted chat — same model as shared_llm_api_key.
    # Server can decrypt; any logged-in member device can fetch and use it.
    chat_shared_key: Mapped[str] = mapped_column(Text, default="")
    chat_expire_hours: Mapped[int] = mapped_column(Integer, default=720)  # 30 days
    chat_system_events: Mapped[bool] = mapped_column(Boolean, default=True)
    chat_push_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    task_push_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # JSON list of minutes before due, e.g. [30, 10]
    task_reminder_offsets: Mapped[str] = mapped_column(Text, default="[15]")
    task_complete_notify: Mapped[bool] = mapped_column(Boolean, default=True)
    # How many days of completed tasks the Tasks screen lists
    task_completed_history_days: Mapped[int] = mapped_column(Integer, default=9)
    # off | auto | client | cuda — smart censor on the sub's display only
    ml_censor_mode: Mapped[str] = mapped_column(String(16), default="client")
    # When True, only the keyholder can clear chat history
    chat_clear_dom_only: Mapped[bool] = mapped_column(Boolean, default=False)
    # When False, only the keyholder can delete temporary unlock log entries
    chastity_sub_can_delete_breaks: Mapped[bool] = mapped_column(Boolean, default=True)
    # After an orgasm-type release, start a new lockup at the release time
    chastity_auto_relock_after_orgasm: Mapped[bool] = mapped_column(Boolean, default=True)
    # JSON list of {name, break_type, start, end} one-tap unlock windows
    chastity_unlock_presets: Mapped[str] = mapped_column(Text, default="")
    shared_llm_provider: Mapped[str] = mapped_column(String(32), default="")
    shared_llm_api_key: Mapped[str] = mapped_column(String(512), default="")
    shared_llm_model: Mapped[str] = mapped_column(String(120), default="")
    shared_llm_base_url: Mapped[str] = mapped_column(String(512), default="")
    shared_llm_set_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    enabled_features: Mapped[str] = mapped_column(Text, default="")
    features_onboarded: Mapped[bool] = mapped_column(Boolean, default=False)
    act_categories: Mapped[str] = mapped_column(Text, default="")
    # soft | hard
    feelings_prompt_mode: Mapped[str] = mapped_column(String(16), default="soft")
    feelings_require_end_of_day: Mapped[bool] = mapped_column(Boolean, default=True)
    # After orgasm / play / chastity, open the feelings wheel
    feelings_prompt_after_events: Mapped[bool] = mapped_column(Boolean, default=True)
    # Include feelings check-ins in the "While you were away" overlay
    feelings_notify_inbox: Mapped[bool] = mapped_column(Boolean, default=False)
    # JSON: { fields: {...}, metrics: {...} } — couple opt-in tracking detail
    org_tracking_prefs: Mapped[str] = mapped_column(Text, default="")
    # JSON: standing weighted balance targets (orgasm split, lockup, open tasks)
    standing_targets: Mapped[str] = mapped_column(Text, default="")
    # JSON: keyholder unlock / gift goals
    chastity_goals: Mapped[str] = mapped_column(Text, default="")
    # Dom-controlled assistant voice for this dynamic
    assistant_tone: Mapped[str] = mapped_column(String(32), default="balanced")
    assistant_extra_instructions: Mapped[str] = mapped_column(Text, default="")
    # JSON map of AI tool id → ai_services.id (per-tool provider routing)
    ai_tool_routes: Mapped[str] = mapped_column(Text, default="{}")
    # After a partner joins, the keyholder may let the submissive manage app/AI settings
    sub_can_manage_settings: Mapped[bool] = mapped_column(Boolean, default=False)
    # JSON: { enabled, rules: [{ tag, goal_id, requirement_type, add }] }
    auto_punish_rules: Mapped[str] = mapped_column(Text, default="")
    # JSON: keyholder training-regimen assistant session
    training_regimen_state: Mapped[str] = mapped_column(Text, default="")
    # JSON: Instructor game config (duration, packs, playlists, lock)
    instructor_config: Mapped[str] = mapped_column(Text, default="")
    # JSON: live overlay flags {paused, red_light, lock_input, force_end}
    instructor_live: Mapped[str] = mapped_column(Text, default="")
    # JSON: Assistant Domme agent grants {grants, session}
    assistant_permissions: Mapped[str] = mapped_column(Text, default="")
    # Last time a quarterly relationship check-in invite was posted to Chat
    check_in_invite_posted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="dynamic",
        foreign_keys="Membership.dynamic_id",
    )
    task_lists: Mapped[list["TaskList"]] = relationship(back_populates="dynamic")
    acts: Mapped[list["ActOfSubmission"]] = relationship(back_populates="dynamic")
    context_links: Mapped[list["ContextLink"]] = relationship(back_populates="dynamic")
    journal_entries: Mapped[list["JournalEntry"]] = relationship(back_populates="dynamic")
    org_entries: Mapped[list["OrgTrackingEntry"]] = relationship(back_populates="dynamic")
    chastity_lockups: Mapped[list["ChastityLockup"]] = relationship(back_populates="dynamic")
    chastity_limit_proposals: Mapped[list["ChastityLimitProposal"]] = relationship(
        back_populates="dynamic"
    )
    agreements: Mapped[list["Agreement"]] = relationship(
        back_populates="dynamic", order_by="Agreement.position"
    )
    relationship_check_ins: Mapped[list["RelationshipCheckIn"]] = relationship(
        back_populates="dynamic"
    )
    chat_messages: Mapped[list["ChatMessage"]] = relationship(back_populates="dynamic")
    chat_key_transfers: Mapped[list["ChatKeyTransfer"]] = relationship(back_populates="dynamic")
    gear_items: Mapped[list["GearInventoryItem"]] = relationship(back_populates="dynamic")
    vault_images: Mapped[list["VaultImage"]] = relationship(back_populates="dynamic")
    spin_sessions: Mapped[list["SpinGameSession"]] = relationship(back_populates="dynamic")
    feeling_checkins: Mapped[list["FeelingCheckIn"]] = relationship(back_populates="dynamic")
    punishment_reports: Mapped[list["PunishmentReport"]] = relationship(back_populates="dynamic")
    switch_sessions: Mapped[list["SwitchSession"]] = relationship(back_populates="dynamic")
    kiosk_visits: Mapped[list["KioskVisit"]] = relationship(back_populates="dynamic")
    web_play_apps: Mapped[list["WebPlayApp"]] = relationship(back_populates="dynamic")
    instructor_sessions: Mapped[list["InstructorSession"]] = relationship(back_populates="dynamic")
    video_calls: Mapped[list["VideoCall"]] = relationship(back_populates="dynamic")
    assistant_threads: Mapped[list["AssistantThread"]] = relationship(back_populates="dynamic")
    assistant_change_logs: Mapped[list["AssistantChangeLog"]] = relationship(
        back_populates="dynamic"
    )


class SwitchSession(Base):
    """Temporary switch overlay. Does not change Membership.role."""

    __tablename__ = "switch_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    # timed | session | until_goal | goal_gift | scene_gift
    kind: Mapped[str] = mapped_column(String(32), default="timed")
    # drafting | pending_approval | active | completed | declined
    status: Mapped[str] = mapped_column(String(32), default="drafting", index=True)
    offered_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    drafter_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    subject_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    # clock | one_scene | goal
    end_rule: Mapped[str] = mapped_column(String(32), default="clock")
    ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    draft_goal_json: Mapped[str] = mapped_column(Text, default="")
    draft_scene_json: Mapped[str] = mapped_column(Text, default="")
    source_goal_id: Mapped[str] = mapped_column(String(64), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    dynamic: Mapped[Dynamic] = relationship(back_populates="switch_sessions")


class PunishmentReport(Base):
    """Self-reported action needing punishment; keyholder assigns goal bumps."""

    __tablename__ = "punishment_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    reported_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    action_text: Mapped[str] = mapped_column(Text, default="")
    # pending | assigned | ideas | remind | covered
    status: Mapped[str] = mapped_column(String(32), default="pending")
    applied_changes: Mapped[str] = mapped_column(Text, default="[]")
    ideas: Mapped[str] = mapped_column(Text, default="[]")
    remind_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    dynamic: Mapped[Dynamic] = relationship(back_populates="punishment_reports")


class ChatKeyTransfer(Base):
    __tablename__ = "chat_key_transfers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    code: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    key_payload: Mapped[str] = mapped_column(Text)
    created_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    redeemed_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    dynamic: Mapped[Dynamic] = relationship(back_populates="chat_key_transfers")


class SpinGameSession(Base):
    """Shared spin-the-wheel game state. Secret JSON is never returned to submissives."""

    __tablename__ = "spin_game_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    created_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    status: Mapped[str] = mapped_column(String(32), default="active")
    # active | awaiting_post_spin | completed | paused
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    secret_json: Mapped[str] = mapped_column(Text, default="{}")
    public_json: Mapped[str] = mapped_column(Text, default="{}")

    dynamic: Mapped[Dynamic] = relationship(back_populates="spin_sessions")


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "dynamic_id", name="uq_user_dynamic"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"))
    role: Mapped[PartnerRole] = mapped_column(Enum(PartnerRole))
    display_name: Mapped[str] = mapped_column(String(64))
    survey_submitted: Mapped[bool] = mapped_column(Boolean, default=False)
    survey_submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    survey_skipped: Mapped[bool] = mapped_column(Boolean, default=False)
    share_kinks: Mapped[bool] = mapped_column(Boolean, default=False)
    interview_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    interview_summary: Mapped[str] = mapped_column(Text, default="")
    # JSON object of static interview form answers (used when AI is off)
    interview_answers: Mapped[str] = mapped_column(Text, default="")
    chastity_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    chastity_max_lock_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chastity_enrollment_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    spti_data: Mapped[str] = mapped_column(Text, default="")
    spti_completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Last time this member dismissed the frosted inbox overlay
    inbox_acked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    inbox_task_ack_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    inbox_late_ack_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    chat_bubble_color: Mapped[str] = mapped_column(String(16), default="")

    user: Mapped[User] = relationship(back_populates="memberships")
    dynamic: Mapped[Dynamic] = relationship(
        back_populates="memberships",
        foreign_keys=[dynamic_id],
    )
    interest_responses: Mapped[list["InterestResponse"]] = relationship(
        back_populates="membership"
    )
    core_knowledge: Mapped["CoreKnowledge | None"] = relationship(
        back_populates="membership", uselist=False
    )
    requested_acts: Mapped[list["ActOfSubmission"]] = relationship(
        back_populates="requested_by"
    )
    interview_messages: Mapped[list["InterviewMessage"]] = relationship(
        back_populates="membership", order_by="InterviewMessage.created_at"
    )
    context_links: Mapped[list["ContextLink"]] = relationship(back_populates="added_by")
    journal_entries: Mapped[list["JournalEntry"]] = relationship(back_populates="membership")


class InterestCategory(Base):
    __tablename__ = "interest_categories"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)

    interests: Mapped[list["Interest"]] = relationship(back_populates="category")


class Interest(Base):
    __tablename__ = "interests"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    category_id: Mapped[str] = mapped_column(ForeignKey("interest_categories.id"))
    display_copy: Mapped[str] = mapped_column(String(255))
    submissive_display_override: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)

    category: Mapped[InterestCategory] = relationship(back_populates="interests")


class InterestResponse(Base):
    __tablename__ = "interest_responses"
    __table_args__ = (
        UniqueConstraint("membership_id", "interest_id", name="uq_membership_interest"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    interest_id: Mapped[str] = mapped_column(ForeignKey("interests.id"))
    value: Mapped[InterestValue] = mapped_column(Enum(InterestValue))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    membership: Mapped[Membership] = relationship(back_populates="interest_responses")


class TaskList(Base):
    __tablename__ = "task_lists"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"))
    title: Mapped[str] = mapped_column(String(200))
    created_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    dynamic: Mapped[Dynamic] = relationship(back_populates="task_lists")
    tasks: Mapped[list["Task"]] = relationship(
        back_populates="task_list", order_by="Task.position"
    )


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_list_id: Mapped[str] = mapped_column(ForeignKey("task_lists.id"))
    position: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text)
    visibility: Mapped[TaskVisibility] = mapped_column(
        Enum(TaskVisibility), default=TaskVisibility.visible
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    tags: Mapped[str] = mapped_column(String(500), default="")
    approval_status: Mapped[TaskApprovalStatus] = mapped_column(
        Enum(TaskApprovalStatus), default=TaskApprovalStatus.approved
    )
    source: Mapped[TaskSource] = mapped_column(Enum(TaskSource), default=TaskSource.dom)
    recurrence: Mapped[TaskRecurrence] = mapped_column(
        Enum(TaskRecurrence), default=TaskRecurrence.none
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    act_id: Mapped[str | None] = mapped_column(
        ForeignKey("acts_of_submission.id"), nullable=True
    )
    assigned_to_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True, index=True
    )
    # Private = only creator + assignee; shared = whole dynamic
    is_private: Mapped[bool] = mapped_column(Boolean, default=False)
    public_code_word: Mapped[str] = mapped_column(String(200), default="")
    google_task_id: Mapped[str] = mapped_column(String(128), default="")
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    # none | pending | granted | denied
    makeup_status: Mapped[str] = mapped_column(String(16), default="none")
    makeup_note: Mapped[str] = mapped_column(Text, default="")
    makeup_requested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    makeup_granted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    web_url: Mapped[str] = mapped_column(String(500), default="")
    web_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # none | edit | remove
    change_request_type: Mapped[str] = mapped_column(String(16), default="")
    change_request_note: Mapped[str] = mapped_column(Text, default="")
    change_request_proposed_content: Mapped[str] = mapped_column(Text, default="")
    change_request_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    auto_punish_applied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_late: Mapped[bool] = mapped_column(Boolean, default=False)
    late_ack_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    late_ack_action: Mapped[str] = mapped_column(String(16), default="")
    remind_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    remind_every_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    due_soon_notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    available_notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # JSON list overriding the dynamic default; NULL = use the default
    reminder_offsets: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON {"due": iso, "sent": [offsets]} for the current due occurrence
    due_reminders_sent: Mapped[str] = mapped_column(Text, default="")
    overdue_notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # When set, advance_due_date steps by this many days (every-N-days)
    recurrence_interval: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # When the current next_due_at was written by schedule_next_occurrence
    occurrence_scheduled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    task_list: Mapped[TaskList] = relationship(back_populates="tasks")
    assigned_to: Mapped["Membership | None"] = relationship(
        foreign_keys=[assigned_to_membership_id]
    )


class TaskCompletion(Base):
    """One stored completion. Recurring tasks clear Task.completed_at, so goals read this."""

    __tablename__ = "task_completions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), index=True)
    dynamic_id: Mapped[str] = mapped_column(String(36), index=True)
    membership_id: Mapped[str] = mapped_column(String(36), index=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    tags: Mapped[str] = mapped_column(String(500), default="")
    late: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_by_membership_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    content_snippet: Mapped[str] = mapped_column(String(200), default="")


class TaskLibraryItem(Base):
    """Reusable task text. Deleting a row does not remove completion logs."""

    __tablename__ = "task_library"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(String(36), index=True)
    content_key: Mapped[str] = mapped_column(String(200), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(String(500), default="")
    recurrence: Mapped[str] = mapped_column(String(16), default="none")
    recurrence_interval: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_used_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    sender_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    message_type: Mapped[ChatMessageType] = mapped_column(
        Enum(ChatMessageType), default=ChatMessageType.text
    )
    body: Mapped[str] = mapped_column(Text, default="")
    body_encrypted: Mapped[str] = mapped_column(Text, default="")
    image_data: Mapped[str] = mapped_column(Text, default="")
    image_blurred: Mapped[bool] = mapped_column(Boolean, default=True)
    # Dom-locked image: partner must get permission before reveal
    image_locked: Mapped[bool] = mapped_column(Boolean, default=False)
    image_unlock_granted: Mapped[bool] = mapped_column(Boolean, default=False)
    # Structured activity: e.g. orgasm_logged, lockup_started
    action: Mapped[str] = mapped_column(String(64), default="")
    payload_json: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)

    dynamic: Mapped[Dynamic] = relationship(back_populates="chat_messages")
    sender: Mapped["Membership"] = relationship(foreign_keys=[sender_membership_id])


class FeelingEmotion(Base):
    """Feelings-wheel taxonomy: core → mid → outer (parent_id hierarchy)."""

    __tablename__ = "feeling_emotions"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    label: Mapped[str] = mapped_column(String(80))
    # 1=core, 2=mid, 3=outer
    level: Mapped[int] = mapped_column(Integer, default=1)
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("feeling_emotions.id"), nullable=True, index=True
    )
    color: Mapped[str] = mapped_column(String(16), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    parent: Mapped["FeelingEmotion | None"] = relationship(
        remote_side=[id], back_populates="children"
    )
    children: Mapped[list["FeelingEmotion"]] = relationship(back_populates="parent")


class FeelingCheckIn(Base):
    """Structured feelings-wheel check-in (not a journal)."""

    __tablename__ = "feeling_checkins"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    for_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    logged_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    # ad_hoc | before_play | after_play | end_of_day
    context: Mapped[str] = mapped_column(String(32), default="ad_hoc")
    # Legacy JSON kept for older rows; new rows also use feeling_checkin_selections
    selections_json: Mapped[str] = mapped_column(Text, default="[]")
    # Optional 0–10 arousal intensity (can be logged without wheel selections)
    horny_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    org_entry_id: Mapped[str | None] = mapped_column(
        ForeignKey("org_tracking_entries.id"), nullable=True
    )
    chastity_lockup_id: Mapped[str | None] = mapped_column(
        ForeignKey("chastity_lockups.id"), nullable=True
    )
    spin_session_id: Mapped[str | None] = mapped_column(
        ForeignKey("spin_game_sessions.id"), nullable=True
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    dynamic: Mapped[Dynamic] = relationship(back_populates="feeling_checkins")
    selections: Mapped[list["FeelingCheckInSelection"]] = relationship(
        back_populates="checkin", cascade="all, delete-orphan"
    )


class FeelingCheckInSelection(Base):
    __tablename__ = "feeling_checkin_selections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    checkin_id: Mapped[str] = mapped_column(ForeignKey("feeling_checkins.id"), index=True)
    emotion_id: Mapped[str] = mapped_column(ForeignKey("feeling_emotions.id"), index=True)

    checkin: Mapped[FeelingCheckIn] = relationship(back_populates="selections")
    emotion: Mapped[FeelingEmotion] = relationship()


class CoreKnowledge(Base):
    __tablename__ = "core_knowledge"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    membership_id: Mapped[str] = mapped_column(
        ForeignKey("memberships.id"), unique=True, index=True
    )
    relationship_context: Mapped[str] = mapped_column(Text, default="")
    distance: Mapped[str] = mapped_column(Text, default="")
    space: Mapped[str] = mapped_column(Text, default="")
    budget: Mapped[str] = mapped_column(Text, default="")
    about_you: Mapped[str] = mapped_column(Text, default="")
    desires: Mapped[str] = mapped_column(Text, default="")
    submitted: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    membership: Mapped[Membership] = relationship(back_populates="core_knowledge")


class ActOfSubmission(Base):
    __tablename__ = "acts_of_submission"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    requested_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    status: Mapped[ActStatus] = mapped_column(Enum(ActStatus), default=ActStatus.active)
    hint_text: Mapped[str] = mapped_column(Text)
    knowledge_focus: Mapped[str] = mapped_column(String(255), default="")
    act_type_id: Mapped[str] = mapped_column(String(80), default="")
    act_type_title: Mapped[str] = mapped_column(String(120), default="")
    sub_response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    sub_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dom_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    dom_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    dynamic: Mapped[Dynamic] = relationship(back_populates="acts")
    requested_by: Mapped[Membership] = relationship(back_populates="requested_acts")


class InterviewMessage(Base):
    __tablename__ = "interview_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    role: Mapped[InterviewRole] = mapped_column(Enum(InterviewRole))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    membership: Mapped[Membership] = relationship(back_populates="interview_messages")


class ContextLink(Base):
    __tablename__ = "context_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    added_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    category: Mapped[ContextLinkCategory] = mapped_column(
        Enum(ContextLinkCategory), default=ContextLinkCategory.other
    )
    # stories | journals | scenes | other — preferred subject tag for AI / UI
    subject: Mapped[str] = mapped_column(String(32), default="other")
    title: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(2000), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    fetched_text: Mapped[str] = mapped_column(Text, default="")
    filename: Mapped[str] = mapped_column(String(255), default="")
    mime_type: Mapped[str] = mapped_column(String(120), default="")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    use_for_ai: Mapped[bool] = mapped_column(Boolean, default=True)
    partner_visible: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    dynamic: Mapped[Dynamic] = relationship(back_populates="context_links")
    added_by: Mapped[Membership] = relationship(back_populates="context_links")


class JournalEntry(Base):
    __tablename__ = "journal_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    use_for_ai: Mapped[bool] = mapped_column(Boolean, default=True)
    llm_assisted: Mapped[bool] = mapped_column(Boolean, default=False)
    partner_visible: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    dynamic: Mapped[Dynamic] = relationship(back_populates="journal_entries")
    membership: Mapped[Membership] = relationship(back_populates="journal_entries")


class OrgTrackingEntry(Base):
    __tablename__ = "org_tracking_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    logged_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    for_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    event_type: Mapped[OrgEventType] = mapped_column(Enum(OrgEventType))
    notes: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(String(500), default="")
    dominant_time_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    submissive_time_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    location: Mapped[str] = mapped_column(String(120), default="")
    initiated_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    protection: Mapped[str] = mapped_column(String(32), default="")  # protected|unprotected|n_a|""
    satisfaction: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1-5
    edging_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes_private: Mapped[bool] = mapped_column(Boolean, default=False)
    goal_unmet: Mapped[bool] = mapped_column(Boolean, default=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    client_event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    dynamic: Mapped[Dynamic] = relationship(back_populates="org_entries")
    orgasms: Mapped[list["OrgTrackingOrgasm"]] = relationship(
        back_populates="entry", order_by="OrgTrackingOrgasm.position", cascade="all, delete-orphan"
    )


class OrgTrackingOrgasm(Base):
    __tablename__ = "org_tracking_orgasms"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    entry_id: Mapped[str] = mapped_column(ForeignKey("org_tracking_entries.id"), index=True)
    tags: Mapped[str] = mapped_column(String(500), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    entry: Mapped[OrgTrackingEntry] = relationship(back_populates="orgasms")


class ChastityLimitProposal(Base):
    __tablename__ = "chastity_limit_proposals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    for_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    proposed_max_hours: Mapped[int] = mapped_column(Integer)
    rationale: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[ProposalStatus] = mapped_column(
        Enum(ProposalStatus), default=ProposalStatus.pending
    )
    proposed_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    reviewed_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    dynamic: Mapped[Dynamic] = relationship(back_populates="chastity_limit_proposals")


class ChastityLockup(Base):
    __tablename__ = "chastity_lockups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    for_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    started_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    ended_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    planned_end_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # When True, partners see "release in N days"; otherwise timeline shows Eventual Release · ?
    show_planned_end: Mapped[bool] = mapped_column(Boolean, default=False)
    device_notes: Mapped[str] = mapped_column(Text, default="")
    release_notes: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(String(500), default="")
    # unlocked | released_orgasm | cheated_orgasm | released_timer | historical | "" while active
    ended_kind: Mapped[str] = mapped_column(String(32), default="")
    goal_unmet: Mapped[bool] = mapped_column(Boolean, default=False)
    # When we last pushed the keyholder about planned_end_at passing
    timer_notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    record_type: Mapped[ChastityRecordType] = mapped_column(
        Enum(ChastityRecordType), default=ChastityRecordType.normal
    )
    status: Mapped[LockupStatus] = mapped_column(Enum(LockupStatus), default=LockupStatus.active)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    client_event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    dynamic: Mapped[Dynamic] = relationship(back_populates="chastity_lockups")
    breaks: Mapped[list["ChastityBreak"]] = relationship(
        back_populates="lockup", order_by="ChastityBreak.started_at"
    )


class ChastityBreak(Base):
    __tablename__ = "chastity_breaks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    lockup_id: Mapped[str] = mapped_column(ForeignKey("chastity_lockups.id"), index=True)
    break_type: Mapped[ChastityBreakType] = mapped_column(Enum(ChastityBreakType))
    break_reason: Mapped[str] = mapped_column(String(255), default="")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(String(500), default="")
    created_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))

    lockup: Mapped[ChastityLockup] = relationship(back_populates="breaks")


class ClientEvent(Base):
    """Idempotency row for a phone retry of a chastity or tracking write."""

    __tablename__ = "client_events"

    client_event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dynamic_id: Mapped[str] = mapped_column(String(36), index=True)
    kind: Mapped[str] = mapped_column(String(32), default="")
    resource_id: Mapped[str] = mapped_column(String(36), default="")
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ChastitySleepNight(Base):
    """Manual or auto sleep-lock state for one night ending on night_date."""

    __tablename__ = "chastity_sleep_nights"
    __table_args__ = (
        UniqueConstraint(
            "dynamic_id",
            "membership_id",
            "night_date",
            name="uq_chastity_sleep_night",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    night_date: Mapped[str] = mapped_column(String(10), index=True)
    # unlocked | locked
    status: Mapped[str] = mapped_column(String(16), default="locked")
    # manual | auto | implicit
    source: Mapped[str] = mapped_column(String(16), default="manual")
    lockup_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    break_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class RelationshipCheckIn(Base):
    """Shared LLM review of interviews, ground rules, and tracking logs."""

    __tablename__ = "relationship_check_ins"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    created_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    report_text: Mapped[str] = mapped_column(Text, default="")
    period_start: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    period_end: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    window_days: Mapped[int] = mapped_column(Integer, default=90)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    dynamic: Mapped["Dynamic"] = relationship(back_populates="relationship_check_ins")


class Agreement(Base):
    __tablename__ = "agreements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    approved_content: Mapped[str] = mapped_column(Text, default="")
    pending_content: Mapped[str] = mapped_column(Text, default="")
    pending_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    pending_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    approved_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    created_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    dynamic: Mapped[Dynamic] = relationship(back_populates="agreements")


class GearInventoryItem(Base):
    __tablename__ = "gear_inventory_items"
    __table_args__ = (
        UniqueConstraint("dynamic_id", "catalog_item_id", name="uq_gear_catalog_item"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    catalog_item_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(32), default=GearCategory.kinky_stuff.value)
    name: Mapped[str] = mapped_column(String(200), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    owned: Mapped[bool] = mapped_column(Boolean, default=False)
    want: Mapped[bool] = mapped_column(Boolean, default=False)
    is_custom: Mapped[bool] = mapped_column(Boolean, default=False)
    tier: Mapped[str] = mapped_column(String(32), default="common")
    added_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    dynamic: Mapped[Dynamic] = relationship(back_populates="gear_items")


class GearArt(Base):
    """Generated picture for one gear catalog or custom item. The file lives beside the database."""

    __tablename__ = "gear_art"
    __table_args__ = (
        UniqueConstraint("dynamic_id", "item_key", name="uq_gear_art_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    item_key: Mapped[str] = mapped_column(String(80), index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    slug: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class FateGame(Base):
    """One hidden six-card fate game for a dynamic. Card text stays server-side until a number is opened."""

    __tablename__ = "fate_games"
    __table_args__ = (UniqueConstraint("dynamic_id", name="uq_fate_game_dynamic"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    cards_json: Mapped[str] = mapped_column(Text, default="[]")
    revealed_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class VaultImage(Base):
    __tablename__ = "vault_images"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    uploaded_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    source_chat_message_id: Mapped[str | None] = mapped_column(
        ForeignKey("chat_messages.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), default="")
    image_encrypted: Mapped[str] = mapped_column(Text, default="")
    image_blurred: Mapped[bool] = mapped_column(Boolean, default=True)
    media_kind: Mapped[str] = mapped_column(String(16), default="image")  # image | video
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    dynamic: Mapped[Dynamic] = relationship(back_populates="vault_images")


class SleepSession(Base):
    __tablename__ = "sleep_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    subject_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    source: Mapped[str] = mapped_column(String(32), default="manual")  # manual|google|garmin|apple
    external_id: Mapped[str] = mapped_column(String(191), default="")
    start_at: Mapped[datetime] = mapped_column(DateTime)
    end_at: Mapped[datetime] = mapped_column(DateTime)
    duration_min: Mapped[int] = mapped_column(Integer, default=0)
    sleep_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stages_json: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CycleLog(Base):
    __tablename__ = "cycle_logs"
    __table_args__ = (
        UniqueConstraint("dynamic_id", "subject_membership_id", "day", name="uq_cycle_person_day"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    subject_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    day: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    flow: Mapped[str] = mapped_column(String(16), default="none")  # none|spotting|light|medium|heavy
    symptoms_json: Mapped[str] = mapped_column(Text, default="[]")
    notes: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(32), default="manual")  # manual|google
    external_id: Mapped[str] = mapped_column(String(191), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class MangaComic(Base):
    __tablename__ = "manga_comics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    created_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    year_month: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    title: Mapped[str] = mapped_column(String(200), default="")
    mode: Mapped[str] = mapped_column(String(32), default="script")  # script|hybrid|full
    status: Mapped[str] = mapped_column(String(32), default="draft")  # draft|saved
    warnings_json: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    panels: Mapped[list["MangaPanel"]] = relationship(
        back_populates="comic", cascade="all, delete-orphan", order_by="MangaPanel.position"
    )


class MangaPanel(Base):
    __tablename__ = "manga_panels"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    comic_id: Mapped[str] = mapped_column(ForeignKey("manga_comics.id"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    caption: Mapped[str] = mapped_column(Text, default="")
    dialogue: Mapped[str] = mapped_column(Text, default="")
    visual_prompt: Mapped[str] = mapped_column(Text, default="")
    image_data: Mapped[str] = mapped_column(Text, default="")  # data URL or empty
    image_error: Mapped[str] = mapped_column(Text, default="")

    comic: Mapped[MangaComic] = relationship(back_populates="panels")


class AiService(Base):
    """Named LLM / image API connection (multiple per user or shared to a dynamic)."""

    __tablename__ = "ai_services"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    dynamic_id: Mapped[str | None] = mapped_column(ForeignKey("dynamics.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), default="AI connection")
    provider: Mapped[str] = mapped_column(String(32), default=LlmProvider.gemini.value)
    api_key: Mapped[str] = mapped_column(String(512), default="")
    model: Mapped[str] = mapped_column(String(120), default="")
    # Optional separate model for image generations (OpenAI/OpenRouter style)
    image_model: Mapped[str] = mapped_column(String(120), default="")
    base_url: Mapped[str] = mapped_column(String(512), default="")
    # general | adult | images — UI hint for primary purpose
    purpose: Mapped[str] = mapped_column(String(32), default="general")
    # Capability probe results: None = untested, True/False = last probe outcome
    cap_text: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    cap_text_nsfw: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    cap_image: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    cap_image_nsfw: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    test_log: Mapped[str] = mapped_column(Text, default="")  # JSON array of probe rows
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class KioskVisit(Base):
    """In-app browser visit — visible to the keyholder and assistant context."""

    __tablename__ = "kiosk_visits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    url: Mapped[str] = mapped_column(String(500), default="")
    title: Mapped[str] = mapped_column(String(200), default="")
    source: Mapped[str] = mapped_column(String(32), default="manual")  # wiki|chat|web_play|task|manual
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_sec: Mapped[int] = mapped_column(Integer, default=0)

    dynamic: Mapped[Dynamic] = relationship(back_populates="kiosk_visits")


class InstructorSession(Base):
    """Timed Instructor play session — visible to the keyholder and assistant context."""

    __tablename__ = "instructor_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    source: Mapped[str] = mapped_column(String(32), default="manual")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_sec: Mapped[int] = mapped_column(Integer, default=0)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("tasks.id"), nullable=True)

    dynamic: Mapped[Dynamic] = relationship(back_populates="instructor_sessions")


class WebPlayApp(Base):
    """Legacy keyholder-configured web session (removed from Playtime)."""

    __tablename__ = "web_play_apps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    created_by_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    title: Mapped[str] = mapped_column(String(120), default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    dynamic: Mapped[Dynamic] = relationship(back_populates="web_play_apps")


class VideoCall(Base):
    """1:1 WebRTC call between partners. Signaling is polled over REST."""

    __tablename__ = "video_calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    caller_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    callee_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    status: Mapped[str] = mapped_column(String(16), default="ringing")  # ringing|active|ended
    controls_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_by_membership_id: Mapped[str | None] = mapped_column(
        ForeignKey("memberships.id"), nullable=True
    )

    dynamic: Mapped[Dynamic] = relationship(back_populates="video_calls")
    signals: Mapped[list["VideoCallSignal"]] = relationship(back_populates="call")


class VideoCallSignal(Base):
    __tablename__ = "video_call_signals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    call_id: Mapped[str] = mapped_column(ForeignKey("video_calls.id"), index=True)
    sender_membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"))
    kind: Mapped[str] = mapped_column(String(16), default="ice")  # offer|answer|ice|hangup
    payload: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    call: Mapped[VideoCall] = relationship(back_populates="signals")


class AssistantThread(Base):
    """One Assistant Domme conversation per subject (+ optional related entity)."""

    __tablename__ = "assistant_threads"
    __table_args__ = (
        UniqueConstraint(
            "dynamic_id",
            "membership_id",
            "subject_id",
            "related_entity_id",
            name="uq_assistant_thread_subject",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    subject_id: Mapped[str] = mapped_column(String(64), index=True)
    related_entity_id: Mapped[str] = mapped_column(String(36), default="")
    unread: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    dynamic: Mapped[Dynamic] = relationship(back_populates="assistant_threads")
    messages: Mapped[list["AssistantMessage"]] = relationship(
        back_populates="thread", order_by="AssistantMessage.created_at"
    )


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    thread_id: Mapped[str] = mapped_column(ForeignKey("assistant_threads.id"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="assistant")  # user | assistant
    content: Mapped[str] = mapped_column(Text, default="")
    suggestions_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)

    thread: Mapped[AssistantThread] = relationship(back_populates="messages")


class AssistantChangeLog(Base):
    """Keyholder-applied mutations from Assistant Domme suggestion cards."""

    __tablename__ = "assistant_change_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    subject_id: Mapped[str] = mapped_column(String(64), default="")
    action: Mapped[str] = mapped_column(String(64), default="")
    summary: Mapped[str] = mapped_column(String(400), default="")
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    dynamic: Mapped["Dynamic"] = relationship(back_populates="assistant_change_logs")


class EdgeGuardDomain(Base):
    """Website blocklist row for one member's Edge Guard (usually the sub's phone)."""

    __tablename__ = "edge_guard_domains"
    __table_args__ = (
        UniqueConstraint(
            "dynamic_id",
            "membership_id",
            "domain",
            name="uq_edge_guard_domain",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    domain: Mapped[str] = mapped_column(String(253))
    added_by: Mapped[str] = mapped_column(String(36), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    removal_requested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class EdgeGuardPolicy(Base):
    """Per-membership Edge Guard lock, required-on flag, and last phone check-in."""

    __tablename__ = "edge_guard_policy"
    __table_args__ = (
        UniqueConstraint("dynamic_id", "membership_id", name="uq_edge_guard_policy"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), index=True)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    require_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_heartbeat: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status: Mapped[str] = mapped_column(Text, default="{}")
    # Set when the keyholder was told about this off/stale episode. Cleared when it ends.
    off_notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    stale_notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WatchPairCode(Base):
    """Short-lived phone pairing code. Only the hash is stored."""

    __tablename__ = "watch_pair_codes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), index=True)
    api_base: Mapped[str] = mapped_column(String(300), default="")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="watch_pair_codes")


class WatchDevice(Base):
    """A paired Wear OS device. The refresh token is stored only as a hash."""

    __tablename__ = "watch_devices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    label: Mapped[str] = mapped_column(String(64), default="Wear OS")
    refresh_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    api_base: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped[User] = relationship(back_populates="watch_devices")


class RouletteCampaign(Base):
    """Orgasm Roulette marble bag for one dynamic."""

    __tablename__ = "roulette_campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    dynamic_id: Mapped[str] = mapped_column(ForeignKey("dynamics.id"), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    mode: Mapped[str] = mapped_column(String(16), default="virtual")
    state_json: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

