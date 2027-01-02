import {
  Archive,
  CalendarClock,
  Check,
  ChevronDown,
  ChevronLeft,
  Clock,
  Copy,
  Database as DatabaseIcon,
  Download,
  ExternalLink,
  LockKeyhole,
  LogOut,
  MessageCircle,
  RefreshCw,
  Save,
  Search,
  Send,
  Upload,
  UserRound,
  X,
} from "lucide-react";
import { ChangeEvent, FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

type ConversationStatus = "open" | "needs_reply" | "replied" | "closed";
type ReplyChannel = "telegram" | "telegram_most" | "vk" | "vk_most" | "email";
type InboxSegment = "main" | "blog" | "most-tsennostey";
type InboxListMode = "conversations" | "subscribers";
type DatabaseSegment = "main" | "blog" | "most-tsennostey";

type Conversation = {
  id: string;
  lead_id: string;
  channel: "telegram" | "vk" | string;
  status: ConversationStatus;
  last_message_at: string | null;
  lead_name: string | null;
  lead_status: string;
  email: string | null;
  phone: string | null;
  identity_display_name: string | null;
  identity_username: string | null;
  is_subscribed: boolean | null;
  last_message_body: string | null;
  last_message_direction: "inbound" | "outbound" | string | null;
  unread_count: number;
};

type InboxMessage = {
  id: string;
  channel: string;
  direction: "inbound" | "outbound" | string;
  message_type: string;
  body: string | null;
  status: string;
  created_at: string;
  sent_at: string | null;
  metadata: Record<string, unknown>;
};

type ReplyChannelOption = {
  channel: ReplyChannel;
  label: string;
  detail: string | null;
  is_default: boolean;
};

type ConversationDetail = {
  conversation: Conversation;
  messages: InboxMessage[];
  reply_channels: ReplyChannelOption[];
};

type LoadState = "idle" | "loading" | "error";
type AuthState = "checking" | "authenticated" | "anonymous";
type AppView = "inbox" | "database" | "broadcasts" | "autoposts" | "followups";
type DatabasePageSize = 20 | 50;

type ExportColumnOption = {
  key: string;
  label: string;
};

type ExportDatabaseOptions = {
  dateFrom: string;
  dateTo: string;
  dateField: "created_at" | "getcourse_created_at";
  columns: string[];
};

const DEFAULT_EXPORT_COLUMNS: ExportColumnOption[] = [
  { key: "lead_id", label: "ID FunnelHub" },
  { key: "getcourse_user_id", label: "ID GetCourse" },
  { key: "name", label: "Имя" },
  { key: "email", label: "Email" },
  { key: "phone", label: "Телефон" },
  { key: "country", label: "Страна" },
  { key: "city", label: "Город" },
  { key: "source", label: "Источник" },
  { key: "article_title", label: "Статья блога" },
  { key: "article_url", label: "Ссылка на статью" },
  { key: "registration_type", label: "Тип регистрации" },
  { key: "getcourse_created_at", label: "Создан в GetCourse" },
  { key: "getcourse_last_activity_at", label: "Последняя активность GetCourse" },
  { key: "status", label: "Статус" },
  { key: "telegram", label: "Telegram" },
  { key: "vk", label: "VK" },
  { key: "utm_source", label: "utm_source" },
  { key: "utm_medium", label: "utm_medium" },
  { key: "utm_campaign", label: "utm_campaign" },
  { key: "search_query", label: "Поисковый запрос / Ключевое слово" },
  { key: "utm_content", label: "utm_content" },
  { key: "utm_group", label: "utm_group" },
  { key: "yclid", label: "Yandex Direct Click ID" },
  { key: "metrika_client_id", label: "Yandex Metrika ClientID" },
  { key: "metrika_visit_id", label: "Yandex Metrika Visit ID" },
  { key: "vk_id", label: "VK-ID из GetCourse" },
  { key: "getcourse_groups", label: "Группы GetCourse" },
  { key: "partner", label: "От партнера" },
  { key: "partner_id", label: "ID партнера" },
  { key: "partner_email", label: "Email партнера" },
  { key: "partner_name", label: "ФИО партнера" },
  { key: "manager_name", label: "ФИО менеджера" },
  { key: "consents", label: "Согласия" },
  { key: "custom_fields", label: "Дополнительные поля" },
  { key: "conversations_count", label: "Диалогов" },
  { key: "messages_count", label: "Сообщений" },
  { key: "created_at", label: "Создан в FunnelHub" },
  { key: "updated_at", label: "Обновлен в FunnelHub" },
];

const PRIMARY_COLUMN_KEYS = [
  "name",
  "email",
  "phone",
  "status",
  "source",
  "created_at",
  "getcourse_user_id",
  "utm_source",
  "utm_medium",
  "utm_campaign",
];

type Broadcast = {
  id: string;
  segment_query: string | null;
  channels: string[];
  status: string;
  total_leads: number;
  processed_leads: number;
  failed_leads: number;
  skipped_leads: number;
  created_at: string;
  updated_at: string;
};


type BroadcastTarget = {
  id: string;
  lead_id: string;
  lead_name: string | null;
  lead_contact: string | null;
  status: string;
  error: string | null;
};

type BroadcastTargetList = {
  items: BroadcastTarget[];
  total: number;
};
type BroadcastList = {
  items: Broadcast[];
  total: number;
  limit: number;
  offset: number;
};

type MigrationFileKey = "tg_prospects" | "vk_prospects";
type MigrationFiles = Record<MigrationFileKey, File | null>;

type MigrationPreview = {
  tg_prospects_total: number;
  vk_prospects_total: number;
  priority_vk: number;
  target_total: number;
  telegram_total: number;
  vk_total: number;
};

type MigrationCampaign = {
  id: string;
  name: string;
  status: string;
  target_total: number;
  telegram_total: number;
  vk_total: number;
  telegram_buyers: number;
  telegram_prospects: number;
  vk_buyers: number;
  vk_prospects: number;
  priority_vk: number;
  excluded_current_telegram: number;
  synced_test: number;
  synced_full: number;
  test_total: number;
  activated_buyers: number;
  activated_prospects: number;
};

type MigrationProspect = {
  lead_id: string;
  getcourse_user_id: number | null;
  name: string | null;
  email: string | null;
  phone: string | null;
  channel: "telegram" | "vk";
  vk_id: string | null;
};

type MigrationProspectList = {
  campaign_id: string | null;
  campaign_name: string | null;
  items: MigrationProspect[];
  total: number;
  limit: number;
  offset: number;
};

const migrationFileSlots: Array<{
  key: MigrationFileKey;
  channel: "telegram" | "vk";
  title: string;
  description: string;
  result: string;
}> = [
  {
    key: "tg_prospects",
    channel: "telegram",
    title: "Непокупатели · Telegram",
    description: "Уже были в Telegram-боте",
    result: "Персональная ссылка → воронка с дня 1",
  },
  {
    key: "vk_prospects",
    channel: "vk",
    title: "Непокупатели · VK",
    description: "Есть VK-ID и диалог с группой",
    result: "Без ссылки → VK-воронка с дня 1",
  },
];

type Autopost = {
  id: string;
  title: string;
  body: string;
  channels: string[];
  status: string;
  source_type: string;
  source_url: string | null;
  scheduled_at: string;
  published_at: string | null;
  created_at: string;
  updated_at: string;
  has_image: boolean;
  image_file_name: string | null;
  publications: AutopostPublication[];
};

type AutopostPublication = {
  id: string;
  channel: string;
  status: string;
  external_post_id: string | null;
  external_post_url: string | null;
  attempted_at: string | null;
  published_at: string | null;
  error: string | null;
};

type AutopostList = {
  items: Autopost[];
  total: number;
  limit: number;
  offset: number;
};

type AutopostScheduleMode = "now" | "scheduled";

type FollowupPost = {
  id: string;
  title: string;
  body: string;
  channels: string[];
  status: string;
  delivery_mode: FollowupDeliveryMode;
  source_type: string;
  source_autopost_id: string | null;
  scheduled_at: string;
  completed_at: string | null;
  total_deliveries: number;
  sent_deliveries: number;
  failed_deliveries: number;
  skipped_deliveries: number;
  created_at: string;
  updated_at: string;
  deliveries: FollowupDelivery[];
};

type FollowupDelivery = {
  id: string;
  lead_id: string;
  lead_name: string | null;
  channel: string;
  status: string;
  available_at: string;
  external_message_id: string | null;
  attempted_at: string | null;
  sent_at: string | null;
  error: string | null;
};

type FollowupPostList = {
  items: FollowupPost[];
  total: number;
  limit: number;
  offset: number;
};

type FollowupRecipientPreview = {
  total: number;
  by_channel: Record<string, number>;
};

type LeadQualityStatus = "target" | "spam";

type DatabaseLead = {
  id: string;
  getcourse_user_id: number | null;
  name: string | null;
  email: string | null;
  phone: string | null;
  city: string | null;
  country: string | null;
  source: string | null;
  article_title?: string | null;
  article_url?: string | null;
  status: string;
  created_at: string;
  updated_at: string;
  telegram: string | null;
  vk: string | null;
  has_telegram?: boolean;
  has_vk?: boolean;
  conversations_count: number;
  messages_count: number;
  quality_status?: LeadQualityStatus | null;
};

type DatabaseLeadList = {
  items: DatabaseLead[];
  total: number;
  limit: number;
  offset: number;
};

type DatabaseLeadDetail = {
  lead: DatabaseLead;
  bot_links: Array<{
    channel: string;
    label: string;
    url: string;
    token: string;
    expires_at: string | null;
  }>;
  profile_fields: Array<Record<string, unknown>>;
  contacts: Array<Record<string, unknown>>;
  identities: Array<Record<string, unknown>>;
  external_ids: Array<Record<string, unknown>>;
  utm_snapshots: Array<Record<string, unknown>>;
  custom_fields: Array<Record<string, unknown>>;
  consents: Array<Record<string, unknown>>;
  email_subscriptions: Array<Record<string, unknown>>;
  funnel_states: Array<Record<string, unknown>>;
  recent_messages: Array<Record<string, unknown>>;
  raw_getcourse_data: Record<string, unknown>;
  quiz?: {
    status?: string | null;
    is_completed?: boolean;
    messenger?: string | null;
    known?: string | null;
    goal?: string | null;
    training?: string | null;
  } | null;
};

function getLeadQuiz(detail: DatabaseLeadDetail) {
  if (detail.quiz !== undefined) {
    return detail.quiz;
  }
  const cfMap = new Map<string, string>();
  for (const cf of detail.custom_fields || []) {
    if (typeof cf.key === "string" && cf.value !== null && cf.value !== undefined) {
      cfMap.set(cf.key, String(cf.value));
    }
  }
  const raw = (detail.raw_getcourse_data || {}) as Record<string, unknown>;
  const status = cfMap.get("quiz_status") || (typeof raw.quiz_status === "string" ? raw.quiz_status : null);
  const messenger = cfMap.get("quiz_messenger") || (typeof raw.quiz_messenger === "string" ? raw.quiz_messenger : null);
  const known = cfMap.get("quiz_known") || (typeof raw.quiz_known === "string" ? raw.quiz_known : null);
  const goal = cfMap.get("quiz_goal") || (typeof raw.quiz_goal === "string" ? raw.quiz_goal : null);
  const training = cfMap.get("quiz_training") || (typeof raw.quiz_training === "string" ? raw.quiz_training : null);

  const hasAnyAnswer = Boolean(messenger || known || goal || training);
  const hasAllAnswers = Boolean(messenger && known && goal && training);

  if (detail.lead.source === "blog" && !hasAnyAnswer) {
    return null;
  }
  if (!status && !hasAnyAnswer) {
    return null;
  }
  if (status === "completed" && !hasAnyAnswer) {
    return null;
  }
  if (status === "draft") {
    return {
      status: "draft",
      is_completed: false,
      messenger: null,
      known: null,
      goal: null,
      training: null,
    };
  }

  const isCompleted = status === "completed" || hasAllAnswers;
  return {
    status: isCompleted ? "completed" : "draft",
    is_completed: isCompleted,
    messenger,
    known,
    goal,
    training,
  };
}

type DatabaseImportSummary = {
  batch_id: string;
  total_rows: number;
  processed_rows: number;
  failed_rows: number;
  created_rows: number;
  updated_rows: number;
  errors: Array<Record<string, unknown>>;
};

type ImportPreview = {
  headers: string[];
  rows: string[][];
  suggested_mapping: Record<string, string>;
};

type ImportBatchSummary = {
  id: string;
  file_name: string;
  file_format: string;
  status: string;
  total_rows: number;
  processed_rows: number;
  failed_rows: number;
  created_at: string;
};

type ImportBatchDetail = {
  batch: ImportBatchSummary;
  errors: Array<Record<string, unknown>>;
};

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

const statusLabels: Record<ConversationStatus, string> = {
  open: "Открыт",
  needs_reply: "Ждет ответа",
  replied: "Отвечен",
  closed: "Закрыт",
};

const channelLabels: Record<string, string> = {
  telegram: "Telegram",
  telegram_most: "Telegram — Мост ценностей",
  vk_most: "ВКонтакте — Мост ценностей",
  vk: "VK",
  email: "Email",
};

type FollowupDeliveryMode = "queued" | "immediate";

const followupDeliveryModeLabels: Record<FollowupDeliveryMode, string> = {
  queued: "В очередь",
  immediate: "Срочно",
};

const publicAutopostChannelLabels: Record<string, string> = {
  telegram: "Telegram",
  vk: "VK группа",
};

const autopostStatusLabels: Record<string, string> = {
  queued: "В очереди",
  scheduled: "Запланирован",
  publishing: "Публикуется",
  published: "Опубликован",
  failed: "Ошибка",
  partial_failed: "Частично",
  cancelled: "Отменен",
  pending: "Ожидает",
  sending: "Отправляется",
  completed: "Завершен",
  sent: "Отправлено",
  skipped_unsubscribed: "Пропущен",
};

const sourceTypeLabels: Record<string, string> = {
  manual: "Ручной",
  youtube: "YouTube",
  telegram: "Telegram",
  vk: "VK",
  other: "Другое",
};

const publicAutopostSourceTypes = ["manual", "telegram", "vk", "other"];

const filters: Array<{ value: ConversationStatus | "all"; label: string }> = [
  { value: "all", label: "Все" },
  { value: "needs_reply", label: "Ждут" },
  { value: "open", label: "Открытые" },
  { value: "replied", label: "Отвеченные" },
  { value: "closed", label: "Закрытые" },
];

const inboxSegments: Array<{ value: InboxSegment; label: string }> = [
  { value: "main", label: "Основной Inbox" },
  { value: "blog", label: "Блог" },
  { value: "most-tsennostey", label: "Мост ценностей" },
];

const databaseSegments: Array<{ value: DatabaseSegment; label: string }> = [
  { value: "main", label: "Общая база" },
  { value: "blog", label: "Блог" },
  { value: "most-tsennostey", label: "Мост ценностей" },
];


export function App() {
  const [authState, setAuthState] = useState<AuthState>("checking");
  const [adminName, setAdminName] = useState<string | null>(null);
  const [activeView, setActiveView] = useState<AppView>("inbox");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [filter, setFilter] = useState<ConversationStatus | "all">("all");
  const [inboxSegment, setInboxSegment] = useState<InboxSegment>("main");
  const [inboxListMode, setInboxListMode] = useState<InboxListMode>("conversations");
  const [query, setQuery] = useState("");
  const [draft, setDraft] = useState("");
  const [replyChannels, setReplyChannels] = useState<ReplyChannel[]>([]);
  const [listState, setListState] = useState<LoadState>("idle");
  const [detailState, setDetailState] = useState<LoadState>("idle");
  const [replyState, setReplyState] = useState<LoadState>("idle");
  const [databaseQuery, setDatabaseQuery] = useState("");
  const [databaseSegment, setDatabaseSegment] = useState<DatabaseSegment>("main");
  const [databaseList, setDatabaseList] = useState<DatabaseLeadList | null>(null);
  const [databasePageSize, setDatabasePageSize] = useState<DatabasePageSize>(50);
  const [databaseOffset, setDatabaseOffset] = useState(0);
  const [selectedLeadId, setSelectedLeadId] = useState<string | null>(null);
  const [selectedLeadDetail, setSelectedLeadDetail] = useState<DatabaseLeadDetail | null>(null);
  const [databaseState, setDatabaseState] = useState<LoadState>("idle");
  const [databaseDetailState, setDatabaseDetailState] = useState<LoadState>("idle");
  const [databaseImportState, setDatabaseImportState] = useState<LoadState>("idle");
  const [databaseImportSummary, setDatabaseImportSummary] =
    useState<DatabaseImportSummary | null>(null);
  const [updatingQualityLeadIds, setUpdatingQualityLeadIds] = useState<Record<string, boolean>>({});
  const [error, setError] = useState<string | null>(null);

  const checkAuth = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/api/auth/me`, {
        credentials: "include",
      });
      if (!response.ok) {
        setAuthState("anonymous");
        setAdminName(null);
        return;
      }
      const payload = (await response.json()) as { username: string | null };
      setAdminName(payload.username);
      setAuthState("authenticated");
    } catch {
      setAuthState("anonymous");
      setAdminName(null);
    }
  }, []);

  const selectedConversation = useMemo(
    () => conversations.find((conversation) => conversation.id === selectedId) ?? null,
    [conversations, selectedId]
  );

  const visibleConversations = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    if (!normalizedQuery) {
      return conversations;
    }
    return conversations.filter((conversation) =>
      [
        conversation.lead_name,
        conversation.identity_display_name,
        conversation.identity_username,
        conversation.email,
        conversation.phone,
        conversation.last_message_body,
      ]
        .filter(Boolean)
        .some((value) => value!.toLowerCase().includes(normalizedQuery))
    );
  }, [conversations, query]);

  const loadConversations = useCallback(async () => {
    setListState("loading");
    setError(null);
    try {
      const params = new URLSearchParams();
      if (filter !== "all") params.set("status", filter);
      if (inboxSegment === "most-tsennostey") {
        params.set("source", "most-tsennostey");
      } else if (inboxSegment === "blog") {
        params.set("source", "blog");
      } else {
        params.set("exclude_source", "most-tsennostey,blog");
      }
      const queryString = params.toString();
      const endpoint = inboxListMode === "subscribers" ? "subscribers" : "conversations";
      const response = await fetch(`${API_BASE_URL}/api/inbox/${endpoint}${queryString ? `?${queryString}` : ""}`, {
        credentials: "include",
      });
      if (response.status === 401) {
        setAuthState("anonymous");
        setConversations([]);
        setSelectedId(null);
        setListState("idle");
        return;
      }
      if (!response.ok) {
        throw new Error(`Inbox list failed: ${response.status}`);
      }
      const payload = (await response.json()) as Conversation[];
      setConversations(payload);
      setSelectedId((current) => {
        if (current && payload.some((conversation) => conversation.id === current)) {
          return current;
        }
        const linkedConversationId = getLinkedConversationId();
        if (linkedConversationId && payload.some((conversation) => conversation.id === linkedConversationId)) {
          return linkedConversationId;
        }
        return payload[0]?.id ?? null;
      });
      setListState("idle");
    } catch (caught) {
      setListState("error");
      setError(formatError(caught));
    }
  }, [filter, inboxListMode, inboxSegment]);

  const loadDetail = useCallback(async (conversationId: string) => {
    setDetailState("loading");
    setError(null);
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/inbox/${inboxListMode === "subscribers" ? "subscribers" : "conversations"}/${conversationId}`,
        { credentials: "include" }
      );
      if (response.status === 401) {
        setAuthState("anonymous");
        setDetail(null);
        setDetailState("idle");
        return;
      }
      if (response.status === 404 && inboxListMode === "subscribers") {
        const targetResponse = await fetch(
          `${API_BASE_URL}/api/inbox/leads/${conversationId}/inbox-target`,
          { credentials: "include" }
        );
        if (targetResponse.ok) {
          const target = (await targetResponse.json()) as {
            kind: "conversation" | "subscriber";
            id: string;
          };
          if (target.kind === "conversation") {
            setInboxListMode("conversations");
            setSelectedId(target.id);
            window.history.replaceState(null, "", `?conversation=${target.id}`);
            return;
          }
        }
      }
      if (!response.ok) {
        throw new Error(`Inbox detail failed: ${response.status}`);
      }
      const payload = (await response.json()) as ConversationDetail;
      setDetail(payload);
      setDetailState("idle");
    } catch (caught) {
      setDetailState("error");
      setError(formatError(caught));
    }
  }, [inboxListMode]);

  const loadDatabaseLeads = useCallback(async (requestedOffset?: number) => {
    const nextOffset =
      typeof requestedOffset === "number" && Number.isFinite(requestedOffset)
        ? requestedOffset
        : databaseOffset;
    setDatabaseState("loading");
    setError(null);
    try {
      const params = new URLSearchParams({
        limit: String(databasePageSize),
        offset: String(nextOffset),
      });
      if (databaseQuery.trim()) {
        params.set("q", databaseQuery.trim());
      }
      if (databaseSegment === "most-tsennostey") {
        params.set("source", "most-tsennostey");
      } else if (databaseSegment === "blog") {
        params.set("source", "blog");
      } else {
        params.set("exclude_source", "most-tsennostey,blog");
      }
      const response = await fetch(`${API_BASE_URL}/api/inbox/database/leads?${params}`, {
        credentials: "include",
      });
      if (response.status === 401) {
        setAuthState("anonymous");
        setDatabaseList(null);
        setSelectedLeadId(null);
        setDatabaseState("idle");
        return;
      }
      if (!response.ok) {
        throw new Error(await readApiError(response, `Database list failed: ${response.status}`));
      }
      const payload = (await response.json()) as DatabaseLeadList;
      if (payload.items.length === 0 && payload.total > 0 && payload.offset > 0) {
        const lastPageOffset =
          Math.floor((payload.total - 1) / payload.limit) * payload.limit;
        setDatabaseOffset(lastPageOffset);
        setDatabaseState("idle");
        return;
      }
      setDatabaseList(payload);
      setDatabaseOffset(payload.offset);
      setSelectedLeadId((current) => {
        if (current && payload.items.some((lead) => lead.id === current)) {
          return current;
        }
        return payload.items[0]?.id ?? null;
      });
      setDatabaseState("idle");
    } catch (caught) {
      setDatabaseState("error");
      setError(formatError(caught));
    }
  }, [databaseOffset, databasePageSize, databaseQuery, databaseSegment]);

  const loadDatabaseLeadDetail = useCallback(async (leadId: string) => {
    setDatabaseDetailState("loading");
    setError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/api/inbox/database/leads/${leadId}`, {
        credentials: "include",
      });
      if (response.status === 401) {
        setAuthState("anonymous");
        setSelectedLeadDetail(null);
        setDatabaseDetailState("idle");
        return;
      }
      if (!response.ok) {
        throw new Error(`Database detail failed: ${response.status}`);
      }
      const payload = (await response.json()) as DatabaseLeadDetail;
      setSelectedLeadDetail(payload);
      setDatabaseDetailState("idle");
    } catch (caught) {
      setDatabaseDetailState("error");
      setError(formatError(caught));
    }
  }, [databaseSegment]);

  useEffect(() => {
    void checkAuth();
  }, [checkAuth]);

  useEffect(() => {
    if (authState === "authenticated") {
      void loadConversations();
    }
  }, [authState, loadConversations]);

  useEffect(() => {
    if (authState === "authenticated" && activeView === "database") {
      void loadDatabaseLeads();
    }
  }, [activeView, authState, loadDatabaseLeads]);

  useEffect(() => {
    if (selectedId) {
      void loadDetail(selectedId);
    } else {
      setDetail(null);
      setReplyChannels([]);
    }
  }, [loadDetail, selectedId]);

  useEffect(() => {
    if (!detail) {
      setReplyChannels([]);
      return;
    }
    const defaultChannels = detail.reply_channels
      .filter((option) => option.is_default)
      .map((option) => option.channel);
    setReplyChannels(
      defaultChannels.length > 0
        ? defaultChannels
        : detail.reply_channels.slice(0, 1).map((option) => option.channel)
    );
  }, [detail]);

  useEffect(() => {
    if (activeView === "database" && selectedLeadId) {
      void loadDatabaseLeadDetail(selectedLeadId);
    } else {
      setSelectedLeadDetail(null);
    }
  }, [activeView, loadDatabaseLeadDetail, selectedLeadId]);

  async function submitReply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId || !draft.trim() || replyChannels.length === 0) {
      return;
    }

    setReplyState("loading");
    setError(null);
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/inbox/${inboxListMode === "subscribers" ? "subscribers" : "conversations"}/${selectedId}/reply`,
        {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: draft.trim(), channels: replyChannels }),
        }
      );
      if (!response.ok) {
        const payload = (await response.json().catch(() => null)) as {
          detail?: string;
        } | null;
        throw new Error(payload?.detail ?? `Reply failed: ${response.status}`);
      }
      setDraft("");
      await loadConversations();
      await loadDetail(selectedId);
      setReplyState("idle");
    } catch (caught) {
      setReplyState("error");
      setError(formatError(caught));
    }
  }

  async function updateStatus(status: ConversationStatus) {
    if (!selectedId) {
      return;
    }
    setError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/api/inbox/conversations/${selectedId}`, {
        method: "PATCH",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      if (!response.ok) {
        throw new Error(`Status update failed: ${response.status}`);
      }
      await loadConversations();
      await loadDetail(selectedId);
    } catch (caught) {
      setError(formatError(caught));
    }
  }

  function handleSelectConversation(conversationId: string) {
    window.history.replaceState(
      null,
      "",
      inboxListMode === "subscribers" ? "?subscribers" : `?conversation=${conversationId}`
    );
    setSelectedId(conversationId);
  }

  async function openLeadInInbox(leadId: string) {
    setError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/api/inbox/leads/${leadId}/inbox-target`, {
        credentials: "include",
      });
      if (!response.ok) {
        throw new Error(await readApiError(response, "Для лида нет активного канала для ответа."));
      }
      const target = (await response.json()) as { kind: "conversation" | "subscriber"; id: string };
      setActiveView("inbox");
      setInboxListMode(target.kind === "subscriber" ? "subscribers" : "conversations");
      setSelectedId(target.id);
      window.history.replaceState(null, "", target.kind === "subscriber" ? "?subscribers" : `?conversation=${target.id}`);
    } catch (caught) {
      setError(formatError(caught));
    }
  }

  function switchView(view: AppView) {
    setActiveView(view);
    const url = view === "inbox" && selectedId ? `?conversation=${selectedId}` : window.location.pathname;
    window.history.replaceState(null, "", url);
  }

  function toggleReplyChannel(channel: ReplyChannel) {
    setReplyChannels((current) =>
      current.includes(channel)
        ? current.filter((selectedChannel) => selectedChannel !== channel)
        : [...current, channel]
    );
  }

  function submitDatabaseSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSelectedLeadId(null);
    setDatabaseOffset(0);
    void loadDatabaseLeads(0);
  }

  function changeDatabasePageSize(size: DatabasePageSize) {
    setSelectedLeadId(null);
    setDatabasePageSize(size);
    setDatabaseOffset(0);
  }

  function changeDatabasePage(offset: number) {
    const nextOffset = Math.max(0, offset);
    setSelectedLeadId(null);
    setDatabaseOffset(nextOffset);
  }

  async function exportDatabase(options?: ExportDatabaseOptions) {
    setError(null);
    try {
      const params = new URLSearchParams();
      if (databaseQuery.trim()) {
        params.set("q", databaseQuery.trim());
      }
      if (databaseSegment === "most-tsennostey") {
        params.set("source", "most-tsennostey");
      } else if (databaseSegment === "blog") {
        params.set("source", "blog");
      } else {
        params.set("exclude_source", "most-tsennostey,blog");
      }
      if (options?.dateFrom) {
        params.set("date_from", options.dateFrom);
      }
      if (options?.dateTo) {
        params.set("date_to", options.dateTo);
      }
      if (options?.dateField) {
        params.set("date_field", options.dateField);
      }
      if (options?.columns && options.columns.length > 0) {
        params.set("columns", options.columns.join(","));
      }
      const suffix = params.toString() ? `?${params}` : "";
      const response = await fetch(
        `${API_BASE_URL}/api/inbox/database/leads/export.xlsx${suffix}`,
        { credentials: "include" }
      );
      if (!response.ok) {
        throw new Error(`Export failed: ${response.status}`);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `funnelhub-leads-${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(formatError(caught));
      throw caught;
    }
  }

  const [importFile, setImportFile] = useState<File | null>(null);
  const [showImportHistory, setShowImportHistory] = useState(false);
  const [showExportModal, setShowExportModal] = useState(false);

  function openImportModal(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) {
      setImportFile(file);
    }
  }

  async function saveLeadVkId(leadId: string, vkId: string) {
    setError(null);
    const response = await fetch(`${API_BASE_URL}/api/inbox/database/leads/${leadId}/vk-id`, {
      method: "PUT",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ vk_id: vkId }),
    });
    if (!response.ok) {
      const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
      throw new Error(payload?.detail || `VK-ID save failed: ${response.status}`);
    }
    const payload = (await response.json()) as DatabaseLeadDetail;
    setSelectedLeadDetail(payload);
    await loadDatabaseLeads();
  }

  async function updateLeadQualityStatus(
    leadId: string,
    qualityStatus: LeadQualityStatus | null
  ) {
    const previousListStatus =
      databaseList?.items.find((item) => item.id === leadId)?.quality_status ?? null;
    const previousDetailStatus =
      selectedLeadDetail?.lead.id === leadId
        ? (selectedLeadDetail.lead.quality_status ?? null)
        : null;

    setError(null);
    setUpdatingQualityLeadIds((current) => ({ ...current, [leadId]: true }));
    setDatabaseList((current) =>
      current
        ? {
            ...current,
            items: current.items.map((item) =>
              item.id === leadId ? { ...item, quality_status: qualityStatus } : item
            ),
          }
        : current
    );
    setSelectedLeadDetail((current) =>
      current && current.lead.id === leadId
        ? { ...current, lead: { ...current.lead, quality_status: qualityStatus } }
        : current
    );

    try {
      const response = await fetch(
        `${API_BASE_URL}/api/inbox/database/leads/${leadId}/quality-status`,
        {
          method: "PATCH",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ quality_status: qualityStatus }),
        }
      );
      if (!response.ok) {
        const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(payload?.detail || `Ошибка сохранения статуса: ${response.status}`);
      }
      const payload = (await response.json()) as {
        lead_id: string;
        quality_status: LeadQualityStatus | null;
      };
      setDatabaseList((current) =>
        current
          ? {
              ...current,
              items: current.items.map((item) =>
                item.id === leadId ? { ...item, quality_status: payload.quality_status } : item
              ),
            }
          : current
      );
      setSelectedLeadDetail((current) =>
        current && current.lead.id === leadId
          ? { ...current, lead: { ...current.lead, quality_status: payload.quality_status } }
          : current
      );
    } catch (caught) {
      setDatabaseList((current) =>
        current
          ? {
              ...current,
              items: current.items.map((item) =>
                item.id === leadId ? { ...item, quality_status: previousListStatus } : item
              ),
            }
          : current
      );
      setSelectedLeadDetail((current) =>
        current && current.lead.id === leadId
          ? { ...current, lead: { ...current.lead, quality_status: previousDetailStatus } }
          : current
      );
      setError(formatError(caught));
    } finally {
      setUpdatingQualityLeadIds((current) => {
        const next = { ...current };
        delete next[leadId];
        return next;
      });
    }
  }

  async function deleteDatabaseLead(leadId: string) {
    setError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/api/inbox/database/leads/${leadId}`, {
        method: "DELETE",
        credentials: "include",
      });
      if (!response.ok) {
        const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(payload?.detail || `Ошибка удаления: ${response.status}`);
      }
      setSelectedLeadId(null);
      setSelectedLeadDetail(null);
      await loadDatabaseLeads();
    } catch (caught) {
      setError(formatError(caught));
    }
  }

  async function handleLogin(username: string, password: string) {
    setError(null);
    const response = await fetch(`${API_BASE_URL}/api/auth/login`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    if (!response.ok) {
      if (response.status === 503) {
        throw new Error("Доступ еще не настроен на сервере.");
      }
      throw new Error("Неверный логин или пароль.");
    }
    const payload = (await response.json()) as { username: string | null };
    setAdminName(payload.username);
    setAuthState("authenticated");
    await loadConversations();
  }

  async function logout() {
    await fetch(`${API_BASE_URL}/api/auth/logout`, {
      method: "POST",
      credentials: "include",
    });
    setAuthState("anonymous");
    setAdminName(null);
    setConversations([]);
    setSelectedId(null);
    setDetail(null);
    setDatabaseList(null);
    setSelectedLeadId(null);
    setSelectedLeadDetail(null);
  }

  if (authState === "checking") {
    return (
      <main className="login-shell">
        <div className="login-card">
          <div className="login-mark" aria-hidden="true">
            <LockKeyhole size={28} />
          </div>
          <p className="eyebrow">FunnelHub</p>
          <h1>Inbox</h1>
          <p className="login-copy">Проверяем доступ...</p>
        </div>
      </main>
    );
  }

  if (authState === "anonymous") {
    return <LoginScreen onLogin={handleLogin} />;
  }

  if (activeView === "database") {
    return (
      <main className="database-shell">
        <DatabaseWorkspace
          adminName={adminName}
          databaseDetailState={databaseDetailState}
          databaseImportState={databaseImportState}
          databaseImportSummary={databaseImportSummary}
          databaseList={databaseList}
          databasePageSize={databasePageSize}
          databaseQuery={databaseQuery}
          databaseSegment={databaseSegment}
          databaseState={databaseState}
          onChangePage={changeDatabasePage}
          onChangePageSize={changeDatabasePageSize}
          onExport={() => setShowExportModal(true)}
          onImport={openImportModal}
          onOpenHistory={() => setShowImportHistory(true)}
          onLogout={() => void logout()}
          onQueryChange={setDatabaseQuery}
          onSegmentChange={(segment) => {
            setDatabaseOffset(0);
            setSelectedLeadId(null);
            setDatabaseSegment(segment);
          }}
          onRefresh={() => void loadDatabaseLeads()}
          onSaveLeadVkId={(leadId, vkId) => saveLeadVkId(leadId, vkId)}
          onUpdateLeadQualityStatus={(leadId, status) => void updateLeadQualityStatus(leadId, status)}
          onOpenLeadInInbox={openLeadInInbox}
          onDeleteLead={deleteDatabaseLead}
          onSearch={(event) => void submitDatabaseSearch(event)}
          onSelectLead={setSelectedLeadId}
          onSwitchView={switchView}
          selectedLeadDetail={selectedLeadDetail}
          selectedLeadId={selectedLeadId}
          updatingQualityLeadIds={updatingQualityLeadIds}
        />
        {showExportModal ? (
          <ExportDatabaseModal
            onClose={() => setShowExportModal(false)}
            onExport={exportDatabase}
          />
        ) : null}
        {importFile ? (
          <ImportManagerModal
            file={importFile}
            onClose={() => setImportFile(null)}
            onSuccess={(summary) => {
              setDatabaseImportSummary(summary);
              setImportFile(null);
              void loadDatabaseLeads();
            }}
          />
        ) : null}
        {showImportHistory ? (
          <ImportHistoryModal onClose={() => setShowImportHistory(false)} />
        ) : null}
        {error ? (
          <div className="toast" role="status">
            {error}
          </div>
        ) : null}
      </main>
    );
  }


  if (activeView === "broadcasts") {
    return (
      <main className="database-shell">
        <BroadcastsWorkspace
          adminName={adminName}
          activeView={activeView}
          onSwitchView={switchView}
          onLogout={() => void logout()}
        />
        {error ? (
          <div className="toast" role="status">
            {error}
          </div>
        ) : null}
      </main>
    );
  }

  if (activeView === "autoposts") {
    return (
      <main className="database-shell">
        <AutopostsWorkspace
          adminName={adminName}
          activeView={activeView}
          onSwitchView={switchView}
          onLogout={() => void logout()}
        />
        {error ? (
          <div className="toast" role="status">
            {error}
          </div>
        ) : null}
      </main>
    );
  }

  if (activeView === "followups") {
    return (
      <main className="database-shell">
        <FollowupPostsWorkspace
          adminName={adminName}
          activeView={activeView}
          onSwitchView={switchView}
          onLogout={() => void logout()}
        />
        {error ? (
          <div className="toast" role="status">
            {error}
          </div>
        ) : null}
      </main>
    );
  }

  return (
    <main className="app-shell">
      <section className={`conversation-panel ${selectedId ? "is-hidden-mobile" : ""}`}>
        <header className="panel-header">
          <div>
            <p className="eyebrow">FunnelHub</p>
            <h1>Inbox</h1>
            <ViewSwitch activeView={activeView} onSwitchView={switchView} />
          </div>
          <div className="panel-actions" aria-label="Действия inbox">
            <button className="icon-button" onClick={() => void loadConversations()} type="button">
              <RefreshCw aria-hidden="true" size={18} />
              <span className="sr-only">Обновить список</span>
            </button>
            <button className="icon-button secondary" onClick={() => void logout()} type="button">
              <LogOut aria-hidden="true" size={18} />
              <span className="sr-only">Выйти{adminName ? `, ${adminName}` : ""}</span>
            </button>
          </div>
        </header>

        <div className="search-field">
          <Search aria-hidden="true" size={18} />
          <input
            aria-label="Поиск диалогов"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Имя, контакт, сообщение"
          />
        </div>

        <nav className="view-switch inbox-source-tabs" aria-label="Разделы Inbox">
          {inboxSegments.map((segment) => (
            <button
              className={inboxSegment === segment.value ? "view-tab is-active" : "view-tab"}
              key={segment.value}
              onClick={() => {
                setSelectedId(null);
                setInboxSegment(segment.value);
              }}
              type="button"
            >
              {segment.label}
            </button>
          ))}
        </nav>

        <nav className="filter-row" aria-label="Тип списка Inbox">
          <button className={inboxListMode === "conversations" ? "filter-chip is-active" : "filter-chip"} onClick={() => { setSelectedId(null); setInboxListMode("conversations"); }} type="button">
            Диалоги
          </button>
          <button className={inboxListMode === "subscribers" ? "filter-chip is-active" : "filter-chip"} onClick={() => { setSelectedId(null); setInboxListMode("subscribers"); }} type="button">
            Активные подписчики
          </button>
        </nav>

        {inboxListMode === "conversations" ? <div className="filter-row" aria-label="Фильтр диалогов">
          {filters.map((item) => (
            <button
              className={filter === item.value ? "filter-chip is-active" : "filter-chip"}
              key={item.value}
              onClick={() => {
                setSelectedId(null);
                setFilter(item.value);
              }}
              type="button"
            >
              {item.label}
            </button>
          ))}
        </div> : null}

        <div className="conversation-list" aria-live="polite">
          {listState === "loading" ? <ConversationSkeleton /> : null}
          {listState !== "loading" && visibleConversations.length === 0 ? (
            <EmptyList />
          ) : null}
          {visibleConversations.map((conversation) => (
            <button
              className={
                conversation.id === selectedId
                  ? "conversation-item is-selected"
                  : "conversation-item"
              }
              key={conversation.id}
              onClick={() => handleSelectConversation(conversation.id)}
              type="button"
            >
              <span className={`channel-dot channel-${conversation.channel}`} />
              <span className="conversation-main">
                <span className="conversation-title">
                  {displayName(conversation)}
                  {conversation.unread_count > 0 ? (
                    <span className="unread-count">{conversation.unread_count}</span>
                  ) : null}
                </span>
                <span className="conversation-preview">
                  {conversation.last_message_body ?? "Пока нет сообщений"}
                </span>
              </span>
              <span className="conversation-meta">
                {inboxListMode === "conversations" ? <StatusPill status={conversation.status} /> : null}
                <time>{formatRelativeDate(conversation.last_message_at)}</time>
              </span>
            </button>
          ))}
        </div>
      </section>

      <section className={`chat-panel ${selectedId ? "is-active-mobile" : ""}`}>
        {selectedConversation && detail ? (
          <>
            <header className="chat-header">
              <button className="back-button" onClick={() => setSelectedId(null)} type="button">
                <ChevronLeft aria-hidden="true" size={18} />
                <span>Назад</span>
              </button>
              <div className="lead-heading">
                <div className="avatar" aria-hidden="true">
                  <UserRound size={22} />
                </div>
                <div>
                  <h2>{displayName(selectedConversation)}</h2>
                  <p>
                    {channelLabels[selectedConversation.channel] ?? selectedConversation.channel}
                    {selectedConversation.identity_username
                      ? ` · @${selectedConversation.identity_username}`
                      : ""}
                  </p>
                </div>
              </div>
              {inboxListMode === "conversations" ? <div className="header-actions">
                <button
                  className="soft-button"
                  onClick={() => void updateStatus("replied")}
                  type="button"
                >
                  <Check aria-hidden="true" size={17} />
                  <span>Отвечен</span>
                </button>
                <button
                  className="soft-button"
                  onClick={() => void updateStatus("closed")}
                  type="button"
                >
                  <Archive aria-hidden="true" size={17} />
                  <span>Закрыть</span>
                </button>
              </div> : null}
            </header>

            <div className="workspace">
              <div className="message-stream" aria-live="polite">
                {detailState === "loading" ? <MessageSkeleton /> : null}
                {detail.messages.map((message) => (
                  <article
                    className={
                      message.direction === "outbound"
                        ? "message-bubble is-outbound"
                        : "message-bubble is-inbound"
                    }
                    key={message.id}
                  >
                    <p>{message.body}</p>
                    <footer>
                      <span>
                        {message.direction === "outbound" ? "Айсу" : "Клиент"} ·{" "}
                        {channelLabels[message.channel] ?? message.channel}
                      </span>
                      <time>{formatTime(message.created_at)}</time>
                    </footer>
                  </article>
                ))}
              </div>

              <aside className="lead-panel">
                <div className="lead-block">
                  <span className="lead-label">Статус</span>
                  <StatusPill status={selectedConversation.status} />
                </div>
                <div className="lead-block">
                  <span className="lead-label">Канал</span>
                  <strong>
                    {channelLabels[selectedConversation.channel] ?? selectedConversation.channel}
                  </strong>
                </div>
                <div className="lead-block">
                  <span className="lead-label">Контакты</span>
                  <p>{selectedConversation.email ?? "email не указан"}</p>
                  <p>{selectedConversation.phone ?? "телефон не указан"}</p>
                </div>
                <div className="lead-block">
                  <span className="lead-label">Подписка</span>
                  <strong>
                    {selectedConversation.is_subscribed ? "активна" : "неактивна"}
                  </strong>
                </div>
              </aside>
            </div>

            <form className="reply-box" onSubmit={(event) => void submitReply(event)}>
              <label htmlFor="reply">Ответ</label>
              {detail.reply_channels.length > 0 ? (
                <div className="reply-targets" role="group" aria-label="Куда отправить">
                  <span className="reply-targets-title">Куда отправить</span>
                  <div className="reply-target-list">
                    {detail.reply_channels.map((option) => (
                      <label className="reply-target" key={option.channel}>
                        <input
                          checked={replyChannels.includes(option.channel)}
                          onChange={() => toggleReplyChannel(option.channel)}
                          type="checkbox"
                        />
                        <span>
                          <strong>{option.label}</strong>
                          {option.detail ? <small>{option.detail}</small> : null}
                        </span>
                      </label>
                    ))}
                  </div>
                </div>
              ) : (
                <p className="reply-unavailable">Нет активного канала для ответа.</p>
              )}
              <textarea
                id="reply"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                placeholder="Напишите личный ответ..."
                rows={3}
              />
              <button
                className="send-button"
                disabled={replyState === "loading" || replyChannels.length === 0}
                type="submit"
              >
                <Send aria-hidden="true" size={18} />
                <span>
                  {replyState === "loading"
                    ? "Отправка"
                    : replyChannels.length > 1
                      ? `Отправить: ${replyChannels.length}`
                      : "Отправить"}
                </span>
              </button>
            </form>
          </>
        ) : (
          <div className="blank-chat">
            <MessageCircle aria-hidden="true" size={42} />
            <h2>Выберите диалог</h2>
            <p>Входящие из Telegram и VK появятся здесь после первого сообщения клиента.</p>
          </div>
        )}
      </section>

      {error ? (
        <div className="toast" role="status">
          {error}
        </div>
      ) : null}
    </main>
  );
}

