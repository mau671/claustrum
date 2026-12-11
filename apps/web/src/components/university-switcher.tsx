import { useNavigate, useRouterState } from "@tanstack/react-router";

import { SearchableCombobox } from "@/components/ui/searchable-combobox";
import { toast } from "@/components/ui/toast";
import {
  useAuthUser,
  useProfileContext,
  useSetDefaultUniversity,
  useUniversities,
} from "@/lib/hooks/use-queries";
import { resolveDefaultUniversityId } from "@/lib/university-context";
import { cn } from "@/lib/utils";

interface UniversitySwitcherProps {
  value?: number | null;
  onValueChange?: (universityId: number | null) => void;
  className?: string;
  triggerClassName?: string;
  label?: string;
  compact?: boolean;
  disabled?: boolean;
  /**
   * When true, only render for users affiliated with more than one
   * university, and only offer those affiliated universities. Used by
   * the sidebar, where the switcher is pointless with a single affiliation.
   */
  onlyWhenMultipleAffiliations?: boolean;
}

const ROUTES_WITH_UNIVERSITY_SEARCH = new Set([
  "/schedule",
  "/curriculum",
  "/professors",
  "/evaluations",
]);

export function UniversitySwitcher({
  value,
  onValueChange,
  className,
  triggerClassName,
  label = "Universidad",
  compact = false,
  disabled,
  onlyWhenMultipleAffiliations = false,
}: UniversitySwitcherProps) {
  const { data: universities } = useUniversities();
  const { data: authUser } = useAuthUser();
  const { data: profileContext } = useProfileContext(authUser?.id ?? null);
  const setDefaultUniversity = useSetDefaultUniversity();
  const navigate = useNavigate();
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  const currentSearch = useRouterState({ select: (state) => state.location.search });

  const affiliations = profileContext?.affiliations ?? [];
  const affiliatedIds = new Set(affiliations.map((item) => item.university_id));
  const switchableUniversities = onlyWhenMultipleAffiliations
    ? (universities ?? []).filter((item) => affiliatedIds.has(item.id))
    : (universities ?? []);

  if (onlyWhenMultipleAffiliations && affiliations.length <= 1) {
    return null;
  }

  const resolvedValue =
    value ??
    resolveDefaultUniversityId(profileContext, universities ?? [], {
      email: authUser?.email ?? null,
      fallbackToFirst: true,
    });
  const selectedUniversity =
    switchableUniversities.find((item) => item.id === resolvedValue) ??
    (universities ?? []).find((item) => item.id === resolvedValue) ??
    null;

  const handleChange = async (universityId: number | null) => {
    if (onValueChange) {
      onValueChange(universityId);
      return;
    }
    if (universityId === null || universityId === resolvedValue) return;

    try {
      if (authUser) {
        await setDefaultUniversity.mutateAsync(universityId);
      }
    } catch (error) {
      // The context switch (?u=) still applies; only setting it as the main
      // affiliation failed (the current API requires plan/campus for that).
      toast.error(
        error instanceof Error
          ? error.message
          : "Se cambió el contexto, pero no se pudo actualizar la universidad principal.",
      );
    }

    if (!ROUTES_WITH_UNIVERSITY_SEARCH.has(pathname)) return;

    void navigate({
      to: pathname as never,
      search: {
        ...(currentSearch as Record<string, unknown>),
        u: universityId,
        university: universityId,
        c: undefined,
        campus: undefined,
        r: undefined,
        career: undefined,
        p: undefined,
        plan: undefined,
        t: undefined,
        term: undefined,
      } as never,
      replace: true,
      resetScroll: false,
    });
  };

  return (
    <div className={cn(className)}>
      <SearchableCombobox
        items={switchableUniversities}
        value={selectedUniversity}
        onValueChange={(item) => void handleChange(item ? item.id : null)}
        itemToString={(item) => item.name}
        valueToString={(item) => (compact ? (item.short_name ?? item.name) : item.name)}
        label={label}
        ariaLabel={
          selectedUniversity
            ? `Universidad: ${selectedUniversity.name}`
            : "Selecciona una universidad"
        }
        placeholder="Selecciona una universidad"
        disabled={disabled || setDefaultUniversity.isPending}
        triggerClassName={cn("w-full justify-between font-normal", triggerClassName)}
      />
    </div>
  );
}
