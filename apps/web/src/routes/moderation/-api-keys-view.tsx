import { Copy01Icon, Search01Icon } from "@hugeicons/core-free-icons";
import { useDebouncedCallback } from "@tanstack/react-pacer";
import { useMemo, useState } from "react";

import { NumberedPagination } from "@/components/numbered-pagination";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Frame, FrameFooter, FrameHeader } from "@/components/ui/frame";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Label } from "@/components/ui/label";
import { ScrollArea } from "@/components/ui/scroll-area";
import { SearchableCombobox } from "@/components/ui/searchable-combobox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { toast } from "@/components/ui/toast";
import { useAdminUsers } from "@/lib/hooks/use-admin-users";
import {
  getApiKeyStatus,
  useApiKeys,
  useCreateApiKey,
  useRevokeApiKey,
  type ApiKeyRecord,
  type ApiKeyStatus,
  type CreatedApiKey,
} from "@/lib/hooks/use-api-keys";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 20;

const EXPIRATION_ITEMS: ReadonlyArray<{ value: string; label: string }> = [
  { value: "never", label: "Sin expiración" },
  { value: "2592000", label: "30 días" },
  { value: "7776000", label: "90 días" },
  { value: "31536000", label: "1 año" },
];

const STATUS_META: Record<
  ApiKeyStatus,
  { label: string; variant: "success" | "error" | "warning" }
> = {
  active: { label: "Activa", variant: "success" },
  revoked: { label: "Revocada", variant: "error" },
  expired: { label: "Expirada", variant: "warning" },
};

interface CurrentUser {
  id: string;
  name: string;
  email: string | null;
}

interface OwnerOption {
  id: string;
  name: string;
  email: string;
}

function formatDate(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" });
}

function getOwnerName(key: ApiKeyRecord): string {
  return key.owner?.name ?? key.owner?.email ?? key.userId ?? "—";
}

function getOwnerEmail(key: ApiKeyRecord): string | null {
  if (!key.owner?.name) return null;
  return key.owner.email;
}

function ApiKeysTableSkeleton() {
  return (
    <>
      {Array.from({ length: 6 }).map((_, index) => (
        <TableRow key={index} className="h-14">
          <TableCell>
            <Skeleton className={cn("h-5 rounded-sm", index % 2 ? "w-40" : "w-32")} />
          </TableCell>
          <TableCell>
            <div className="flex flex-col gap-1">
              <Skeleton className="h-4 w-28 rounded-sm" />
              <Skeleton className="h-3 w-44 rounded-sm" />
            </div>
          </TableCell>
          <TableCell className="hidden sm:table-cell">
            <Skeleton className="h-5 w-20 rounded-sm" />
          </TableCell>
          <TableCell>
            <Skeleton className="h-5 w-16 rounded-sm" />
          </TableCell>
          <TableCell className="hidden lg:table-cell">
            <Skeleton className="h-4 w-24 rounded-sm" />
          </TableCell>
          <TableCell className="hidden lg:table-cell">
            <Skeleton className="h-4 w-24 rounded-sm" />
          </TableCell>
          <TableCell className="hidden md:table-cell">
            <Skeleton className="h-4 w-10 rounded-sm" />
          </TableCell>
          <TableCell>
            <Skeleton className="ml-auto h-7 w-16 rounded-sm" />
          </TableCell>
        </TableRow>
      ))}
    </>
  );
}