function getLinkedConversationId() {
  return new URLSearchParams(window.location.search).get("conversation");
}

function ViewSwitch({
  activeView,
  onSwitchView,
}: {
  activeView: AppView;
  onSwitchView: (view: AppView) => void;
}) {
  return (
    <nav className="view-switch" aria-label="Разделы">
      <button
        className={activeView === "inbox" ? "view-tab is-active" : "view-tab"}
        onClick={() => onSwitchView("inbox")}
        type="button"
      >
        <MessageCircle aria-hidden="true" size={16} />
        <span>Inbox</span>
      </button>
            <button
        className={activeView === "database" ? "view-tab is-active" : "view-tab"}
        onClick={() => onSwitchView("database")}
        type="button"
      >
        <DatabaseIcon aria-hidden="true" size={16} />
        <span>База</span>
      </button>
      <button
        className={activeView === "followups" ? "view-tab is-active" : "view-tab"}
        onClick={() => onSwitchView("followups")}
        type="button"
      >
        <Send aria-hidden="true" size={16} />
        <span>Авторассылка</span>
      </button>
      {/* Вкладки скрыты из навигации по запросу (функционал сохранен в системе)
      <button
        className={activeView === "broadcasts" ? "view-tab is-active" : "view-tab"}
        onClick={() => onSwitchView("broadcasts")}
        type="button"
      >
        <Send aria-hidden="true" size={16} />
        <span>Рассылки</span>
      </button>
      <button
        className={activeView === "autoposts" ? "view-tab is-active" : "view-tab"}
        onClick={() => onSwitchView("autoposts")}
        type="button"
      >
        <CalendarClock aria-hidden="true" size={16} />
        <span>Автопостинг</span>
      </button>
      */}
    </nav>
  );
}

