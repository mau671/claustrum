import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";

export type ApiKeyStatus = "active" | "revoked" | "expired";

export interface ApiKeyRecord {
  id: string;
  name: string;
  prefix: string | null;
  enabled: boolean;
  expiresAt: string | null;
  createdAt: string;
  lastUsedAt: string | null;
  requestCount: number;
}

export interface ApiKeyFilters {
  page: number;
  pageSize: number;
  search?: string;
}

export interface ApiKeyListResult {
  apiKeys: ApiKeyRecord[];
  total: number | null;
}

export interface CreateApiKeyPayload {
  name: string;
  expiresIn?: number;
}

export interface CreatedApiKey {
  id: string;
  name: string;
  key: string;
  prefix: string | null;
  expiresAt: string | null;
  createdAt: string | null;
}

type RawRecord = Record<string, unknown>;

function readString(value: unknown): string | null {
  if (typeof value === "string" && value.trim() !== "") return value;
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return null;
}

function readNumber(value: unknown): number {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string") {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return 0;
}

function readBoolean(value: unknown, fallback: boolean): boolean {
  if (typeof value === "boolean") return value;
  if (value === "true") return true;
  if (value === "false") return false;
  return fallback;
}

function normalizeApiKey(raw: RawRecord): ApiKeyRecord {
  const expiresAt = readString(raw.expiresAt) ?? readString(raw.expires_at);
  const revoked = Boolean(raw.revokedAt ?? raw.revoked_at);
  const enabled = raw.enabled === undefined ? !revoked : readBoolean(raw.enabled, true);

  return {
    id: readString(raw.id) ?? "",
    name: readString(raw.name) ?? "Sin nombre",
    prefix:
      readString(raw.prefix) ??
      readString(raw.keyPrefix) ??
      readString(raw.key_prefix) ??
      readString(raw.start) ??
      readString(raw.key_start),
    enabled,
    expiresAt,
    createdAt: readString(raw.createdAt) ?? readString(raw.created_at) ?? "",
    lastUsedAt:
      readString(raw.lastUsedAt) ??
      readString(raw.last_used_at) ??
      readString(raw.lastRequest) ??
      readString(raw.last_request),
    requestCount: readNumber(raw.requestCount ?? raw.request_count ?? raw.requests),
  };
}

function extractApiKeys(data: unknown): { items: RawRecord[]; total: number | null } {
  if (Array.isArray(data)) {
    return { items: data as RawRecord[], total: data.length };
  }

  if (typeof data === "object" && data !== null) {
    const record = data as RawRecord;
    const candidate =
      record.apiKeys ?? record.keys ?? record.items ?? record.data ?? record.results;
    if (Array.isArray(candidate)) {
      const pagination =
        typeof record.pagination === "object" && record.pagination !== null
          ? (record.pagination as RawRecord)
          : null;
      const totalCandidate =
        record.total ??
        record.totalCount ??
        record.total_count ??
        record.count ??
        pagination?.total ??
        pagination?.totalCount ??
        pagination?.total_count;
      return {
        items: candidate as RawRecord[],
        total: typeof totalCandidate === "number" ? totalCandidate : null,
      };
    }

    if (record.data !== undefined) {
      return extractApiKeys(record.data);
    }
  }

  return { items: [], total: 0 };
}

function buildApiKeysQuery(filters: ApiKeyFilters): string {
  const params = new URLSearchParams();
  params.set("page", String(filters.page));
  params.set("limit", String(filters.pageSize));
  const search = filters.search?.trim();
  if (search) params.set("search", search);
  return params.toString();
}

export function apiKeysQueryOptions(filters: ApiKeyFilters) {
  return {
    queryKey: ["apiKeys", filters.page, filters.pageSize, filters.search?.trim() ?? ""] as const,
    queryFn: async (): Promise<ApiKeyListResult> => {
      const data = await apiClient<unknown>(`/apikeys?${buildApiKeysQuery(filters)}`);
      const { items, total } = extractApiKeys(data);
      return { apiKeys: items.map(normalizeApiKey), total };
    },
    placeholderData: keepPreviousData,
    staleTime: 15_000,
  };
}

export function useApiKeys(filters: ApiKeyFilters, enabled = true) {
  return useQuery({
    ...apiKeysQueryOptions(filters),
    enabled,
  });
}

function useInvalidateApiKeys() {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: ["apiKeys"] });
  };
}

export function useCreateApiKey() {
  const invalidate = useInvalidateApiKeys();
  return useMutation({
    mutationFn: async (payload: CreateApiKeyPayload): Promise<CreatedApiKey> => {
      const data = await apiClient<RawRecord>("/apikeys", {
        method: "POST",
        body: JSON.stringify({
          name: payload.name,
          expiresIn: payload.expiresIn,
        }),
      });

      const nested =
        typeof data.apiKey === "object" && data.apiKey !== null ? (data.apiKey as RawRecord) : data;

      return {
        id: readString(nested.id) ?? "",
        name: readString(nested.name) ?? payload.name,
        key: readString(nested.key) ?? "",
        prefix: readString(nested.prefix) ?? readString(nested.start),
        expiresAt: readString(nested.expiresAt) ?? readString(nested.expires_at),
        createdAt: readString(nested.createdAt) ?? readString(nested.created_at),
      };
    },
    onSuccess: invalidate,
  });
}

export function useUpdateApiKey() {
  const invalidate = useInvalidateApiKeys();
  return useMutation({
    mutationFn: ({ id, name, enabled }: { id: string; name?: string; enabled?: boolean }) =>
      apiClient<unknown>(`/apikeys/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify({ name, enabled }),
      }),
    onSuccess: invalidate,
  });
}

export function useRevokeApiKey() {
  const invalidate = useInvalidateApiKeys();
  return useMutation({
    mutationFn: (id: string) =>
      apiClient<unknown>(`/apikeys/${encodeURIComponent(id)}`, {
        method: "DELETE",
      }),
    onSuccess: invalidate,
  });
}

export function getApiKeyStatus(key: Pick<ApiKeyRecord, "enabled" | "expiresAt">): ApiKeyStatus {
  if (!key.enabled) return "revoked";
  if (key.expiresAt && new Date(key.expiresAt).getTime() <= Date.now()) return "expired";
  return "active";
}