export function ApiKeysView({ currentUser }: { currentUser: CurrentUser | null }) {
  const [page, setPage] = useState(1);
  const [searchInput, setSearchInput] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [isRevokeOpen, setIsRevokeOpen] = useState(false);
  const [revokeTarget, setRevokeTarget] = useState<ApiKeyRecord | null>(null);
  const [createdKey, setCreatedKey] = useState<CreatedApiKey | null>(null);
  const [name, setName] = useState("");
  const [owner, setOwner] = useState<OwnerOption | null>(null);
  const [ownerInput, setOwnerInput] = useState("");
  const [ownerSearch, setOwnerSearch] = useState("");
  const [expiration, setExpiration] = useState("never");

  const keysQuery = useApiKeys({ page, pageSize: PAGE_SIZE, search: searchTerm });
  const createApiKey = useCreateApiKey();
  const revokeApiKey = useRevokeApiKey();

  const defaultOwner = useMemo<OwnerOption | null>(
    () =>
      currentUser
        ? {
            id: currentUser.id,
            name: currentUser.name,
            email: currentUser.email ?? "",
          }
        : null,
    [currentUser],
  );

  const ownersQuery = useAdminUsers(
    { page: 1, pageSize: 10, search: ownerSearch, sortBy: "name", sortDesc: false },
    isCreateOpen,
  );

  const ownerOptions = useMemo<OwnerOption[]>(
    () =>
      (ownersQuery.data?.users ?? []).map((user) => ({
        id: user.id,
        name: user.name,
        email: user.email,
      })),
    [ownersQuery.data],
  );

  const ownerItems = useMemo<OwnerOption[]>(() => {
    if (!owner) return ownerOptions;
    return ownerOptions.some((item) => item.id === owner.id)
      ? ownerOptions
      : [owner, ...ownerOptions];
  }, [owner, ownerOptions]);

  const debouncedSearch = useDebouncedCallback(
    (value: string) => {
      setSearchTerm(value);
      setPage(1);
    },
    { wait: 300 },
  );

  const debouncedOwnerSearch = useDebouncedCallback(
    (value: string) => {
      setOwnerSearch(value);
    },
    { wait: 300 },
  );

  const apiKeys = keysQuery.data?.apiKeys ?? [];
  const knownTotal = keysQuery.data?.total ?? null;
  const totalPages =
    knownTotal !== null
      ? Math.max(1, Math.ceil(knownTotal / PAGE_SIZE))
      : page + (apiKeys.length === PAGE_SIZE ? 1 : 0);
  const hasMore = knownTotal !== null ? page < totalPages : apiKeys.length === PAGE_SIZE;

  function openCreateDialog() {
    setName("");
    setOwner(defaultOwner);
    setOwnerInput("");
    setOwnerSearch("");
    setExpiration("never");
    setCreatedKey(null);
    setIsCreateOpen(true);
  }

  function handleCreateOpenChange(open: boolean) {
    setIsCreateOpen(open);
    if (!open) {
      setCreatedKey(null);
      setName("");
      setOwner(null);
      setOwnerInput("");
      setOwnerSearch("");
      setExpiration("never");
    }
  }

  function openRevokeDialog(key: ApiKeyRecord) {
    setRevokeTarget(key);
    setIsRevokeOpen(true);
  }

  async function handleCreate() {
    if (!owner || !name.trim()) return;
    try {
      const created = await createApiKey.mutateAsync({
        userId: owner.id,
        name: name.trim(),
        expiresIn: expiration === "never" ? undefined : Number(expiration),
      });
      setCreatedKey(created);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "No se pudo crear la API key.");
    }
  }

  async function handleRevoke() {
    if (!revokeTarget) return;
    try {
      await revokeApiKey.mutateAsync(revokeTarget.id);
      toast.success("API key revocada");
      setIsRevokeOpen(false);
      setRevokeTarget(null);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "No se pudo revocar la API key.");
    }
  }

  async function handleCopy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      toast.success("Clave copiada al portapapeles");
    } catch {
      toast.error("No se pudo copiar la clave.");
    }
  }

  return (
    <>
      <Frame className="min-h-0 w-full flex-1 flex-col">
        <FrameHeader className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5">
          <InputGroup className="h-8 w-full sm:w-64">
            <InputGroupAddon>
              <Icon icon={Search01Icon} size={16} aria-hidden="true" />
            </InputGroupAddon>
            <InputGroupInput
              type="search"
              value={searchInput}
              onChange={(event) => {
                const next = event.target.value;
                setSearchInput(next);
                debouncedSearch(next.trim());
              }}
              placeholder="Buscar por nombre o propietario"
              aria-label="Buscar API keys"
            />
          </InputGroup>

          <Button size="sm" className="h-8 text-xs" onClick={openCreateDialog}>
            Crear API key
          </Button>
        </FrameHeader>

        <ScrollArea fade="y" hideScrollbar className="min-h-0 flex-1">
          <Table variant="card" className="table-fixed">
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Nombre</TableHead>
                <TableHead>Propietario</TableHead>
                <TableHead className="hidden sm:table-cell">Prefijo</TableHead>
                <TableHead>Estado</TableHead>
                <TableHead className="hidden lg:table-cell">Creada</TableHead>
                <TableHead className="hidden lg:table-cell">Último uso</TableHead>
                <TableHead className="hidden text-right md:table-cell">Solicitudes</TableHead>
                <TableHead className="text-right">Acciones</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {keysQuery.isLoading ? (
                <ApiKeysTableSkeleton />
              ) : apiKeys.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={8} className="h-24 text-center">
                    <span className="text-muted-foreground text-sm">
                      {searchTerm
                        ? "No se encontraron API keys con esa búsqueda."
                        : "Todavía no hay API keys creadas."}
                    </span>
                  </TableCell>
                </TableRow>
              ) : (
                apiKeys.map((key) => {
                  const status = getApiKeyStatus(key);
                  const statusMeta = STATUS_META[status];
                  const ownerEmail = getOwnerEmail(key);
                  return (
                    <TableRow key={key.id} className="h-14">
                      <TableCell className="max-w-0">
                        <p className="truncate text-sm font-medium">{key.name}</p>
                      </TableCell>
                      <TableCell className="max-w-0">
                        <p className="truncate text-sm">{getOwnerName(key)}</p>
                        {ownerEmail && (
                          <p className="text-muted-foreground truncate text-xs">{ownerEmail}</p>
                        )}
                      </TableCell>
                      <TableCell className="hidden sm:table-cell">
                        <span className="font-mono text-xs">{key.prefix ?? "—"}</span>
                      </TableCell>
                      <TableCell>
                        <Badge variant={statusMeta.variant} size="sm">
                          {statusMeta.label}
                        </Badge>
                      </TableCell>
                      <TableCell className="hidden lg:table-cell">
                        <span className="text-muted-foreground text-xs whitespace-nowrap">
                          {formatDate(key.createdAt)}
                        </span>
                      </TableCell>
                      <TableCell className="hidden lg:table-cell">
                        <span className="text-muted-foreground text-xs whitespace-nowrap">
                          {formatDate(key.lastUsedAt)}
                        </span>
                      </TableCell>
                      <TableCell className="hidden text-right md:table-cell">
                        <span className="text-xs tabular-nums">{key.requestCount}</span>
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-7 px-2 text-xs"
                          disabled={status !== "active" || revokeApiKey.isPending}
                          onClick={() => openRevokeDialog(key)}
                        >
                          Revocar
                        </Button>
                      </TableCell>
                    </TableRow>
                  );
                })
              )}
            </TableBody>
          </Table>
        </ScrollArea>

        <FrameFooter className="p-1.5 pt-2">
          <NumberedPagination
            page={page - 1}
            totalPages={totalPages}
            hasMore={hasMore}
            isFetching={keysQuery.isFetching}
            onPageChange={(nextPage) => setPage(nextPage + 1)}
          />
        </FrameFooter>
      </Frame>

      <Dialog open={isCreateOpen} onOpenChange={handleCreateOpenChange}>
        <DialogContent className="sm:max-w-md">
          {createdKey ? (
            <>
              <DialogHeader>
                <DialogTitle>API key creada</DialogTitle>
                <DialogDescription>
                  Copia la clave ahora. Por seguridad no volverá a mostrarse.
                </DialogDescription>
              </DialogHeader>

              <div className="flex flex-col gap-4 px-6 pb-2">
                <div className="border-warning/40 bg-warning/8 text-warning-foreground rounded-lg border px-3 py-2 text-xs">
                  Guarda esta clave en un lugar seguro. Si la pierdes, deberás revocarla y crear una
                  nueva.
                </div>

                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="created-api-key">Clave</Label>
                  <div className="flex items-center gap-2">
                    <Input
                      id="created-api-key"
                      readOnly
                      value={createdKey.key}
                      aria-label="API key generada"
                      className="h-9 font-mono text-xs"
                      onFocus={(event) => event.currentTarget.select()}
                    />
                    <Button
                      variant="outline"
                      size="icon"
                      aria-label="Copiar API key"
                      disabled={!createdKey.key}
                      onClick={() => void handleCopy(createdKey.key)}
                    >
                      <Icon icon={Copy01Icon} size={16} />
                    </Button>
                  </div>
                </div>

                <p className="text-muted-foreground text-xs">{createdKey.name}</p>
              </div>

              <DialogFooter>
                <Button onClick={() => handleCreateOpenChange(false)}>Listo</Button>
              </DialogFooter>
            </>
          ) : (
            <>
              <DialogHeader>
                <DialogTitle>Crear API key</DialogTitle>
                <DialogDescription>
                  Genera una clave para que un servicio externo acceda a la API.
                </DialogDescription>
              </DialogHeader>

              <div className="flex flex-col gap-4 px-6 pb-2">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="api-key-name">Nombre</Label>
                  <Input
                    id="api-key-name"
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    placeholder="Ej: Integración de reportes"
                    className="h-9"
                  />
                </div>

                <div className="flex flex-col gap-1.5">
                  <Label>Propietario</Label>
                  <SearchableCombobox
                    label="usuario"
                    items={ownerItems}
                    value={owner}
                    onValueChange={(item) => setOwner(item)}
                    itemToString={(item) =>
                      item.email ? `${item.name} (${item.email})` : item.name || item.id
                    }
                    placeholder="Selecciona un usuario"
                    loading={ownersQuery.isFetching}
                    filteredItems={ownerItems}
                    inputValue={ownerInput}
                    onInputValueChange={(value) => {
                      setOwnerInput(value);
                      debouncedOwnerSearch(value.trim());
                    }}
                    emptyText="No se encontraron usuarios."
                    showSearch
                  />
                </div>

                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="api-key-expiration">Expiración</Label>
                  <Select
                    items={EXPIRATION_ITEMS as unknown as Array<{ value: string; label: string }>}
                    value={expiration}
                    onValueChange={(value) => setExpiration(value ?? "never")}
                  >
                    <SelectTrigger id="api-key-expiration" className="h-9 w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {EXPIRATION_ITEMS.map((item) => (
                        <SelectItem key={item.value} value={item.value}>
                          {item.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <DialogFooter>
                <Button variant="outline" onClick={() => handleCreateOpenChange(false)}>
                  Cancelar
                </Button>
                <Button
                  loading={createApiKey.isPending}
                  disabled={!name.trim() || !owner}
                  onClick={() => void handleCreate()}
                >
                  Crear API key
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>

      <AlertDialog
        open={isRevokeOpen}
        onOpenChange={(open) => {
          setIsRevokeOpen(open);
          if (!open) setRevokeTarget(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>¿Revocar esta API key?</AlertDialogTitle>
            <AlertDialogDescription>
              {revokeTarget
                ? `La clave "${revokeTarget.name}" dejará de funcionar inmediatamente. Esta acción no se puede deshacer.`
                : "La clave dejará de funcionar inmediatamente. Esta acción no se puede deshacer."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={revokeApiKey.isPending}>Cancelar</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={revokeApiKey.isPending}
              onClick={() => void handleRevoke()}
            >
              {revokeApiKey.isPending ? <Spinner className="mr-1.5 size-4" /> : null}
              Revocar
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