function LegacyTelegramMigrationWorkspace({
  adminName,
  activeView,
  onSwitchView,
  onLogout,
}: {
  adminName: string | null;
  activeView: AppView;
  onSwitchView: (view: AppView) => void;
  onLogout: () => void;
}) {
  const [migrationFiles, setMigrationFiles] = useState<MigrationFiles>({
    tg_prospects: null,
    vk_prospects: null,
  });
  const [preview, setPreview] = useState<MigrationPreview | null>(null);
  const [campaign, setCampaign] = useState<MigrationCampaign | null>(null);
  const [state, setState] = useState<LoadState>("idle");
  const [error, setError] = useState<string | null>(null);
  const selectedFiles = Object.values(migrationFiles).filter(Boolean).length;

  function selectMigrationFile(key: MigrationFileKey, file: File | null) {
    setMigrationFiles((current) => ({ ...current, [key]: file }));
    setPreview(null);
  }

  function buildFilesForm() {
    if (Object.values(migrationFiles).some((file) => file === null)) {
      throw new Error("Выберите оба файла непокупателей: Telegram и VK.");
    }
    const form = new FormData();
    form.append("tg_prospects_file", migrationFiles.tg_prospects as File);
    form.append("vk_prospects_file", migrationFiles.vk_prospects as File);
    return form;
  }

  async function readError(response: Response) {
    const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
    return payload?.detail || `Ошибка: ${response.status}`;
  }

  async function previewCampaign() {
    setError(null);
    setState("loading");
    try {
      const response = await fetch(`${API_BASE_URL}/api/inbox/legacy-tg-migration/preview`, {
        method: "POST",
        credentials: "include",
        body: buildFilesForm(),
      });
      if (!response.ok) throw new Error(await readError(response));
      setPreview((await response.json()) as MigrationPreview);
    } catch (caught) {
      setError(formatError(caught));
    } finally {
      setState("idle");
    }
  }

  useEffect(() => {
    let cancelled = false;
    async function loadLatestCampaign() {
      try {
        const response = await fetch(`${API_BASE_URL}/api/inbox/legacy-tg-migration`, {
          credentials: "include",
        });
        if (!response.ok) return;
        const campaigns = (await response.json()) as MigrationCampaign[];
        if (!cancelled) setCampaign(campaigns[0] || null);
      } catch {
        // A new campaign can still be prepared when status refresh is temporarily unavailable.
      }
    }
    void loadLatestCampaign();
    return () => {
      cancelled = true;
    };
  }, []);

  async function createCampaign() {
    setError(null);
    setState("loading");
    try {
      const form = buildFilesForm();
      form.append("name", "Миграция непокупателей TG + VK");
      const response = await fetch(`${API_BASE_URL}/api/inbox/legacy-tg-migration`, {
        method: "POST",
        credentials: "include",
        body: form,
      });
      if (!response.ok) throw new Error(await readError(response));
      setCampaign((await response.json()) as MigrationCampaign);
    } catch (caught) {
      setError(formatError(caught));
    } finally {
      setState("idle");
    }
  }

  async function updateCampaign(action: "prepare-test" | "prepare-full" | "refresh") {
    if (!campaign) return;
    setError(null);
    setState("loading");
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/inbox/legacy-tg-migration/${campaign.id}${action === "refresh" ? "" : `/${action}`}`,
        { method: action === "refresh" ? "GET" : "POST", credentials: "include" },
      );
      if (!response.ok) throw new Error(await readError(response));
      setCampaign((await response.json()) as MigrationCampaign);
    } catch (caught) {
      setError(formatError(caught));
    } finally {
      setState("idle");
    }
  }

  return (
    <>
      <header className="panel-header">
        <div>
          <p className="eyebrow">FunnelHub</p>
          <h1>Миграция TG + VK</h1>
          <ViewSwitch activeView={activeView} onSwitchView={onSwitchView} />
        </div>
        <div className="panel-actions">
          <span className="admin-name">{adminName || "Администратор"}</span>
          {campaign ? (
            <button className="icon-button" onClick={() => void updateCampaign("refresh")} type="button">
              <RefreshCw aria-hidden="true" size={18} />
            </button>
          ) : null}
          <button className="icon-button secondary" onClick={onLogout} type="button">
            <LogOut aria-hidden="true" size={18} />
          </button>
        </div>
      </header>
      <div className="workspace is-list-only">
        <section className="migration-hero">
          <div>
            <p className="migration-kicker">Новая схема сегментации</p>
            <h2>Непокупатели: два сценария коммуникации</h2>
            <p>Telegram получает персональную ссылку на новый бот. VK продолжает общение сразу в сообщениях той же группы, без ссылки. Покупатели исключены.</p>
          </div>
          <div className="migration-counter" aria-live="polite">
            <strong>{selectedFiles}/2</strong>
            <span>файла выбрано</span>
          </div>
        </section>

        <section className="migration-flow" aria-label="Логика миграции">
          <article className="migration-flow-card is-telegram">
            <MessageCircle aria-hidden="true" size={20} />
            <div><strong>Telegram</strong><span>Ссылка → новый бот → нужная ветка</span></div>
          </article>
          <article className="migration-flow-card is-vk">
            <UserRound aria-hidden="true" size={20} />
            <div><strong>ВКонтакте</strong><span>VK-ID → сообщения группы → нужная ветка</span></div>
          </article>
        </section>

        <section className="migration-upload-panel">
          <div className="migration-section-heading">
            <div><p className="migration-kicker">Шаг 1</p><h2>Загрузите два сегмента непокупателей</h2></div>
            <span>CSV или XLSX</span>
          </div>
          <div className="migration-file-grid">
            {migrationFileSlots.map((slot) => {
              const file = migrationFiles[slot.key];
              return (
                <label className={`migration-file-card is-${slot.channel}${file ? " is-ready" : ""}`} key={slot.key}>
                  <input accept=".csv,.xlsx" disabled={Boolean(campaign) || state === "loading"} onChange={(event) => selectMigrationFile(slot.key, event.target.files?.[0] || null)} type="file" />
                  <div className="migration-file-card-head">
                    <span className="migration-channel-badge">{slot.channel === "telegram" ? "TG" : "VK"}</span>
                    {file ? <Check aria-label="Файл выбран" size={18} /> : <Upload aria-hidden="true" size={18} />}
                  </div>
                  <strong>{slot.title}</strong>
                  <small>{slot.description}</small>
                  <span className="migration-file-name">{file ? file.name : "Выбрать файл"}</span>
                  <span className="migration-result">{slot.result}</span>
                </label>
              );
            })}
          </div>
          <div className="migration-actions">
            <button className="secondary-button" disabled={state === "loading" || Boolean(campaign)} onClick={() => void previewCampaign()} type="button">Проверить сегменты</button>
            <button className="send-button" disabled={state === "loading" || !preview || Boolean(campaign)} onClick={() => void createCampaign()} type="button">Создать черновик</button>
          </div>
        </section>

        {preview ? (
          <section className="migration-preview">
            <strong>Готово к созданию черновика: {preview.target_total} уникальных лидов</strong>
            <span>TG: {preview.telegram_total} · VK: {preview.vk_total} · приоритет VK у {preview.priority_vk} пересечений.</span>
          </section>
        ) : null}

        <section className="migration-next-step">
          <div className="migration-step-mark">2</div>
          <div>
            <h2>{campaign ? `Кампания: ${campaign.name}` : "Проверка и запуск кампании"}</h2>
            {campaign ? (
              <p>Статус: {campaign.status}. В кампании: TG: {campaign.telegram_prospects} непокупателей, VK: {campaign.vk_prospects} непокупателей. Запущено воронок: {campaign.activated_prospects}. Покупатели не включены.</p>
            ) : <p>Сначала проверьте состав. Дубли между TG и VK автоматически остаются только в VK; покупателей кампания не затрагивает.</p>}
          </div>
          {campaign ? (
            <div className="migration-campaign-actions">
              <button className="secondary-button" disabled={state === "loading" || campaign.status !== "draft"} onClick={() => void updateCampaign("prepare-test")} type="button">Тест: TG и VK</button>
              <button className="send-button" disabled={state === "loading" || campaign.status !== "testing_ready"} onClick={() => void updateCampaign("prepare-full")} type="button">Подготовить остальные</button>
              <small>Тест готов: {campaign.synced_test}/{campaign.test_total || 2}. Основная часть: {campaign.synced_full}/{Math.max(campaign.target_total - (campaign.test_total || 2), 0)}. Тест запускает одну VK-ветку; TG-ссылку затем отправляете из GetCourse вручную.</small>
            </div>
          ) : <button className="soft-button" disabled type="button">Сначала проверьте сегменты</button>}
        </section>
        {error ? <div className="toast" role="status">{error}</div> : null}
      </div>
    </>
  );
}

function MigrationProspectsWorkspace({
  adminName,
  activeView,
  onSwitchView,
  onLogout,
}: {
  adminName: string | null;
  activeView: AppView;
  onSwitchView: (view: AppView) => void;
  onLogout: () => void;
}) {
  const [list, setList] = useState<MigrationProspectList | null>(null);
  const [query, setQuery] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [state, setState] = useState<LoadState>("loading");
  const [error, setError] = useState<string | null>(null);

  const loadProspects = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const params = new URLSearchParams({ limit: "20", offset: String(offset) });
      if (appliedQuery) params.set("q", appliedQuery);
      const response = await fetch(
        `${API_BASE_URL}/api/inbox/legacy-tg-migration/recipients?${params.toString()}`,
        { credentials: "include" },
      );
      if (!response.ok) throw new Error(`Не удалось загрузить список: ${response.status}`);
      setList((await response.json()) as MigrationProspectList);
      setState("idle");
    } catch (caught) {
      setState("error");
      setError(formatError(caught));
    }
  }, [appliedQuery, offset]);

  useEffect(() => {
    void loadProspects();
  }, [loadProspects]);

  const prospects = list?.items ?? [];
  const total = list?.total ?? 0;
  const limit = list?.limit ?? 20;
  const currentPage = total === 0 ? 1 : Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));
  const first = total === 0 ? 0 : offset + 1;
  const last = Math.min(offset + prospects.length, total);

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setOffset(0);
    setAppliedQuery(query.trim());
  }

  return (
    <>
      <header className="database-header">
        <div>
          <p className="eyebrow">FunnelHub</p>
          <h1>Миграция: база непокупателей</h1>
          <ViewSwitch activeView={activeView} onSwitchView={onSwitchView} />
        </div>
        <div className="database-actions">
          <span className="admin-name">{adminName || "Администратор"}</span>
          <button className="soft-button" disabled={state === "loading"} onClick={() => void loadProspects()} type="button">
            <RefreshCw aria-hidden="true" size={17} />
            <span>Обновить</span>
          </button>
          <button className="icon-button secondary" onClick={onLogout} type="button">
            <LogOut aria-hidden="true" size={18} />
            <span className="sr-only">Выйти</span>
          </button>
        </div>
      </header>

      <section className="workspace is-list-only migration-prospect-workspace">
        <form className="database-search" onSubmit={submitSearch}>
          <Search aria-hidden="true" size={18} />
          <input
            aria-label="Поиск по миграции"
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Имя, email, телефон или GetCourse ID"
            value={query}
          />
          <button className="soft-button" type="submit">Найти</button>
        </form>

        <div className="migration-prospect-summary">
          <strong>{list ? `${first}-${last} из ${total} непокупателей` : "Загружаем список…"}</strong>
          <span>Пользователи сохранены в базе FunnelHub; здесь нет действий и статусов рассылки.</span>
        </div>

        <div className="database-pagination">
          <span>По 20 на странице</span>
          <div className="database-page-controls">
            <button
              className="soft-button"
              disabled={state === "loading" || offset === 0}
              onClick={() => setOffset(Math.max(0, offset - limit))}
              type="button"
            >
              Назад
            </button>
            <span>{currentPage} / {totalPages}</span>
            <button
              className="soft-button"
              disabled={state === "loading" || offset + limit >= total}
              onClick={() => setOffset(offset + limit)}
              type="button"
            >
              Вперёд
            </button>
          </div>
        </div>

        <div className="lead-table-wrap">
          <table className="lead-table">
            <thead>
              <tr>
                <th>Лид</th>
                <th>Контакт</th>
                <th>Канал миграции</th>
                <th>VK-ID</th>
              </tr>
            </thead>
            <tbody>
              {state === "loading" ? (
                <tr><td colSpan={4}>Загружаем список…</td></tr>
              ) : null}
              {state !== "loading" && prospects.length === 0 ? (
                <tr><td colSpan={4}>Черновик миграции пока не создан.</td></tr>
              ) : null}
              {prospects.map((prospect) => (
                <tr key={prospect.lead_id}>
                  <td>
                    <strong>{prospect.name || "Без имени"}</strong>
                    <span>{prospect.getcourse_user_id ? `GC ${prospect.getcourse_user_id}` : "GC-ID нет"}</span>
                  </td>
                  <td>
                    <span>{prospect.email || "email нет"}</span>
                    <span>{prospect.phone || "телефон нет"}</span>
                  </td>
                  <td><span>{prospect.channel === "telegram" ? "Telegram" : "ВКонтакте"}</span></td>
                  <td><span>{prospect.vk_id || "-"}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {error ? <div className="toast" role="status">{error}</div> : null}
      </section>
    </>
  );
}

function DatabaseWorkspace({
  adminName,
  databaseDetailState,
  databaseImportState,
  databaseImportSummary,
  databaseList,
  databasePageSize,
  databaseQuery,
  databaseSegment,
  databaseState,
  onChangePage,
  onChangePageSize,
  onExport,
  onImport,
  onOpenHistory,
  onLogout,
  onQueryChange,
  onSegmentChange,
  onRefresh,
  onSaveLeadVkId,
  onUpdateLeadQualityStatus,
  onOpenLeadInInbox,
  onSearch,
  onSelectLead,
  onSwitchView,
  selectedLeadDetail,
  selectedLeadId,
  updatingQualityLeadIds,
  onDeleteLead,
}: {
  adminName: string | null;
  databaseDetailState: LoadState;
  databaseImportState: LoadState;
  databaseImportSummary: DatabaseImportSummary | null;
  databaseList: DatabaseLeadList | null;
  databasePageSize: DatabasePageSize;
  databaseQuery: string;
  databaseSegment: DatabaseSegment;
  databaseState: LoadState;
  onChangePage: (offset: number) => void;
  onChangePageSize: (size: DatabasePageSize) => void;
  onExport: () => void;
  onImport: (event: ChangeEvent<HTMLInputElement>) => void;
  onOpenHistory: () => void;
  onLogout: () => void;
  onQueryChange: (query: string) => void;
  onSegmentChange: (segment: DatabaseSegment) => void;
  onRefresh: () => void;
  onSaveLeadVkId: (leadId: string, vkId: string) => Promise<void>;
  onUpdateLeadQualityStatus: (leadId: string, status: LeadQualityStatus | null) => void;
  onOpenLeadInInbox: (leadId: string) => void;
  onSearch: (event: FormEvent<HTMLFormElement>) => void;
  onSelectLead: (leadId: string) => void;
  onSwitchView: (view: AppView) => void;
  selectedLeadDetail: DatabaseLeadDetail | null;
  selectedLeadId: string | null;
  updatingQualityLeadIds: Record<string, boolean>;
  onDeleteLead: (leadId: string) => Promise<void>;
}) {
  const leads = databaseList?.items ?? [];
  const pageOffset = databaseList?.offset ?? 0;
  const pageLimit = databaseList?.limit ?? databasePageSize;
  const totalLeads = databaseList?.total ?? 0;
  const currentPage = totalLeads === 0 ? 1 : Math.floor(pageOffset / pageLimit) + 1;
  const totalPages = Math.max(1, Math.ceil(totalLeads / pageLimit));
  const firstLeadNumber = totalLeads === 0 ? 0 : pageOffset + 1;
  const lastLeadNumber = Math.min(pageOffset + leads.length, totalLeads);
  const hasPreviousPage = pageOffset > 0;
  const hasNextPage = pageOffset + pageLimit < totalLeads;
  const paginationDisabled = databaseState === "loading";
  return (
    <>
      <header className="database-header">
        <div>
          <p className="eyebrow">FunnelHub</p>
          <h1>База</h1>
          <ViewSwitch activeView="database" onSwitchView={onSwitchView} />
        </div>
        <div className="database-actions">
          <button className="soft-button" onClick={() => onRefresh()} type="button">
            <RefreshCw aria-hidden="true" size={17} />
            <span>Обновить</span>
          </button>
          <button className="soft-button" onClick={onExport} type="button">
            <Download aria-hidden="true" size={17} />
            <span>Выгрузить XLSX</span>
          </button>
          <button className="soft-button" onClick={onOpenHistory} type="button">
            <Clock aria-hidden="true" size={17} />
            <span>История импортов</span>
          </button>
          <label className="soft-button file-button">
            <Upload aria-hidden="true" size={17} />
            <span>Импорт CSV/XLSX</span>
            <input accept=".csv,text/csv,.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={onImport} type="file" />
          </label>
          <button className="icon-button secondary" onClick={onLogout} type="button">
            <LogOut aria-hidden="true" size={18} />
            <span className="sr-only">Выйти{adminName ? `, ${adminName}` : ""}</span>
          </button>
        </div>
      </header>

      <section className="database-grid">
        <div className="database-list-panel">
          <nav className="view-switch database-source-tabs" aria-label="Разделы базы">
            {databaseSegments.map((segment) => (
              <button
                className={databaseSegment === segment.value ? "view-tab is-active" : "view-tab"}
                key={segment.value}
                onClick={() => onSegmentChange(segment.value)}
                type="button"
              >
                {segment.label}
              </button>
            ))}
          </nav>
          <form className="database-search" onSubmit={onSearch}>
            <Search aria-hidden="true" size={18} />
            <input
              aria-label="Поиск по базе"
              onChange={(event) => onQueryChange(event.target.value)}
              placeholder="Имя, email, телефон, Telegram, VK"
              value={databaseQuery}
            />
            <button className="soft-button" type="submit">
              Найти
            </button>
          </form>

          <div className="database-summary">
            <span>
              {databaseList
                ? `${firstLeadNumber}-${lastLeadNumber} из ${totalLeads} лидов`
                : "База лидов"}
            </span>
            {databaseImportSummary ? (
              <span>
                Импорт: {databaseImportSummary.processed_rows} ок,{" "}
                {databaseImportSummary.failed_rows} ошибок
              </span>
            ) : null}
          </div>

          <div className="database-pagination">
            <label>
              <span>На странице</span>
              <select
                onChange={(event) =>
                  onChangePageSize(Number(event.target.value) as DatabasePageSize)
                }
                value={databasePageSize}
              >
                <option value={20}>20</option>
                <option value={50}>50</option>
              </select>
            </label>
            <div className="database-page-controls">
              <button
                className="soft-button"
                disabled={!hasPreviousPage || paginationDisabled}
                onClick={() => onChangePage(Math.max(0, pageOffset - pageLimit))}
                type="button"
              >
                Назад
              </button>
              <span>
                {currentPage} / {totalPages}
              </span>
              <button
                className="soft-button"
                disabled={!hasNextPage || paginationDisabled}
                onClick={() => onChangePage(pageOffset + pageLimit)}
                type="button"
              >
                Вперёд
              </button>
            </div>
          </div>

          <div className="lead-table-wrap">
            <table className="lead-table">
              <thead>
                <tr>
                  <th>Лид</th>
                  <th>Контакт</th>
                  <th>Канал</th>
                  <th>Активность</th>
                  <th>Таргет / Спам</th>
                </tr>
              </thead>
              <tbody>
                {databaseState === "loading" ? (
                  <tr>
                    <td colSpan={5}>Загружаем базу...</td>
                  </tr>
                ) : null}
                {databaseState !== "loading" && leads.length === 0 ? (
                  <tr>
                    <td colSpan={5}>Нет лидов по этому поиску.</td>
                  </tr>
                ) : null}
                {leads.map((lead) => (
                  <tr
                    className={lead.id === selectedLeadId ? "is-selected" : ""}
                    key={lead.id}
                    onClick={() => onSelectLead(lead.id)}
                  >
                    <td>
                      <strong>{lead.name ?? "Без имени"}</strong>
                      <span>{lead.getcourse_user_id ? `GC ${lead.getcourse_user_id}` : lead.status}</span>
                      {lead.article_title ? (
                        <span className="lead-article-badge" title={lead.article_title}>
                          📄 {lead.article_title}
                        </span>
                      ) : null}
                    </td>
                    <td>
                      <span>{lead.email ?? "email нет"}</span>
                      <span>{lead.phone ?? "телефон нет"}</span>
                    </td>
                    <td>
                      {leadMessengerLabels(lead).length > 0 ? (
                        leadMessengerLabels(lead).map((label) => <span key={label}>{label}</span>)
                      ) : (
                        <span>нет подписок</span>
                      )}
                    </td>
                    <td>
                      <span>{lead.conversations_count} диалогов</span>
                      <span>{lead.messages_count} сообщений</span>
                    </td>
                    <td onClick={(event) => event.stopPropagation()}>
                      <LeadQualitySelect
                        disabled={Boolean(updatingQualityLeadIds[lead.id])}
                        onChange={(status) => onUpdateLeadQualityStatus(lead.id, status)}
                        value={lead.quality_status ?? null}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <aside className="database-detail-panel">
          {databaseDetailState === "loading" ? (
            <div className="detail-empty">Загружаем карточку...</div>
          ) : selectedLeadDetail ? (
            <LeadDatabaseDetail
              databaseSegment={databaseSegment}
              detail={selectedLeadDetail}
              isUpdatingQuality={Boolean(updatingQualityLeadIds[selectedLeadDetail.lead.id])}
              onSaveVkId={onSaveLeadVkId}
              onUpdateQualityStatus={(status) =>
                onUpdateLeadQualityStatus(selectedLeadDetail.lead.id, status)
              }
              onDeleteLead={onDeleteLead}
              onOpenInbox={onOpenLeadInInbox}
            />
          ) : (
            <div className="detail-empty">
              <DatabaseIcon aria-hidden="true" size={34} />
              <h2>Выберите лида</h2>
              <p>Карточка покажет контакты, каналы, состояние воронки и последние сообщения.</p>
            </div>
          )}
        </aside>
      </section>
    </>
  );
}

function LeadQualitySelect({
  value,
  disabled,
  onChange,
}: {
  value: LeadQualityStatus | null;
  disabled?: boolean;
  onChange: (status: LeadQualityStatus | null) => void;
}) {
  const toneClass =
    value === "target" ? "is-target" : value === "spam" ? "is-spam" : "is-empty";
  return (
    <select
      aria-label="Статус лида Таргет или Спам"
      className={`quality-select ${toneClass}`}
      disabled={disabled}
      onChange={(event) => {
        const nextValue = event.target.value;
        onChange(nextValue === "target" || nextValue === "spam" ? nextValue : null);
      }}
      onClick={(event) => event.stopPropagation()}
      value={value ?? ""}
    >
      <option value="">—</option>
      <option value="target">Таргет</option>
      <option value="spam">Спам</option>
    </select>
  );
}

function LeadDatabaseDetail({
  databaseSegment,
  detail,
  isUpdatingQuality,
  onSaveVkId,
  onUpdateQualityStatus,
  onDeleteLead,
  onOpenInbox,
}: {
  databaseSegment: DatabaseSegment;
  detail: DatabaseLeadDetail;
  isUpdatingQuality: boolean;
  onSaveVkId: (leadId: string, vkId: string) => Promise<void>;
  onUpdateQualityStatus: (status: LeadQualityStatus | null) => void;
  onDeleteLead: (leadId: string) => Promise<void>;
  onOpenInbox: (leadId: string) => void;
}) {
  const [copiedLink, setCopiedLink] = useState<string | null>(null);
  const [vkIdDraft, setVkIdDraft] = useState(existingVkId(detail));
  const [vkIdState, setVkIdState] = useState<LoadState>("idle");
  const [vkIdMessage, setVkIdMessage] = useState<string | null>(null);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    setVkIdDraft(existingVkId(detail));
    setVkIdState("idle");
    setVkIdMessage(null);
    setShowDeleteConfirm(false);
    setIsDeleting(false);
  }, [detail.lead.id, detail.external_ids]);

  async function copyBotLink(url: string) {
    await navigator.clipboard.writeText(url);
    setCopiedLink(url);
  }

  async function submitVkId(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleanVkId = vkIdDraft.trim();
    if (!cleanVkId) {
      setVkIdState("error");
      setVkIdMessage("Введите VK-ID");
      return;
    }
    setVkIdState("loading");
    setVkIdMessage(null);
    try {
      await onSaveVkId(detail.lead.id, cleanVkId);
      setVkIdState("idle");
      setVkIdMessage("VK-ID сохранен");
    } catch (caught) {
      setVkIdState("error");
      setVkIdMessage(formatError(caught));
    }
  }

  return (
    <div className="lead-detail">
      <div className="lead-detail-head">
        <div className="lead-detail-identity">
          <h2>{detail.lead.name ?? "Без имени"}</h2>
          {detail.lead.source ? (
            <p>{detail.lead.source === "blog" ? "Блог Айсу Кам" : detail.lead.source}</p>
          ) : null}
        </div>
        {detail.lead.article_title || detail.lead.article_url ? (
          <div className="lead-blog-article-card">
            <span className="lead-blog-article-label">Статья обращения:</span>
            {detail.lead.article_url ? (
              <a
                href={detail.lead.article_url.startsWith("http") ? detail.lead.article_url : `https://aisukam.ru${detail.lead.article_url}`}
                target="_blank"
                rel="noreferrer"
                className="lead-blog-article-link"
              >
                <span>{detail.lead.article_title || detail.lead.article_url}</span>
                <ExternalLink size={14} aria-hidden="true" />
              </a>
            ) : (
              <span className="lead-blog-article-title">{detail.lead.article_title}</span>
            )}
          </div>
        ) : null}
        <div className="lead-detail-actions">
          <LeadQualitySelect
            disabled={isUpdatingQuality}
            onChange={onUpdateQualityStatus}
            value={detail.lead.quality_status ?? null}
          />
          <button className="soft-button" onClick={() => onOpenInbox(detail.lead.id)} type="button">
            <MessageCircle aria-hidden="true" size={16} />
            <span>Написать в Inbox</span>
          </button>
          <button
            type="button"
            className="soft-button"
            style={{ color: "#d94242", boxShadow: "inset 0 0 0 1px #d94242" }}
            onClick={() => setShowDeleteConfirm(true)}
          >
            <span>Удалить лида</span>
          </button>
        </div>
      </div>

      <div className="detail-stats">
        <div>
          <span>Диалоги</span>
          <strong>{detail.lead.conversations_count}</strong>
        </div>
        <div>
          <span>Сообщения</span>
          <strong>{detail.lead.messages_count}</strong>
        </div>
      </div>

      {(() => {
        const quiz = getLeadQuiz(detail);
        if (databaseSegment !== "main" || (detail.lead.source === "blog" && !quiz)) {
          return null;
        }
        return (
          <DetailSection
            count={quiz ? (quiz.is_completed ? 4 : 1) : 0}
            defaultOpen
            title="Анкета консультации"
          >
            {!quiz ? (
              <p style={{ color: "#8a7561", fontStyle: "italic", margin: "4px 0" }}>
                Анкета не заполнялась (регистрация без анкеты или старый лид).
              </p>
            ) : (
              <div className="quiz-detail-content">
                <div
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "8px",
                    padding: "6px 14px",
                    borderRadius: "20px",
                    fontSize: "13px",
                    fontWeight: 600,
                    marginBottom: "14px",
                    background: quiz.is_completed ? "rgba(46, 133, 64, 0.12)" : "rgba(108, 117, 125, 0.12)",
                    color: quiz.is_completed ? "#1e7e34" : "#5a6268",
                    border: `1px solid ${quiz.is_completed ? "rgba(46, 133, 64, 0.3)" : "rgba(108, 117, 125, 0.25)"}`,
                  }}
                >
                  <span
                    style={{
                      display: "inline-block",
                      width: "8px",
                      height: "8px",
                      borderRadius: "50%",
                      background: quiz.is_completed ? "#28a745" : "#6c757d",
                    }}
                  />
                  {quiz.is_completed
                    ? "Анкета заполнена — целевой лид (звонить)"
                    : "Анкета не заполнена (только контакты — не звонить)"}
                </div>

                <KeyValueLine
                  label="1. Удобный мессенджер"
                  value={quiz.messenger || (quiz.is_completed ? "Не указан" : "—")}
                />
                <KeyValueLine
                  label="2. Знакомство с Айсу Кам"
                  value={quiz.known || (quiz.is_completed ? "Не указано" : "—")}
                />
                <KeyValueLine
                  label="3. Конкретная цель"
                  value={quiz.goal || (quiz.is_completed ? "Не указано" : "—")}
                />
                <KeyValueLine
                  label="4. Желание обучаться тонкому плану"
                  value={quiz.training || (quiz.is_completed ? "Не указано" : "—")}
                />
              </div>
            )}
          </DetailSection>
        );
      })()}

      <DetailSection count={detail.bot_links.length} title="Ссылки на ботов">
        <form className="vk-id-form" onSubmit={(event) => void submitVkId(event)}>
          <label htmlFor={`vk-id-${detail.lead.id}`}>VK-ID</label>
          <div>
            <input
              id={`vk-id-${detail.lead.id}`}
              inputMode="numeric"
              onChange={(event) => setVkIdDraft(event.target.value)}
              placeholder="Например 123456789"
              value={vkIdDraft}
            />
            <button className="soft-button" disabled={vkIdState === "loading"} type="submit">
              <Save aria-hidden="true" size={16} />
              <span>{vkIdState === "loading" ? "Сохраняем" : "Сохранить"}</span>
            </button>
          </div>
          {vkIdMessage ? (
            <small className={vkIdState === "error" ? "form-message is-error" : "form-message"}>
              {vkIdMessage}
            </small>
          ) : null}
        </form>
        {detail.bot_links.length === 0 ? (
          <p>Ссылки недоступны: проверьте настройки Telegram/VK ботов.</p>
        ) : null}
        <div className="bot-link-list">
          {detail.bot_links.map((link) => (
            <div className="bot-link-card" key={link.channel}>
              <div>
                <strong>{link.label}</strong>
                <span>{link.url}</span>
                {link.expires_at ? <small>Токен до {formatDetailValue(link.expires_at)}</small> : null}
              </div>
              <div className="bot-link-actions">
                <button
                  className="icon-button secondary"
                  onClick={() => void copyBotLink(link.url)}
                  title={`Скопировать ссылку ${link.label}`}
                  type="button"
                >
                  {copiedLink === link.url ? (
                    <Check aria-hidden="true" size={16} />
                  ) : (
                    <Copy aria-hidden="true" size={16} />
                  )}
                  <span className="sr-only">
                    {copiedLink === link.url ? "Скопировано" : `Скопировать ${link.label}`}
                  </span>
                </button>
                <a
                  className="icon-button secondary"
                  href={link.url}
                  rel="noreferrer"
                  target="_blank"
                  title={`Открыть ${link.label}`}
                >
                  <ExternalLink aria-hidden="true" size={16} />
                  <span className="sr-only">Открыть {link.label}</span>
                </a>
              </div>
            </div>
          ))}
        </div>
      </DetailSection>

      <DetailSection count={detail.profile_fields.length} title="Профиль GetCourse">
        <KeyValueRows items={detail.profile_fields} />
      </DetailSection>

      <DetailSection count={detail.contacts.length} title="Контакты">
        {detail.contacts.length === 0 ? <p>Контактов нет.</p> : null}
        {detail.contacts.map((contact, index) => (
          <KeyValueLine
            key={`${String(contact.type)}-${index}`}
            label={humanContactType(String(contact.type))}
            value={contact.value}
          />
        ))}
      </DetailSection>

      <DetailSection count={detail.identities.length} title="Мессенджеры">
        {detail.identities.length === 0 ? <p>Мессенджеры не привязаны.</p> : null}
        {detail.identities.map((identity, index) => (
          <KeyValueLine
            key={`${String(identity.channel)}-${index}`}
            label={channelLabels[String(identity.channel)] ?? String(identity.channel)}
            value={`${String(identity.username || identity.display_name || identity.external_user_id)} · ${
              identity.is_subscribed ? "активен" : "отписан"
            }`}
          />
        ))}
      </DetailSection>

      <DetailSection count={detail.external_ids.length} title="Внешние ID">
        {detail.external_ids.length === 0 ? <p>Внешних ID нет.</p> : null}
        {detail.external_ids.map((item, index) => (
          <KeyValueLine
            key={`${String(item.provider)}-${index}`}
            label={humanExternalProvider(String(item.provider))}
            value={item.external_id}
          />
        ))}
      </DetailSection>

      <DetailSection count={detail.utm_snapshots.length} title="Источник и UTM">
        {detail.utm_snapshots.length === 0 ? <p>UTM-данных нет.</p> : null}
        {detail.utm_snapshots.map((snapshot, index) => (
          <div className="nested-detail" key={`${String(snapshot.source_kind)}-${index}`}>
            <h4>{humanSourceKind(String(snapshot.source_kind))}</h4>
            <KeyValueRows
              items={[
                { label: "utm_source", value: snapshot.utm_source },
                { label: "utm_medium", value: snapshot.utm_medium },
                { label: "utm_campaign", value: snapshot.utm_campaign },
                {
                  label: "Поисковый запрос / Ключевое слово",
                  value:
                    snapshot.search_query ||
                    (snapshot.utm_term && String(snapshot.utm_term).trim().startsWith("-")
                      ? "Автотаргетинг"
                      : snapshot.utm_term),
                },
                { label: "utm_content", value: snapshot.utm_content },
                { label: "utm_group", value: snapshot.utm_group },
                { label: "Yandex Direct Click ID", value: snapshot.yclid },
                { label: "Yandex Metrika ClientID", value: snapshot.metrika_client_id },
                { label: "Yandex Metrika Visit ID", value: snapshot.metrika_visit_id },
                { label: "ID устройства (Железо)", value: snapshot.device_fingerprint },
              ].filter((item) => item.value !== null && item.value !== undefined)}
            />
          </div>
        ))}
      </DetailSection>

      <DetailSection count={detail.custom_fields.length} title="Дополнительные поля">
        {detail.custom_fields.length === 0 ? <p>Дополнительных полей нет.</p> : null}
        <div className="field-chip-list">
          {detail.custom_fields.map((field) => (
            <span className="field-chip" key={String(field.key)}>
              <strong>{String(field.label || field.key)}</strong>
              <span>{formatDetailValue(fieldValue(field))}</span>
            </span>
          ))}
        </div>
      </DetailSection>

      <DetailSection count={detail.consents.length} title="Согласия">
        {detail.consents.length === 0 ? <p>Согласий нет.</p> : null}
        {detail.consents.map((consent) => (
          <KeyValueLine
            key={String(consent.type)}
            label={humanConsentType(String(consent.type))}
            value={consent.is_granted ? "Да" : "Нет"}
          />
        ))}
      </DetailSection>

      <DetailSection count={detail.email_subscriptions.length} title="Рассылки">
        {detail.email_subscriptions.length === 0 ? <p>Подписок на рассылки нет.</p> : null}
        {detail.email_subscriptions.map((subscription, index) => (
          <KeyValueLine
            key={`${String(subscription.email)}-${index}`}
            label={String(subscription.email)}
            value={humanSubscriptionStatus(String(subscription.status))}
          />
        ))}
      </DetailSection>

      <DetailSection count={detail.funnel_states.length} title="Воронка">
        {detail.funnel_states.length === 0 ? <p>Нет активных состояний.</p> : null}
        <div className="funnel-state-list">
          {detail.funnel_states.map((state, index) => (
            <div className="funnel-state-card" key={`${String(state.funnel_key)}-${String(state.channel)}-${index}`}>
              <div>
                <strong>
                  {String(state.channel) !== "unknown" ? `${channelLabels[String(state.channel)] ?? String(state.channel)}: ` : ""}
                  {humanFunnelKey(String(state.funnel_key))}
                </strong>
                <span>{humanFunnelStep(String(state.current_step_key || state.funnel_key))}</span>
              </div>
              <small>{humanFunnelStatus(String(state.status))}</small>
            </div>
          ))}
        </div>
      </DetailSection>

      <DetailSection count={detail.recent_messages.length} title="Последние сообщения">
        {detail.recent_messages.length === 0 ? <p>Сообщений нет.</p> : null}
        {detail.recent_messages.map((message) => (
          <KeyValueLine
            key={String(message.id)}
            label={`${channelLabels[String(message.channel)] ?? String(message.channel)} · ${String(
              humanMessageDirection(String(message.direction))
            )}`}
            value={message.body || "без текста"}
          />
        ))}
      </DetailSection>

      <DetailSection title="GetCourse">
        <pre>{JSON.stringify(detail.raw_getcourse_data, null, 2)}</pre>
      </DetailSection>

      {showDeleteConfirm && (
        <div className="modal-overlay">
          <div className="modal-content">
            <h3>Удалить лида?</h3>
            <p>Вы уверены? Это действие необратимо и удалит все диалоги и историю воронки для этого лида.</p>
            <div className="modal-actions">
              <button className="soft-button" onClick={() => setShowDeleteConfirm(false)} disabled={isDeleting}>Отмена</button>
              <button 
                className="soft-button" 
                style={{ backgroundColor: "#d94242", color: "white", border: "none" }} 
                onClick={async () => {
                  setIsDeleting(true);
                  try {
                    await onDeleteLead(detail.lead.id);
                  } finally {
                    setIsDeleting(false);
                    setShowDeleteConfirm(false);
                  }
                }}
                disabled={isDeleting}
              >
                {isDeleting ? "Удаление..." : "Удалить безвозвратно"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function DetailSection({
  children,
  count,
  defaultOpen = false,
  title,
}: {
  children: ReactNode;
  count?: number;
  defaultOpen?: boolean;
  title: string;
}) {
  return (
    <details className="detail-section" open={defaultOpen}>
      <summary>
        <span>
          {title}
          {typeof count === "number" ? <small>{count}</small> : null}
        </span>
        <ChevronDown aria-hidden="true" size={16} />
      </summary>
      <div className="detail-section-body">{children}</div>
    </details>
  );
}

function KeyValueRows({ items }: { items: Array<Record<string, unknown>> }) {
  if (items.length === 0) {
    return <p>Данных нет.</p>;
  }
  return (
    <div className="key-value-list">
      {items.map((item, index) => (
        <KeyValueLine
          key={`${String(item.key || item.label)}-${index}`}
          label={String(item.label || item.key)}
          value={item.value}
        />
      ))}
    </div>
  );
}

function KeyValueLine({ label, value }: { label: string; value: unknown }) {
  return (
    <p className="key-value-line">
      <strong>{label}</strong>
      <span>{formatDetailValue(value)}</span>
    </p>
  );
}

function LoginScreen({ onLogin }: { onLogin: (username: string, password: string) => Promise<void> }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [state, setState] = useState<LoadState>("idle");
  const [message, setMessage] = useState<string | null>(null);

  async function submitLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setState("loading");
    setMessage(null);
    try {
      await onLogin(username.trim(), password);
      setState("idle");
    } catch (caught) {
      setState("error");
      setMessage(formatError(caught));
    }
  }

  return (
    <main className="login-shell">
      <section className="login-card" aria-labelledby="login-title">
        <div className="login-mark" aria-hidden="true">
          <LockKeyhole size={28} />
        </div>
        <p className="eyebrow">FunnelHub</p>
        <h1 id="login-title">Вход в Inbox</h1>
        <p className="login-copy">Закрытая рабочая панель Айсу для входящих сообщений.</p>
        <form className="login-form" onSubmit={(event) => void submitLogin(event)}>
          <label htmlFor="username">Логин</label>
          <input
            id="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
          <label htmlFor="password">Пароль</label>
          <input
            id="password"
            autoComplete="current-password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          <button
            className="login-button"
            disabled={state === "loading" || !username.trim() || !password}
            type="submit"
          >
            <LockKeyhole aria-hidden="true" size={18} />
            <span>{state === "loading" ? "Входим" : "Войти"}</span>
          </button>
        </form>
        {message ? (
          <p className="login-error" role="status">
            {message}
          </p>
        ) : null}
      </section>
    </main>
  );
}

function StatusPill({ status }: { status: ConversationStatus }) {
  return <span className={`status-pill status-${status}`}>{statusLabels[status]}</span>;
}

function ConversationSkeleton() {
  return (
    <>
      <div className="skeleton-row" />
      <div className="skeleton-row" />
      <div className="skeleton-row" />
    </>
  );
}

function MessageSkeleton() {
  return (
    <>
      <div className="skeleton-message" />
      <div className="skeleton-message is-short" />
    </>
  );
}

function EmptyList() {
  return (
    <div className="empty-list">
      <Clock aria-hidden="true" size={26} />
      <p>Нет диалогов в этом фильтре.</p>
    </div>
  );
}

function displayName(conversation: Conversation) {
  return (
    conversation.lead_name ||
    conversation.identity_display_name ||
    conversation.identity_username ||
    "Без имени"
  );
}

function leadMessengerLabels(lead: DatabaseLead) {
  return [
    lead.has_telegram || lead.telegram ? "TG" : null,
    lead.has_vk || lead.vk ? "VK" : null,
  ].filter((label): label is string => label !== null);
}

function existingVkId(detail: DatabaseLeadDetail) {
  const externalId = detail.external_ids.find(
    (item) => item.provider === "getcourse_vk_id" && typeof item.external_id === "string"
  );
  return typeof externalId?.external_id === "string" ? externalId.external_id : "";
}

function formatRelativeDate(value: string | null) {
  if (!value) {
    return "";
  }
  return new Intl.DateTimeFormat("ru-RU", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatTime(value: string) {
  return new Intl.DateTimeFormat("ru-RU", {
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatDetailValue(value: unknown) {
  if (value === null || value === undefined || value === "") {
    return "не указано";
  }
  if (typeof value === "boolean") {
    return value ? "Да" : "Нет";
  }
  if (typeof value === "string" && looksLikeDate(value)) {
    return new Intl.DateTimeFormat("ru-RU", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(value));
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

function toDatetimeLocalValue(value: string) {
  const date = new Date(value);
  const offsetMs = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offsetMs).toISOString().slice(0, 16);
}

function fieldValue(field: Record<string, unknown>) {
  if (field.normalized_bool === true) {
    return "Да";
  }
  if (field.normalized_bool === false) {
    return "Нет";
  }
  return field.value;
}

function humanConsentType(value: string) {
  const labels: Record<string, string> = {
    personal_data: "Обработка персональных данных",
    privacy_policy: "Политика конфиденциальности",
    offer_agreement: "Договор оферты",
    email_marketing: "Email-рассылки",
    messenger_marketing: "Рассылки в мессенджерах",
  };
  return labels[value] ?? value;
}

function humanSourceKind(value: string) {
  const labels: Record<string, string> = {
    getcourse_system: "GetCourse system UTM",
    form: "Источник пользователя",
    import: "Импорт",
    manual: "Ручные данные",
  };
  return labels[value] ?? value;
}

function humanContactType(value: string) {
  const labels: Record<string, string> = {
    email: "Email",
    phone: "Телефон",
  };
  return labels[value] ?? value;
}

function humanExternalProvider(value: string) {
  const labels: Record<string, string> = {
    getcourse: "GetCourse ID",
    getcourse_vk_id: "VK-ID из GetCourse",
  };
  return labels[value] ?? value;
}

function humanSubscriptionStatus(value: string) {
  const labels: Record<string, string> = {
    subscribed: "Подписан",
    unsubscribed: "Отписан",
    bounced: "Недоставляется",
    complained: "Жалоба",
  };
  return labels[value] ?? value;
}

function humanFunnelKey(value: string) {
  const labels: Record<string, string> = {
    aisu_email_sequence: "Email-рассылка",
    aisu_consultation: "Бот-воронка",
  };
  return labels[value] ?? value;
}

function humanFunnelStatus(value: string) {
  const labels: Record<string, string> = {
    active: "Активна",
    completed: "Завершена",
    paused: "Пауза",
    failed: "Ошибка",
  };
  return labels[value] ?? value;
}

function humanFunnelStep(value: string) {
  const labels: Record<string, string> = {
    day_01_intro: "День 1: первое письмо",
    day_01_video_steps: "День 1: видео-шаги",
    day_01_meditation: "День 1: медитация",
    step_03_video: "Видео 3",
    welcome: "Приветствие",
    question_topic: "Вопрос о теме",
    question_experience: "Вопрос об опыте",
    first_video: "Первое видео",
  };
  if (labels[value]) {
    return labels[value];
  }

  const dayMatch = value.match(/^day_(\d{2})(?:_part_(\d+))?$/);
  if (dayMatch) {
    const day = Number(dayMatch[1]);
    return dayMatch[2] ? `День ${day}, часть ${dayMatch[2]}` : `День ${day}`;
  }
  return value;
}

function humanMessageDirection(value: string) {
  const labels: Record<string, string> = {
    inbound: "входящее",
    outbound: "исходящее",
  };
  return labels[value] ?? value;
}

function looksLikeDate(value: string) {
  return /^\d{4}-\d{2}-\d{2}/.test(value) && !Number.isNaN(new Date(value).getTime());
}

function formatError(caught: unknown) {
  if (caught instanceof Error) {
    return caught.message;
  }
  return "Не удалось выполнить действие.";
}

function ImportManagerModal({
  file,
  onClose,
  onSuccess,
}: {
  file: File;
  onClose: () => void;
  onSuccess: (summary: DatabaseImportSummary) => void;
}) {
  const [step, setStep] = useState<"preview" | "mapping" | "importing">("preview");
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  const TARGET_FIELDS = [
    { value: "", label: "-- Пропустить --" },
    { value: "gc_user_id", label: "GetCourse ID" },
    { value: "name", label: "ФИО" },
    { value: "first_name", label: "Имя" },
    { value: "last_name", label: "Фамилия" },
    { value: "email", label: "Email" },
    { value: "phone", label: "Телефон" },
    { value: "city", label: "Город" },
    { value: "country", label: "Страна" },
    { value: "source", label: "Источник" },
    { value: "registration_type", label: "Тип регистрации" },
    { value: "created", label: "Создан в GC" },
    { value: "last_activity", label: "Последняя активность в GC" },
    { value: "utm_source", label: "UTM Source" },
    { value: "utm_medium", label: "UTM Medium" },
    { value: "utm_campaign", label: "UTM Campaign" },
    { value: "search_query", label: "Поисковый запрос / Ключевое слово" },
    { value: "utm_content", label: "UTM Content" },
    { value: "utm_group", label: "UTM Group" },
    { value: "yclid", label: "Yandex Direct Click ID" },
    { value: "metrika_client_id", label: "Yandex Metrika ClientID" },
    { value: "metrika_visit_id", label: "Yandex Metrika Visit ID" },
    { value: "vk_id", label: "VK-ID" },
    { value: "getcourse_groups", label: "Группы GetCourse" },
  ];

  useEffect(() => {
    async function loadPreview() {
      try {
        const formData = new FormData();
        formData.append("file", file);
        const response = await fetch(`${API_BASE_URL}/api/inbox/database/leads/import/preview`, {
          method: "POST",
          credentials: "include",
          body: formData,
        });
        if (!response.ok) {
          const text = await response.text();
          throw new Error(text || "Ошибка предпросмотра");
        }
        const data = (await response.json()) as ImportPreview;
        setPreview(data);
        
        // Initialize mapping
        const initMap: Record<string, string> = {};
        for (const header of data.headers) {
            initMap[header] = data.suggested_mapping[header] || `custom_${header}`;
        }
        setMapping(initMap);
        setStep("mapping");
      } catch (err) {
        setError(formatError(err));
      }
    }
    void loadPreview();
  }, [file]);

  async function handleImport() {
    setStep("importing");
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      // Only include fields that are actually mapped to something
      const cleanMapping = Object.fromEntries(
          Object.entries(mapping).filter(([_, v]) => v !== "")
      );
      formData.append("mapping", JSON.stringify(cleanMapping));

      const response = await fetch(`${API_BASE_URL}/api/inbox/database/leads/import`, {
        method: "POST",
        credentials: "include",
        body: formData,
      });
      if (!response.ok) {
        const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(payload?.detail || `Ошибка импорта: ${response.status}`);
      }
      const summary = (await response.json()) as DatabaseImportSummary;
      onSuccess(summary);
    } catch (err) {
      setError(formatError(err));
      setStep("mapping"); // back to mapping to allow retry
    }
  }

  return (
    <div className="modal-overlay">
      <div className="modal-content" style={{ maxWidth: "800px", width: "90%" }}>
        <h3>Импорт файла: {file.name}</h3>
        
        {step === "preview" ? (
          <p>Загрузка предпросмотра...</p>
        ) : null}

        {step === "mapping" && preview ? (
          <div className="import-mapping">
            <p>Настройте соответствие колонок из файла к полям базы.</p>
            <div className="table-responsive" style={{ maxHeight: "50vh", overflowY: "auto" }}>
                <table className="lead-table">
                <thead>
                    <tr>
                    <th>Колонка в файле</th>
                    <th>Поле в базе</th>
                    <th>Пример данных (первая строка)</th>
                    </tr>
                </thead>
                <tbody>
                    {preview.headers.map((header, idx) => (
                    <tr key={`${header}-${idx}`}>
                        <td><strong>{header}</strong></td>
                        <td>
                        <select 
                            value={mapping[header] || ""} 
                            onChange={(e) => {
                                const val = e.target.value;
                                setMapping(m => ({ ...m, [header]: val }));
                            }}
                        >
                            {TARGET_FIELDS.map(f => (
                                <option key={f.value} value={f.value}>{f.label}</option>
                            ))}
                            <option value={`custom_${header}`}>Новое доп. поле (custom_{header})</option>
                        </select>
                        </td>
                        <td>{preview.rows[0]?.[idx] || ""}</td>
                    </tr>
                    ))}
                </tbody>
                </table>
            </div>
          </div>
        ) : null}

        {step === "importing" ? (
            <p>Выполняется импорт... Пожалуйста, подождите.</p>
        ) : null}

        {error ? <p className="form-message is-error">{error}</p> : null}

        <div className="modal-actions" style={{ marginTop: "20px" }}>
          <button className="soft-button" onClick={onClose} disabled={step === "importing"}>Отмена</button>
          {step === "mapping" ? (
              <button className="soft-button" onClick={() => void handleImport()} style={{ backgroundColor: "#24483C", color: "white" }}>
                Запустить импорт
              </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function ExportDatabaseModal({
  onClose,
  onExport,
}: {
  onClose: () => void;
  onExport: (options: ExportDatabaseOptions) => Promise<void>;
}) {
  const [columns, setColumns] = useState<ExportColumnOption[]>(DEFAULT_EXPORT_COLUMNS);
  const [selectedKeys, setSelectedKeys] = useState<string[]>(() => {
    try {
      const saved = localStorage.getItem("funnelhub_export_columns_v1");
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          return parsed;
        }
      }
    } catch {
      // ignore
    }
    return DEFAULT_EXPORT_COLUMNS.map((c) => c.key);
  });

  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [dateField, setDateField] = useState<"created_at" | "getcourse_created_at">("created_at");
  const [columnFilter, setColumnFilter] = useState("");
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function fetchColumns() {
      try {
        const res = await fetch(`${API_BASE_URL}/api/inbox/database/leads/export/columns`, {
          credentials: "include",
        });
        if (res.ok) {
          const data = (await res.json()) as ExportColumnOption[];
          if (Array.isArray(data) && data.length > 0) {
            setColumns(data);
          }
        }
      } catch {
        // Fall back to built-in default columns
      }
    }
    void fetchColumns();
  }, []);

  function toggleColumn(key: string) {
    setSelectedKeys((prev) => {
      const next = prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key];
      try {
        localStorage.setItem("funnelhub_export_columns_v1", JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
  }

  function selectAll() {
    const all = columns.map((c) => c.key);
    setSelectedKeys(all);
    try {
      localStorage.setItem("funnelhub_export_columns_v1", JSON.stringify(all));
    } catch {
      // ignore
    }
  }

  function clearAll() {
    setSelectedKeys([]);
    try {
      localStorage.setItem("funnelhub_export_columns_v1", JSON.stringify([]));
    } catch {
      // ignore
    }
  }

  function selectPrimary() {
    const validPrimary = columns
      .filter((c) => PRIMARY_COLUMN_KEYS.includes(c.key))
      .map((c) => c.key);
    setSelectedKeys(validPrimary);
    try {
      localStorage.setItem("funnelhub_export_columns_v1", JSON.stringify(validPrimary));
    } catch {
      // ignore
    }
  }

  function setPresetDates(days: number | "today" | "yesterday" | "month" | "all") {
    if (days === "all") {
      setDateFrom("");
      setDateTo("");
      return;
    }
    const today = new Date();
    const formatYmd = (d: Date) => {
      const year = d.getFullYear();
      const month = String(d.getMonth() + 1).padStart(2, "0");
      const day = String(d.getDate()).padStart(2, "0");
      return `${year}-${month}-${day}`;
    };

    if (days === "today") {
      const val = formatYmd(today);
      setDateFrom(val);
      setDateTo(val);
    } else if (days === "yesterday") {
      const y = new Date(today);
      y.setDate(y.getDate() - 1);
      const val = formatYmd(y);
      setDateFrom(val);
      setDateTo(val);
    } else if (days === "month") {
      const start = new Date(today.getFullYear(), today.getMonth(), 1);
      setDateFrom(formatYmd(start));
      setDateTo(formatYmd(today));
    } else if (typeof days === "number") {
      const start = new Date(today);
      start.setDate(today.getDate() - (days - 1));
      setDateFrom(formatYmd(start));
      setDateTo(formatYmd(today));
    }
  }

  async function handleExportSubmit(e: FormEvent) {
    e.preventDefault();
    if (selectedKeys.length === 0) {
      setError("Выберите хотя бы одну колонку для выгрузки");
      return;
    }
    if (dateFrom && dateTo && dateFrom > dateTo) {
      setError("Дата начала не может быть позже даты окончания");
      return;
    }
    setError(null);
    setExporting(true);
    try {
      await onExport({
        dateFrom,
        dateTo,
        dateField,
        columns: selectedKeys,
      });
      onClose();
    } catch (err) {
      setError(formatError(err));
    } finally {
      setExporting(false);
    }
  }

  const filteredColumns = columns.filter(
    (col) =>
      col.label.toLowerCase().includes(columnFilter.toLowerCase()) ||
      col.key.toLowerCase().includes(columnFilter.toLowerCase())
  );

  return (
    <div className="modal-overlay">
      <div className="modal-dialog export-modal-dialog">
        <div className="modal-header">
          <h2>Параметры выгрузки XLSX</h2>
          <button className="icon-button" onClick={onClose} type="button" aria-label="Закрыть">
            <X size={20} />
          </button>
        </div>

        <form onSubmit={(e) => void handleExportSubmit(e)} className="modal-body">
          {error ? <p className="form-message is-error">{error}</p> : null}

          {/* Date section */}
          <div className="form-group">
            <label>Период дат</label>
            <div className="export-date-grid">
              <div>
                <span className="field-hint" style={{ marginBottom: "4px", display: "block" }}>С даты</span>
                <input
                  type="date"
                  value={dateFrom}
                  onChange={(e) => setDateFrom(e.target.value)}
                />
              </div>
              <div>
                <span className="field-hint" style={{ marginBottom: "4px", display: "block" }}>По дату</span>
                <input
                  type="date"
                  value={dateTo}
                  onChange={(e) => setDateTo(e.target.value)}
                />
              </div>
            </div>

            <div className="export-quick-dates">
              <button type="button" className="export-quick-btn" onClick={() => setPresetDates("all")}>Все время</button>
              <button type="button" className="export-quick-btn" onClick={() => setPresetDates("today")}>Сегодня</button>
              <button type="button" className="export-quick-btn" onClick={() => setPresetDates("yesterday")}>Вчера</button>
              <button type="button" className="export-quick-btn" onClick={() => setPresetDates(7)}>7 дней</button>
              <button type="button" className="export-quick-btn" onClick={() => setPresetDates(30)}>30 дней</button>
              <button type="button" className="export-quick-btn" onClick={() => setPresetDates("month")}>Этот месяц</button>
            </div>
          </div>

          {/* Date field selector */}
          <div className="form-group">
            <label>По какому полю фильтровать</label>
            <select
              value={dateField}
              onChange={(e) => setDateField(e.target.value as "created_at" | "getcourse_created_at")}
            >
              <option value="created_at">Дата создания в FunnelHub</option>
              <option value="getcourse_created_at">Дата регистрации в GetCourse</option>
            </select>
          </div>

          {/* Column selection */}
          <div className="form-group">
            <div className="export-columns-header">
              <label style={{ margin: 0 }}>
                Колонки ({selectedKeys.length} из {columns.length})
              </label>
              <div className="export-columns-actions">
                <button type="button" className="export-quick-btn" onClick={selectAll}>Все</button>
                <button type="button" className="export-quick-btn" onClick={selectPrimary}>Основные</button>
                <button type="button" className="export-quick-btn" onClick={clearAll}>Снять все</button>
              </div>
            </div>

            <input
              type="text"
              placeholder="Поиск по колонкам..."
              value={columnFilter}
              onChange={(e) => setColumnFilter(e.target.value)}
              style={{ marginBottom: "8px", padding: "8px 12px", fontSize: "13px" }}
            />

            <div className="export-columns-list">
              {filteredColumns.map((col) => {
                const checked = selectedKeys.includes(col.key);
                return (
                  <label
                    key={col.key}
                    className={`export-column-chip ${checked ? "is-selected" : ""}`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleColumn(col.key)}
                    />
                    <span>{col.label}</span>
                  </label>
                );
              })}
            </div>
          </div>

          <div className="modal-footer">
            <button className="soft-button" onClick={onClose} type="button" disabled={exporting}>
              Отмена
            </button>
            <button className="send-button" type="submit" disabled={exporting || selectedKeys.length === 0}>
              <Download size={16} aria-hidden="true" />
              <span>{exporting ? "Формирование..." : "Скачать XLSX"}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function ImportHistoryModal({ onClose }: { onClose: () => void }) {
  const [batches, setBatches] = useState<ImportBatchSummary[]>([]);
  const [selectedBatch, setSelectedBatch] = useState<ImportBatchDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadBatches() {
      try {
        const response = await fetch(`${API_BASE_URL}/api/inbox/database/leads/import/batches`, {
          credentials: "include",
        });
        if (!response.ok) throw new Error("Не удалось загрузить историю");
        const data = await response.json();
        setBatches(data);
      } catch (err) {
        setError(formatError(err));
      } finally {
        setLoading(false);
      }
    }
    void loadBatches();
  }, []);

  async function loadDetail(batchId: string) {
    try {
      const response = await fetch(`${API_BASE_URL}/api/inbox/database/leads/import/batches/${batchId}`, {
        credentials: "include",
      });
      if (!response.ok) throw new Error("Не удалось загрузить детали");
      const data = await response.json();
      setSelectedBatch(data);
    } catch (err) {
      setError(formatError(err));
    }
  }

  return (
    <div className="modal-overlay">
      <div className="modal-content" style={{ maxWidth: "800px", width: "90%" }}>
        <h3>История импортов</h3>

        {error ? <p className="form-message is-error">{error}</p> : null}

        {!selectedBatch ? (
          <>
            {loading ? <p>Загрузка...</p> : (
              <div className="table-responsive" style={{ maxHeight: "50vh", overflowY: "auto" }}>
                  <table className="lead-table">
                  <thead>
                      <tr>
                      <th>Дата</th>
                      <th>Файл</th>
                      <th>Статус</th>
                      <th>Строк</th>
                      <th>Ошибок</th>
                      </tr>
                  </thead>
                  <tbody>
                      {batches.length === 0 ? <tr><td colSpan={5}>Нет истории импортов</td></tr> : null}
                      {batches.map(b => (
                          <tr key={b.id} onClick={() => void loadDetail(b.id)} style={{ cursor: "pointer" }}>
                              <td>{formatRelativeDate(b.created_at)}</td>
                              <td>{b.file_name}</td>
                              <td>{humanFunnelStatus(b.status)}</td>
                              <td>{b.processed_rows} / {b.total_rows}</td>
                              <td style={{ color: b.failed_rows > 0 ? "#d94242" : "inherit" }}>{b.failed_rows}</td>
                          </tr>
                      ))}
                  </tbody>
                  </table>
              </div>
            )}
            <div className="modal-actions" style={{ marginTop: "20px" }}>
                <button className="soft-button" onClick={onClose}>Закрыть</button>
            </div>
          </>
        ) : (
          <>
            <div style={{ marginBottom: "20px" }}>
              <button className="soft-button" onClick={() => setSelectedBatch(null)}>&larr; Назад к списку</button>
            </div>
            
            <p><strong>Файл:</strong> {selectedBatch.batch.file_name}</p>
            <p><strong>Статус:</strong> {humanFunnelStatus(selectedBatch.batch.status)} ({selectedBatch.batch.processed_rows} обработано, {selectedBatch.batch.failed_rows} ошибок)</p>
            
            {selectedBatch.errors && selectedBatch.errors.length > 0 ? (
                <div style={{ marginTop: "20px" }}>
                    <h4>Список ошибок</h4>
                    <div className="table-responsive" style={{ maxHeight: "35vh", overflowY: "auto" }}>
                        <table className="lead-table">
                        <thead>
                            <tr>
                            <th>Строка</th>
                            <th>Ошибка</th>
                            </tr>
                        </thead>
                        <tbody>
                            {selectedBatch.errors.map((e, idx) => (
                                <tr key={idx}>
                                    <td>{e.row_number as number}</td>
                                    <td style={{ color: "#d94242" }}>{e.message as string}</td>
                                </tr>
                            ))}
                        </tbody>
                        </table>
                    </div>
                </div>
            ) : (
                <p style={{ marginTop: "20px" }}>Ошибок нет.</p>
            )}

            <div className="modal-actions" style={{ marginTop: "20px" }}>
                <button className="soft-button" onClick={onClose}>Закрыть</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}


// --- Broadcasts Components ---

function BroadcastsWorkspace({
  adminName,
  activeView,
  onSwitchView,
  onLogout,
}: {
  adminName: string | null;
  activeView: AppView;
  onSwitchView: (view: AppView) => void;
  onLogout: () => void;
}) {
  const [broadcasts, setBroadcasts] = useState<Broadcast[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [selectedBroadcastId, setSelectedBroadcastId] = useState<string | null>(null);

  const loadBroadcasts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/api/inbox/broadcasts`, {
        credentials: "include",
      });
      if (!response.ok) {
        throw new Error(`Load failed: ${response.status}`);
      }
      const data = (await response.json()) as BroadcastList;
      setBroadcasts(data.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBroadcasts();
  }, [loadBroadcasts]);

  return (
    <>
      <header className="panel-header">
        <div>
          <p className="eyebrow">FunnelHub</p>
          <h1>Рассылки</h1>
          <ViewSwitch activeView={activeView} onSwitchView={onSwitchView} />
        </div>
        <div className="panel-actions">
          <button className="send-button" onClick={() => setShowCreate(true)} type="button">
            Создать
          </button>
          <button className="icon-button" onClick={loadBroadcasts} type="button">
            <RefreshCw aria-hidden="true" size={18} />
          </button>
          <button className="icon-button secondary" onClick={onLogout} type="button">
            <LogOut aria-hidden="true" size={18} />
          </button>
        </div>
      </header>

      <div className="workspace is-list-only">
        {error ? <div className="toast" role="status">{error}</div> : null}
        <div className="lead-table-wrap">
          <table className="lead-table">
            <thead>
              <tr>
                <th>Дата</th>
                <th>Каналы</th>
                <th>Сегмент</th>
                <th>Статус</th>
                <th>Пропущено</th>
                <th>Прогресс</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: "center", padding: "2rem" }}>Загрузка...</td>
                </tr>
              ) : broadcasts.length === 0 ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: "center", padding: "2rem" }}>Нет рассылок</td>
                </tr>
              ) : (
                broadcasts.map((b) => (
                  <tr key={b.id} onClick={() => setSelectedBroadcastId(b.id)} style={{ cursor: "pointer" }}>
                    <td>{new Date(b.created_at).toLocaleString("ru-RU")}</td>
                    <td>{b.channels.map(c => channelLabels[c] || c).join(", ")}</td>
                    <td><code className="mono-badge">{b.segment_query || "Все"}</code></td>
                    <td><StatusPill status={b.status as ConversationStatus} /></td>
                    <td>{b.skipped_leads}</td>
                    <td>
                      {b.processed_leads} / {b.total_leads}
                      {b.failed_leads > 0 && ` (${b.failed_leads} err)`}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      
      {selectedBroadcastId ? (
        <BroadcastDetailModal
          broadcastId={selectedBroadcastId}
          onClose={() => setSelectedBroadcastId(null)}
        />
      ) : null}

      {showCreate ? (
        <BroadcastCreateModal
          onClose={() => setShowCreate(false)}
          onSuccess={() => {
            setShowCreate(false);
            void loadBroadcasts();
          }}
        />
      ) : null}
    </>
  );
}

function BroadcastCreateModal({
  onClose,
  onSuccess,
}: {
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [query, setQuery] = useState("");
  const [text, setText] = useState("");
  const [channels, setChannels] = useState<string[]>(["telegram"]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleChannel = (ch: string) => {
    setChannels(prev => prev.includes(ch) ? prev.filter(c => c !== ch) : [...prev, ch]);
  };

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (channels.length === 0) {
      setError("Выберите хотя бы один канал");
      return;
    }
    if (!text.trim()) {
      setError("Введите текст рассылки");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/inbox/broadcasts`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          segment_query: query.trim() || null,
          channels,
          message_text: text.trim(),
        }),
      });

      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail || `Ошибка ${res.status}`);
      }
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setLoading(false);
    }
  };

  return (
    <div className="modal-overlay">
      <div className="modal-dialog">
        <header className="modal-header">
          <h2>Новая рассылка</h2>
          <button className="icon-button soft-button" onClick={onClose} type="button">
            <LogOut aria-hidden="true" size={18} />
          </button>
        </header>
        <form className="modal-body" onSubmit={handleSubmit}>
          {error ? <div className="form-error">{error}</div> : null}
          
          <div className="form-group">
            <label>Сегмент (запрос как в базе)</label>
            <input 
              type="text" 
              value={query} 
              onChange={e => setQuery(e.target.value)} 
              placeholder="Например: status:active"
            />
            <p className="field-hint">Оставьте пустым, чтобы отправить всем лидам.</p>
          </div>

          <div className="form-group">
            <label>Каналы отправки</label>
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginTop: "4px" }}>
              {["telegram", "vk", "email"].map((ch) => (
                <button
                  key={ch}
                  type="button"
                  className={channels.includes(ch) ? "filter-chip is-active" : "filter-chip"}
                  onClick={() => toggleChannel(ch)}
                  style={{ display: "flex", alignItems: "center", gap: "6px" }}
                >
                  <span className={`channel-dot channel-${ch}`} />
                  {channelLabels[ch] || ch}
                </button>
              ))}
            </div>
          </div>

          <div className="form-group">
            <label>Текст сообщения</label>
            <textarea 
              value={text}
              onChange={e => setText(e.target.value)}
              placeholder="Введите текст рассылки..."
              rows={6}
              required
            />
          </div>

          <footer className="modal-footer">
            <button className="soft-button" type="button" onClick={onClose} disabled={loading}>Отмена</button>
            <button className="send-button" type="submit" disabled={loading}>
              <Send size={16} />
              {loading ? "Запуск..." : "Запустить рассылку"}
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}

function BroadcastDetailModal({
  broadcastId,
  onClose,
}: {
  broadcastId: string;
  onClose: () => void;
}) {
  const [targets, setTargets] = useState<BroadcastTarget[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const res = await fetch(`${API_BASE_URL}/api/inbox/broadcasts/${broadcastId}/targets`, {
          credentials: "include"
        });
        if (!res.ok) throw new Error(`Load failed: ${res.status}`);
        const data = (await res.json()) as BroadcastTargetList;
        setTargets(data.items);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setLoading(false);
      }
    }
    void load();
  }, [broadcastId]);

  return (
    <div className="modal-overlay">
      <div className="modal-dialog" style={{ maxWidth: 800 }}>
        <header className="modal-header">
          <h2>Детали рассылки</h2>
          <button className="icon-button soft-button" onClick={onClose} type="button">
            <LogOut aria-hidden="true" size={18} />
          </button>
        </header>
        <div className="modal-body" style={{ overflowY: "auto", maxHeight: "60vh" }}>
          {error ? <div className="toast" role="status">{error}</div> : null}
          {loading ? (
            <div style={{ textAlign: "center", padding: "2rem" }}>Загрузка...</div>
          ) : (
            <table className="lead-table">
              <thead>
                <tr>
                  <th>Имя</th>
                  <th>Контакт</th>
                  <th>Статус</th>
                  <th>Ошибка</th>
                </tr>
              </thead>
              <tbody>
                {targets.map(t => (
                  <tr key={t.id}>
                    <td>{t.lead_name || "Без имени"}</td>
                    <td>{t.lead_contact || "-"}</td>
                    <td><code className="mono-badge">{t.status}</code></td>
                    <td style={{ color: "var(--danger)" }}>{t.error || ""}</td>
                  </tr>
                ))}
                {targets.length === 0 && (
                  <tr>
                    <td colSpan={4} style={{ textAlign: "center" }}>Нет получателей</td>
                  </tr>
                )}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}

async function readApiError(response: Response, fallback: string) {
  const payload = (await response.json().catch(() => null)) as { detail?: unknown } | null;
  if (typeof payload?.detail === "string") {
    return payload.detail;
  }
  if (Array.isArray(payload?.detail)) {
    return payload.detail
      .map((item) => (typeof item === "object" && item ? JSON.stringify(item) : String(item)))
      .join("; ");
  }
  return fallback;
}


// --- Autoposting Components ---

function AutopostsWorkspace({
  adminName,
  activeView,
  onSwitchView,
  onLogout,
}: {
  adminName: string | null;
  activeView: AppView;
  onSwitchView: (view: AppView) => void;
  onLogout: () => void;
}) {
  const [autoposts, setAutoposts] = useState<Autopost[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [selectedAutopostId, setSelectedAutopostId] = useState<string | null>(null);

  const loadAutoposts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/api/inbox/autoposts`, {
        credentials: "include",
      });
      if (!response.ok) {
        throw new Error(`Load failed: ${response.status}`);
      }
      const data = (await response.json()) as AutopostList;
      setAutoposts(data.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAutoposts();
  }, [loadAutoposts]);

  return (
    <>
      <header className="panel-header">
        <div>
          <p className="eyebrow">FunnelHub</p>
          <h1>Автопостинг</h1>
          <ViewSwitch activeView={activeView} onSwitchView={onSwitchView} />
        </div>
        <div className="panel-actions">
          <button className="send-button" onClick={() => setShowCreate(true)} type="button">
            <CalendarClock aria-hidden="true" size={16} />
            Создать
          </button>
          <button className="icon-button" onClick={loadAutoposts} type="button">
            <RefreshCw aria-hidden="true" size={18} />
          </button>
          <button className="icon-button secondary" onClick={onLogout} type="button">
            <LogOut aria-hidden="true" size={18} />
            <span className="sr-only">Выйти{adminName ? `, ${adminName}` : ""}</span>
          </button>
        </div>
      </header>

      <div className="workspace is-list-only">
        {error ? <div className="toast" role="status">{error}</div> : null}
        <div className="lead-table-wrap">
          <table className="lead-table">
            <thead>
              <tr>
                <th>Публикация</th>
                <th>Расписание</th>
                <th>Каналы</th>
                <th>Источник</th>
                <th>Статус</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={5} style={{ textAlign: "center", padding: "2rem" }}>Загрузка...</td>
                </tr>
              ) : autoposts.length === 0 ? (
                <tr>
                  <td colSpan={5} style={{ textAlign: "center", padding: "2rem" }}>
                    Нет запланированных публикаций
                  </td>
                </tr>
              ) : (
                autoposts.map((post) => (
                  <tr
                    key={post.id}
                    onClick={() => setSelectedAutopostId(post.id)}
                    style={{ cursor: "pointer" }}
                  >
                    <td>
                      <strong>{post.title}</strong>
                      <p className="field-hint" style={{ margin: "4px 0 0" }}>
                        {trimPreview(post.body, 96)}
                      </p>
                      {post.has_image ? (
                        <span className="attachment-pill">
                          <Upload aria-hidden="true" size={13} />
                          VK изображение
                        </span>
                      ) : null}
                    </td>
                    <td>{formatDetailValue(post.scheduled_at)}</td>
                    <td>{post.channels.map((c) => publicAutopostChannelLabels[c] || c).join(", ")}</td>
                    <td>{sourceTypeLabels[post.source_type] || post.source_type}</td>
                    <td><GenericStatusPill status={post.status} /></td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selectedAutopostId ? (
        <AutopostDetailModal
          autopostId={selectedAutopostId}
          onClose={() => setSelectedAutopostId(null)}
          onChanged={() => void loadAutoposts()}
        />
      ) : null}

      {showCreate ? (
        <AutopostCreateModal
          onClose={() => setShowCreate(false)}
          onSuccess={() => {
            setShowCreate(false);
            void loadAutoposts();
          }}
        />
      ) : null}
    </>
  );
}

function AutopostCreateModal({
  onClose,
  onSuccess,
}: {
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [channels, setChannels] = useState<string[]>(["telegram"]);
  const [scheduleMode, setScheduleMode] = useState<AutopostScheduleMode>("now");
  const [scheduledAt, setScheduledAt] = useState("");
  const [sourceType, setSourceType] = useState("manual");
  const [sourceUrl, setSourceUrl] = useState("");
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleChannel = (ch: string) => {
    setChannels((prev) => prev.includes(ch) ? prev.filter((c) => c !== ch) : [...prev, ch]);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!title.trim()) {
      setError("Введите название публикации");
      return;
    }
    if (!body.trim()) {
      setError("Введите текст публикации");
      return;
    }
    if (channels.length === 0) {
      setError("Выберите хотя бы один канал");
      return;
    }
    if (scheduleMode === "scheduled" && !scheduledAt) {
      setError("Выберите дату и время публикации");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      let res: Response;
      if (imageFile) {
        const formData = new FormData();
        formData.append("title", title.trim());
        formData.append("body", body.trim());
        channels.forEach((channel) => formData.append("channels", channel));
        if (scheduleMode === "scheduled" && scheduledAt) {
          formData.append("scheduled_at", new Date(scheduledAt).toISOString());
        }
        formData.append("source_type", sourceType);
        if (sourceUrl.trim()) {
          formData.append("source_url", sourceUrl.trim());
        }
        formData.append("image", imageFile);
        res = await fetch(`${API_BASE_URL}/api/inbox/autoposts/with-media`, {
          method: "POST",
          credentials: "include",
          body: formData,
        });
      } else {
        res = await fetch(`${API_BASE_URL}/api/inbox/autoposts`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            title: title.trim(),
            body: body.trim(),
            channels,
            scheduled_at:
              scheduleMode === "scheduled" && scheduledAt
                ? new Date(scheduledAt).toISOString()
                : null,
            source_type: sourceType,
            source_url: sourceUrl.trim() || null,
          }),
        });
      }

      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail || `Ошибка ${res.status}`);
      }
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setLoading(false);
    }
  };

  return (
    <div className="modal-overlay">
      <div className="modal-dialog">
        <header className="modal-header">
          <h2>Новая публикация</h2>
          <button className="icon-button soft-button" onClick={onClose} type="button">
            <LogOut aria-hidden="true" size={18} />
          </button>
        </header>
        <form className="modal-body" onSubmit={handleSubmit}>
          {error ? <div className="form-error">{error}</div> : null}

          <div className="form-group">
            <label>Название</label>
            <input
              type="text"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Название для истории"
              required
            />
          </div>

          <div className="form-group">
            <label>Текст поста</label>
            <textarea
              value={body}
              onChange={(event) => setBody(event.target.value)}
              placeholder="Текст публикации..."
              rows={7}
              required
            />
          </div>

          <div className="form-group">
            <label>Каналы публикации</label>
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginTop: "4px" }}>
              {["telegram", "vk"].map((ch) => (
                <button
                  key={ch}
                  type="button"
                  className={channels.includes(ch) ? "filter-chip is-active" : "filter-chip"}
                  onClick={() => toggleChannel(ch)}
                  style={{ display: "flex", alignItems: "center", gap: "6px" }}
                >
                  <span className={`channel-dot channel-${ch}`} />
                  {publicAutopostChannelLabels[ch] || ch}
                </button>
              ))}
            </div>
          </div>

          <div className="form-group">
            <label>Время публикации</label>
            <div className="segmented-control" role="group" aria-label="Время публикации">
              <button
                className={scheduleMode === "now" ? "filter-chip is-active" : "filter-chip"}
                onClick={() => setScheduleMode("now")}
                type="button"
              >
                Сразу
              </button>
              <button
                className={scheduleMode === "scheduled" ? "filter-chip is-active" : "filter-chip"}
                onClick={() => setScheduleMode("scheduled")}
                type="button"
              >
                По времени
              </button>
            </div>
            {scheduleMode === "scheduled" ? (
              <input
                type="datetime-local"
                value={scheduledAt}
                onChange={(event) => setScheduledAt(event.target.value)}
                required
              />
            ) : (
              <p className="field-hint">Пост уйдет в ближайший проход worker, обычно в течение минуты.</p>
            )}
          </div>

          <div className="form-group">
            <label>Изображение для VK</label>
            <label className="file-drop">
              <Upload aria-hidden="true" size={18} />
              <span>{imageFile ? imageFile.name : "Выбрать JPEG, PNG или WebP"}</span>
              <input
                accept="image/jpeg,image/png,image/webp"
                type="file"
                onChange={(event) => setImageFile(event.target.files?.[0] || null)}
              />
            </label>
            {imageFile ? (
              <div className="attachment-preview">
                <span>
                  <strong>Прикреплено:</strong> {imageFile.name}
                </span>
                <button
                  aria-label="Убрать изображение"
                  className="icon-button soft-button compact"
                  onClick={() => setImageFile(null)}
                  type="button"
                >
                  <X aria-hidden="true" size={15} />
                </button>
              </div>
            ) : null}
            <p className="field-hint">
              Картинка прикрепится только к VK-публикациям. Telegram отправит текст без изображения.
            </p>
          </div>

          <div className="form-group">
            <label>Источник</label>
            <select value={sourceType} onChange={(event) => setSourceType(event.target.value)}>
              {publicAutopostSourceTypes.map((value) => (
                <option key={value} value={value}>{sourceTypeLabels[value] || value}</option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label>Ссылка на источник</label>
            <input
              type="text"
              value={sourceUrl}
              onChange={(event) => setSourceUrl(event.target.value)}
              placeholder="Telegram, VK или другая ссылка"
            />
          </div>

          <footer className="modal-footer">
            <button className="soft-button" type="button" onClick={onClose} disabled={loading}>Отмена</button>
            <button className="send-button" type="submit" disabled={loading}>
              <CalendarClock size={16} />
              {loading
                ? "Сохраняем..."
                : scheduleMode === "now"
                  ? "Отправить сразу"
                  : "Поставить в очередь"}
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}

function AutopostDetailModal({
  autopostId,
  onClose,
  onChanged,
}: {
  autopostId: string;
  onClose: () => void;
  onChanged: () => void;
}) {
  const [post, setPost] = useState<Autopost | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPost = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/inbox/autoposts/${autopostId}`, {
        credentials: "include",
      });
      if (!res.ok) {
        throw new Error(`Load failed: ${res.status}`);
      }
      setPost((await res.json()) as Autopost);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [autopostId]);

  useEffect(() => {
    void loadPost();
  }, [loadPost]);

  const cancelPost = async () => {
    setActionLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/inbox/autoposts/${autopostId}/cancel`, {
        method: "PATCH",
        credentials: "include",
      });
      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail || `Ошибка ${res.status}`);
      }
      setPost((await res.json()) as Autopost);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setActionLoading(false);
    }
  };

  const canCancel = post && ["queued", "scheduled", "failed", "partial_failed"].includes(post.status);

  return (
    <div className="modal-overlay">
      <div className="modal-dialog" style={{ maxWidth: 900 }}>
        <header className="modal-header">
          <h2>{post?.title || "Публикация"}</h2>
          <button className="icon-button soft-button" onClick={onClose} type="button">
            <LogOut aria-hidden="true" size={18} />
          </button>
        </header>
        <div className="modal-body" style={{ overflowY: "auto", maxHeight: "70vh" }}>
          {error ? <div className="toast" role="status">{error}</div> : null}
          {loading ? (
            <div style={{ textAlign: "center", padding: "2rem" }}>Загрузка...</div>
          ) : post ? (
            <>
              <div className="key-value-list">
                <KeyValueLine label="Статус" value={autopostStatusLabels[post.status] || post.status} />
                <KeyValueLine label="Расписание" value={post.scheduled_at} />
                <KeyValueLine label="Каналы" value={post.channels.map((c) => publicAutopostChannelLabels[c] || c).join(", ")} />
                <KeyValueLine label="Источник" value={sourceTypeLabels[post.source_type] || post.source_type} />
                <KeyValueLine label="Ссылка" value={post.source_url || "не указано"} />
                <KeyValueLine label="Изображение" value={post.has_image ? post.image_file_name || "прикреплено" : "нет"} />
              </div>

              <div className="form-group">
                <label>Текст поста</label>
                <div className="message-bubble outbound" style={{ width: "100%", maxWidth: "100%" }}>
                  {post.body}
                </div>
              </div>

              <table className="lead-table">
                <thead>
                  <tr>
                    <th>Канал</th>
                    <th>Статус</th>
                    <th>Внешний ID</th>
                    <th>Попытка</th>
                    <th>Ошибка</th>
                  </tr>
                </thead>
                <tbody>
                  {post.publications.map((publication) => (
                    <tr key={publication.id}>
                      <td>{channelLabels[publication.channel] || publication.channel}</td>
                      <td><GenericStatusPill status={publication.status} /></td>
                      <td>
                        {publication.external_post_url ? (
                          <a
                            className="mono-badge"
                            href={publication.external_post_url}
                            rel="noreferrer"
                            target="_blank"
                          >
                            {publication.external_post_id}
                          </a>
                        ) : (
                          <code className="mono-badge">{publication.external_post_id || "-"}</code>
                        )}
                      </td>
                      <td>{publication.attempted_at ? formatDetailValue(publication.attempted_at) : "-"}</td>
                      <td style={{ color: "var(--danger)" }}>{publication.error || ""}</td>
                    </tr>
                  ))}
                  {post.publications.length === 0 ? (
                    <tr>
                      <td colSpan={5} style={{ textAlign: "center" }}>История пуста</td>
                    </tr>
                  ) : null}
                </tbody>
              </table>

              <footer className="modal-footer">
                <button className="soft-button" type="button" onClick={onClose}>Закрыть</button>
                {canCancel ? (
                  <button
                    className="soft-button"
                    type="button"
                    onClick={() => void cancelPost()}
                    disabled={actionLoading}
                  >
                    Отменить публикацию
                  </button>
                ) : null}
              </footer>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}

// --- Follow-up Components ---

function FollowupPostsWorkspace({
  adminName,
  activeView,
  onSwitchView,
  onLogout,
}: {
  adminName: string | null;
  activeView: AppView;
  onSwitchView: (view: AppView) => void;
  onLogout: () => void;
}) {
  const [posts, setPosts] = useState<FollowupPost[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [selectedPostId, setSelectedPostId] = useState<string | null>(null);

  const loadPosts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/api/inbox/followup-posts`, {
        credentials: "include",
      });
      if (!response.ok) {
        throw new Error(`Load failed: ${response.status}`);
      }
      const data = (await response.json()) as FollowupPostList;
      setPosts(data.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPosts();
  }, [loadPosts]);

  return (
    <>
      <header className="panel-header">
        <div>
          <p className="eyebrow">FunnelHub</p>
          <h1>Авторассылка</h1>
          <ViewSwitch activeView={activeView} onSwitchView={onSwitchView} />
        </div>
        <div className="panel-actions">
          <button className="send-button" onClick={() => setShowCreate(true)} type="button">
            <Send aria-hidden="true" size={16} />
            Создать
          </button>
          <button className="icon-button" onClick={loadPosts} type="button">
            <RefreshCw aria-hidden="true" size={18} />
          </button>
          <button className="icon-button secondary" onClick={onLogout} type="button">
            <LogOut aria-hidden="true" size={18} />
            <span className="sr-only">Выйти{adminName ? `, ${adminName}` : ""}</span>
          </button>
        </div>
      </header>

      <div className="workspace is-list-only">
        {error ? <div className="toast" role="status">{error}</div> : null}
        <div className="lead-table-wrap">
          <table className="lead-table">
            <thead>
              <tr>
                <th>Пост</th>
                <th>Режим</th>
                <th>Расписание</th>
                <th>Каналы</th>
                <th>Доставки</th>
                <th>Статус</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: "center", padding: "2rem" }}>Загрузка...</td>
                </tr>
              ) : posts.length === 0 ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: "center", padding: "2rem" }}>
                    Нет сообщений авторассылки
                  </td>
                </tr>
              ) : (
                posts.map((post) => (
                  <tr
                    key={post.id}
                    onClick={() => setSelectedPostId(post.id)}
                    style={{ cursor: "pointer" }}
                  >
                    <td>
                      <strong>{post.title}</strong>
                      <p className="field-hint" style={{ margin: "4px 0 0" }}>
                        {trimPreview(post.body, 96)}
                      </p>
                    </td>
                    <td>{followupDeliveryModeLabels[post.delivery_mode] || post.delivery_mode}</td>
                    <td>{formatDetailValue(post.scheduled_at)}</td>
                    <td>{post.channels.map((c) => channelLabels[c] || c).join(", ")}</td>
                    <td>
                      {post.sent_deliveries}/{post.total_deliveries}
                      {post.failed_deliveries ? `, ошибок: ${post.failed_deliveries}` : ""}
                      {post.skipped_deliveries ? `, пропущено: ${post.skipped_deliveries}` : ""}
                    </td>
                    <td><GenericStatusPill status={post.status} /></td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selectedPostId ? (
        <FollowupDetailModal
          postId={selectedPostId}
          onClose={() => setSelectedPostId(null)}
          onChanged={() => void loadPosts()}
        />
      ) : null}

      {showCreate ? (
        <FollowupCreateModal
          onClose={() => setShowCreate(false)}
          onSuccess={() => {
            setShowCreate(false);
            void loadPosts();
          }}
        />
      ) : null}
    </>
  );
}

function FollowupCreateModal({
  post,
  onClose,
  onSuccess,
}: {
  post?: FollowupPost;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const isEditing = Boolean(post);
  const [title, setTitle] = useState(post?.title ?? "");
  const [body, setBody] = useState(post?.body ?? "");
  const [deliveryMode, setDeliveryMode] = useState<FollowupDeliveryMode>(
    post?.delivery_mode ?? "queued"
  );
  const [channels, setChannels] = useState<string[]>(post?.channels ?? ["telegram", "vk"]);
  const [scheduledAt, setScheduledAt] = useState(
    post?.scheduled_at ? toDatetimeLocalValue(post.scheduled_at) : ""
  );
  const [preview, setPreview] = useState<FollowupRecipientPreview | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleChannel = (ch: string) => {
    setChannels((prev) => prev.includes(ch) ? prev.filter((c) => c !== ch) : [...prev, ch]);
  };

  useEffect(() => {
    async function loadPreview() {
      if (channels.length === 0) {
        setPreview(null);
        return;
      }
      const params = new URLSearchParams();
      channels.forEach((channel) => params.append("channels", channel));
      const response = await fetch(
        `${API_BASE_URL}/api/inbox/followup-posts/recipient-preview?${params}`,
        { credentials: "include" }
      );
      if (!response.ok) {
        setPreview(null);
        return;
      }
      setPreview((await response.json()) as FollowupRecipientPreview);
    }
    void loadPreview();
  }, [channels]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!title.trim()) {
      setError("Введите название сообщения авторассылки");
      return;
    }
    if (!body.trim()) {
      setError("Введите текст сообщения");
      return;
    }
    if (channels.length === 0) {
      setError("Выберите хотя бы один канал");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const res = await fetch(
        `${API_BASE_URL}/api/inbox/followup-posts${post ? `/${post.id}` : ""}`,
        {
        method: post ? "PUT" : "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: title.trim(),
          body: body.trim(),
          channels,
          scheduled_at: scheduledAt ? new Date(scheduledAt).toISOString() : null,
          delivery_mode: deliveryMode,
        }),
      });

      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail || `Ошибка ${res.status}`);
      }
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setLoading(false);
    }
  };

  return (
    <div className="modal-overlay">
      <div className="modal-dialog">
        <header className="modal-header">
          <h2>{isEditing ? "Редактировать авторассылку" : "Новое сообщение авторассылки"}</h2>
          <button className="icon-button soft-button" onClick={onClose} type="button">
            <LogOut aria-hidden="true" size={18} />
          </button>
        </header>
        <form className="modal-body" onSubmit={handleSubmit}>
          {error ? <div className="form-error">{error}</div> : null}

          <div className="form-group">
            <label>Название</label>
            <input
              type="text"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Название для истории"
              required
            />
          </div>

          <div className="form-group">
            <label>Текст сообщения</label>
            <textarea
              value={body}
              onChange={(event) => setBody(event.target.value)}
              placeholder="Сообщение после завершения основной воронки..."
              rows={7}
              required
            />
          </div>

          <div className="form-group">
            <label>Режим доставки</label>
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginTop: "4px" }}>
              {(["queued", "immediate"] as FollowupDeliveryMode[]).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  className={deliveryMode === mode ? "filter-chip is-active" : "filter-chip"}
                  onClick={() => setDeliveryMode(mode)}
                >
                  {followupDeliveryModeLabels[mode]}
                </button>
              ))}
            </div>
            <p className="field-hint">
              {deliveryMode === "queued"
                ? "Пост попадет в персональную очередь после основной воронки."
                : "Пост уйдет завершившим основной сценарий вне персональной очереди."}
            </p>
          </div>

          <div className="form-group">
            <label>Каналы доставки</label>
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginTop: "4px" }}>
              {["telegram", "vk"].map((ch) => (
                <button
                  key={ch}
                  type="button"
                  className={channels.includes(ch) ? "filter-chip is-active" : "filter-chip"}
                  onClick={() => toggleChannel(ch)}
                  style={{ display: "flex", alignItems: "center", gap: "6px" }}
                >
                  <span className={`channel-dot channel-${ch}`} />
                  {channelLabels[ch] || ch}
                </button>
              ))}
            </div>
            <p className="field-hint">
              Получателей сейчас: {preview ? preview.total : "-"}
              {preview
                ? ` · Telegram: ${preview.by_channel.telegram || 0}, VK: ${preview.by_channel.vk || 0}`
                : ""}
            </p>
          </div>

          <div className="form-group">
            <label>Дата и время</label>
            <input
              type="datetime-local"
              value={scheduledAt}
              onChange={(event) => setScheduledAt(event.target.value)}
            />
            <p className="field-hint">Пустое значение отправит пост в ближайший проход worker.</p>
          </div>

          <footer className="modal-footer">
            <button className="soft-button" type="button" onClick={onClose} disabled={loading}>Отмена</button>
            <button className="send-button" type="submit" disabled={loading}>
              <Send size={16} />
              {loading
                ? "Сохраняем..."
                : isEditing
                  ? "Сохранить"
                  : deliveryMode === "queued"
                  ? "Поставить в очередь"
                  : "Создать срочную рассылку"}
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}

function FollowupDetailModal({
  postId,
  onClose,
  onChanged,
}: {
  postId: string;
  onClose: () => void;
  onChanged: () => void;
}) {
  const [post, setPost] = useState<FollowupPost | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [showEdit, setShowEdit] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPost = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/inbox/followup-posts/${postId}`, {
        credentials: "include",
      });
      if (!res.ok) {
        throw new Error(`Load failed: ${res.status}`);
      }
      setPost((await res.json()) as FollowupPost);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [postId]);

  useEffect(() => {
    void loadPost();
  }, [loadPost]);

  const cancelPost = async () => {
    setActionLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/inbox/followup-posts/${postId}/cancel`, {
        method: "PATCH",
        credentials: "include",
      });
      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail || `Ошибка ${res.status}`);
      }
      setPost((await res.json()) as FollowupPost);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setActionLoading(false);
    }
  };

  const deletePost = async () => {
    if (!window.confirm("Удалить сообщение авторассылки?")) {
      return;
    }
    setActionLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/inbox/followup-posts/${postId}`, {
        method: "DELETE",
        credentials: "include",
      });
      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail || `Ошибка ${res.status}`);
      }
      onChanged();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setActionLoading(false);
    }
  };

  const canCancel = post && ["queued", "scheduled", "failed", "partial_failed"].includes(post.status);
  const canEditOrDelete = post
    ? post.deliveries.every(
        (delivery) =>
          delivery.status === "pending" && !delivery.attempted_at && !delivery.sent_at
      )
    : false;

  return (
    <div className="modal-overlay">
      <div className="modal-dialog" style={{ maxWidth: 900 }}>
        <header className="modal-header">
          <h2>{post?.title || "Сообщение авторассылки"}</h2>
          <button className="icon-button soft-button" onClick={onClose} type="button">
            <LogOut aria-hidden="true" size={18} />
          </button>
        </header>
        <div className="modal-body" style={{ overflowY: "auto", maxHeight: "70vh" }}>
          {error ? <div className="toast" role="status">{error}</div> : null}
          {loading ? (
            <div style={{ textAlign: "center", padding: "2rem" }}>Загрузка...</div>
          ) : post ? (
            <>
              <div className="key-value-list">
                <KeyValueLine label="Статус" value={autopostStatusLabels[post.status] || post.status} />
                <KeyValueLine
                  label="Режим"
                  value={followupDeliveryModeLabels[post.delivery_mode] || post.delivery_mode}
                />
                <KeyValueLine label="Расписание" value={post.scheduled_at} />
                <KeyValueLine label="Каналы" value={post.channels.map((c) => channelLabels[c] || c).join(", ")} />
                <KeyValueLine label="Всего доставок" value={post.total_deliveries} />
                <KeyValueLine label="Отправлено" value={post.sent_deliveries} />
                <KeyValueLine label="Ошибки" value={post.failed_deliveries} />
                <KeyValueLine label="Пропущено" value={post.skipped_deliveries} />
              </div>

              <div className="form-group">
                <label>Текст сообщения</label>
                <div className="message-bubble outbound" style={{ width: "100%", maxWidth: "100%" }}>
                  {post.body}
                </div>
              </div>

              <table className="lead-table">
                <thead>
                  <tr>
                    <th>Лид</th>
                    <th>Канал</th>
                    <th>Статус</th>
                    <th>Запланировано</th>
                    <th>Внешний ID</th>
                    <th>Попытка</th>
                    <th>Ошибка</th>
                  </tr>
                </thead>
                <tbody>
                  {post.deliveries.map((delivery) => (
                    <tr key={delivery.id}>
                      <td>{delivery.lead_name || "Без имени"}</td>
                      <td>{channelLabels[delivery.channel] || delivery.channel}</td>
                      <td><GenericStatusPill status={delivery.status} /></td>
                      <td>{formatDetailValue(delivery.available_at)}</td>
                      <td><code className="mono-badge">{delivery.external_message_id || "-"}</code></td>
                      <td>{delivery.attempted_at ? formatDetailValue(delivery.attempted_at) : "-"}</td>
                      <td style={{ color: "var(--danger)" }}>{delivery.error || ""}</td>
                    </tr>
                  ))}
                  {post.deliveries.length === 0 ? (
                    <tr>
                      <td colSpan={7} style={{ textAlign: "center" }}>Получателей нет</td>
                    </tr>
                  ) : null}
                </tbody>
              </table>

              <footer className="modal-footer">
                <button className="soft-button" type="button" onClick={onClose}>Закрыть</button>
                {canEditOrDelete ? (
                  <>
                    <button
                      className="soft-button"
                      type="button"
                      onClick={() => setShowEdit(true)}
                      disabled={actionLoading}
                    >
                      Редактировать
                    </button>
                    <button
                      className="soft-button"
                      type="button"
                      onClick={() => void deletePost()}
                      disabled={actionLoading}
                    >
                      Удалить
                    </button>
                  </>
                ) : null}
                {canCancel ? (
                  <button
                    className="soft-button"
                    type="button"
                    onClick={() => void cancelPost()}
                    disabled={actionLoading}
                  >
                    Отменить авторассылку
                  </button>
                ) : null}
              </footer>
            </>
          ) : null}
        </div>
      </div>
      {showEdit && post ? (
        <FollowupCreateModal
          post={post}
          onClose={() => setShowEdit(false)}
          onSuccess={() => {
            setShowEdit(false);
            void loadPost();
            onChanged();
          }}
        />
      ) : null}
    </div>
  );
}

function GenericStatusPill({ status }: { status: string }) {
  return (
    <span className={`status-pill status-${status}`}>
      {autopostStatusLabels[status] || status}
    </span>
  );
}

function trimPreview(value: string, limit: number) {
  if (value.length <= limit) {
    return value;
  }
  return `${value.slice(0, limit - 1)}…`;
}
