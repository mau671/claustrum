import { UserIcon } from "@hugeicons/core-free-icons";
import { useQueryClient } from "@tanstack/react-query";
import { ClientOnly } from "@tanstack/react-router";
import { useMemo, useState } from "react";

import type { UserAffiliation } from "@/lib/types";

import { AcademicProgress } from "@/components/dashboard/academic-progress";
import { SettingsPage, SettingsSection } from "@/components/settings/settings-section";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import { SearchableCombobox } from "@/components/ui/searchable-combobox";
import { Spinner } from "@/components/ui/spinner";
import { toast } from "@/components/ui/toast";
import { UniversitySwitcher } from "@/components/university-switcher";
import { apiClient } from "@/lib/api/client";
import { authClient } from "@/lib/auth/client";
import {
  useAuthUser,
  useUniversities,
  useCampuses,
  useAcademicUnits,
  useStudyPlans,
  useProfileContext,
  useSetDefaultUniversity,
  useUniversityIdentityConfig,
} from "@/lib/hooks/use-queries";
import { resolveDefaultUniversityId } from "@/lib/university-context";

export function ProfilePageRoute() {
  return (
    <ClientOnly
      fallback={
        <div className="flex items-center justify-center py-12">
          <Spinner className="text-muted-foreground size-6" />
        </div>
      }
    >
      <ProfilePage />
    </ClientOnly>
  );
}

function getErrorMessage(err: unknown): string {
  if (err instanceof Error) return err.message;
  return "Unexpected error";
}

function AffiliationRow({
  affiliation,
  universityName,
  isDefault,
  isSavingDefault,
  onSetDefault,
  onSaveCarnet,
}: {
  affiliation: UserAffiliation;
  universityName: string;
  isDefault: boolean;
  isSavingDefault: boolean;
  onSetDefault: (universityId: number) => void;
  onSaveCarnet: (
    affiliation: UserAffiliation,
    carnet: string | null,
    entryYear: number | null,
  ) => Promise<void>;
}) {
  const [carnetDraft, setCarnetDraft] = useState(affiliation.carnet ?? "");
  const [entryYearDraft, setEntryYearDraft] = useState(
    affiliation.entry_year !== null ? String(affiliation.entry_year) : "",
  );
  const [isSavingCarnet, setIsSavingCarnet] = useState(false);

  const hasChanges =
    carnetDraft !== (affiliation.carnet ?? "") ||
    entryYearDraft !== (affiliation.entry_year !== null ? String(affiliation.entry_year) : "");

  const handleSaveCarnet = async () => {
    setIsSavingCarnet(true);
    try {
      const parsedYear = entryYearDraft.trim() ? Number(entryYearDraft) : null;
      await onSaveCarnet(
        affiliation,
        carnetDraft.trim() || null,
        parsedYear !== null && Number.isFinite(parsedYear) ? parsedYear : null,
      );
    } finally {
      setIsSavingCarnet(false);
    }
  };

  return (
    <div className="border-border/60 space-y-3 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium">{universityName}</span>
        {affiliation.university_short_name ? (
          <Badge variant="secondary" className="text-[11px]">
            {affiliation.university_short_name}
          </Badge>
        ) : null}
        {isDefault ? (
          <Badge variant="outline" className="text-[11px]">
            Principal
          </Badge>
        ) : (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-xs"
            loading={isSavingDefault}
            onClick={() => onSetDefault(affiliation.university_id)}
          >
            Marcar como principal
          </Button>
        )}
      </div>
      {affiliation.campus_name || affiliation.academic_unit_name || affiliation.study_plan_name ? (
        <p className="text-muted-foreground text-xs">
          {[affiliation.campus_name, affiliation.academic_unit_name, affiliation.study_plan_name]
            .filter(Boolean)
            .join(" · ")}
        </p>
      ) : null}
      <div className="grid gap-2 sm:grid-cols-2">
        <Field>
          <FieldLabel>Carnet</FieldLabel>
          <Input
            value={carnetDraft}
            onChange={(event) => setCarnetDraft(event.target.value)}
            placeholder="Carnet de esta universidad (opcional)"
          />
        </Field>
        <Field>
          <FieldLabel>Año de ingreso</FieldLabel>
          <Input
            value={entryYearDraft}
            onChange={(event) => setEntryYearDraft(event.target.value.replace(/[^0-9]/g, ""))}
            placeholder="Ej: 2024"
            inputMode="numeric"
          />
        </Field>
      </div>
      <div className="flex justify-end">
        <Button
          type="button"
          size="sm"
          onClick={() => void handleSaveCarnet()}
          loading={isSavingCarnet}
          disabled={!hasChanges}
        >
          Guardar carnet
        </Button>
      </div>
    </div>
  );
}

function ProfilePage() {
  const queryClient = useQueryClient();

  const { data: authUser, isLoading: isAuthLoading } = useAuthUser();
  const { data: universities, isLoading: isUniversitiesLoading } = useUniversities();

  const profileContext = useProfileContext(authUser?.id ?? null);
  const setDefaultUniversity = useSetDefaultUniversity();

  const [universityIdDraft, setUniversityIdDraft] = useState<string>("");
  const [campusIdDraft, setCampusIdDraft] = useState<string>("");
  const [academicUnitIdDraft, setAcademicUnitIdDraft] = useState<string>("");
  const [studyPlanIdDraft, setStudyPlanIdDraft] = useState<string>("");
  const [carnetDraft, setCarnetDraft] = useState<string>("");
  const [entryYearDraft, setEntryYearDraft] = useState<string>("");
  const [nameDraft, setNameDraft] = useState<string>("");
  const [emailDraft, setEmailDraft] = useState<string>("");
  const [isSaving, setIsSaving] = useState(false);
  const [isSavingIdentity, setIsSavingIdentity] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const universityId = profileContext.data?.university_id ?? null;
  const campusId = profileContext.data?.campus_id ?? null;
  const academicUnitId = profileContext.data?.academic_unit_id ?? null;

  const effectiveUniversityId = universityIdDraft ? Number(universityIdDraft) : universityId;
  const effectiveCampusId = campusIdDraft ? Number(campusIdDraft) : campusId;
  const effectiveAcademicUnitId = academicUnitIdDraft
    ? Number(academicUnitIdDraft)
    : academicUnitId;

  const selectedUniversityForIdentity = (universities ?? []).find(
    (item) => item.id === effectiveUniversityId,
  );
  const identityConfigQuery = useUniversityIdentityConfig(
    selectedUniversityForIdentity?.slug ?? selectedUniversityForIdentity?.short_name ?? null,
  );
  const identityConfig = identityConfigQuery.data;
  const identityPattern = identityConfig?.pattern;
  const carnetPattern = useMemo(() => {
    if (!identityPattern) return null;
    try {
      return new RegExp(identityPattern);
    } catch {
      return null;
    }
  }, [identityPattern]);

  const campuses = useCampuses(effectiveUniversityId);
  const mainCampuses = useMemo(
    () => (campuses.data ?? []).filter((c) => c.main || String(c.id) === campusIdDraft),
    [campuses.data, campusIdDraft],
  );
  const academicUnits = useAcademicUnits(effectiveCampusId);
  const studyPlans = useStudyPlans(effectiveAcademicUnitId);

  const isInitialLoading = isAuthLoading || isUniversitiesLoading || profileContext.isLoading;

  const setDraftsFromContext = (ctx: typeof profileContext.data) => {
    if (!ctx) {
      setUniversityIdDraft("");
      setCampusIdDraft("");
      setAcademicUnitIdDraft("");
      setStudyPlanIdDraft("");
      setCarnetDraft("");
      setEntryYearDraft("");
      return;
    }

    if (ctx.university_id !== null) setUniversityIdDraft(String(ctx.university_id));
    else setUniversityIdDraft("");

    if (ctx.campus_id !== null) setCampusIdDraft(String(ctx.campus_id));
    else setCampusIdDraft("");

    if (ctx.academic_unit_id !== null) setAcademicUnitIdDraft(String(ctx.academic_unit_id));
    else setAcademicUnitIdDraft("");

    if (ctx.study_plan_id !== null) setStudyPlanIdDraft(String(ctx.study_plan_id));
    else setStudyPlanIdDraft("");

    if (ctx.carnet !== null) setCarnetDraft(ctx.carnet);
    else setCarnetDraft("");

    if (ctx.entry_year !== null) setEntryYearDraft(String(ctx.entry_year));
    else setEntryYearDraft("");
  };

  if (
    profileContext.isSuccess &&
    profileContext.data &&
    universityIdDraft === "" &&
    campusIdDraft === ""
  ) {
    setDraftsFromContext(profileContext.data);
  }

  const [previousAuthUser, setPreviousAuthUser] = useState(authUser);
  if (authUser && authUser !== previousAuthUser) {
    setPreviousAuthUser(authUser);
    setNameDraft(authUser.user_metadata?.full_name ?? "");
    setEmailDraft(authUser.email ?? "");
  }

  if (!universityIdDraft && universities && universities.length > 0 && profileContext.data) {
    const defaultId = resolveDefaultUniversityId(profileContext.data, universities, {
      email: authUser?.email ?? null,
      fallbackToFirst: true,
    });
    if (defaultId !== null) {
      setUniversityIdDraft(String(defaultId));
    }
  }

  const hasUnsavedChanges =
    authUser &&
    profileContext.data &&
    ((profileContext.data.university_id !== null &&
      String(profileContext.data.university_id) !== universityIdDraft) ||
      (profileContext.data.campus_id !== null &&
        String(profileContext.data.campus_id) !== campusIdDraft) ||
      (profileContext.data.academic_unit_id !== null &&
        String(profileContext.data.academic_unit_id) !== academicUnitIdDraft) ||
      (profileContext.data.study_plan_id !== null &&
        String(profileContext.data.study_plan_id) !== studyPlanIdDraft) ||
      (profileContext.data.carnet !== null && profileContext.data.carnet !== carnetDraft) ||
      (profileContext.data.entry_year !== null &&
        String(profileContext.data.entry_year) !== entryYearDraft) ||
      (profileContext.data.university_id === null && universityIdDraft !== ""));
  const hasIdentityChanges = authUser && (authUser.user_metadata?.full_name ?? "") !== nameDraft;

  function handleUniversityChange(nextUniversityId: string) {
    setFormError(null);
    setUniversityIdDraft(nextUniversityId);
    setCampusIdDraft("");
    setAcademicUnitIdDraft("");
    setStudyPlanIdDraft("");
    setCarnetDraft("");
    setEntryYearDraft("");
  }

  function handleCampusChange(campusId: string) {
    setFormError(null);
    setCampusIdDraft(campusId);
    setAcademicUnitIdDraft("");
    setStudyPlanIdDraft("");
  }

  function handleAcademicUnitChange(academicUnitId: string) {
    setFormError(null);
    setAcademicUnitIdDraft(academicUnitId);
    setStudyPlanIdDraft("");
  }

  function handleStudyPlanChange(studyPlanId: string) {
    setFormError(null);
    setStudyPlanIdDraft(studyPlanId);
  }

  async function handleSave(): Promise<void> {
    if (!authUser) return;

    setFormError(null);

    if (!universityIdDraft) {
      setFormError("Selecciona una universidad.");
      return;
    }

    if (!campusIdDraft) {
      setFormError("Selecciona una sede.");
      return;
    }

    if (!academicUnitIdDraft) {
      setFormError("Selecciona una escuela.");
      return;
    }

    if (!studyPlanIdDraft) {
      setFormError("Selecciona un plan de estudios.");
      return;
    }

    if (carnetDraft && carnetPattern && !carnetPattern.test(carnetDraft.trim())) {
      setFormError(
        `El formato del carnet no coincide con el esperado${identityConfig?.example ? ` (ej: ${identityConfig.example})` : ""}.`,
      );
      return;
    }

    const parsedEntryYear = entryYearDraft.trim() ? Number(entryYearDraft) : null;
    if (
      parsedEntryYear !== null &&
      (!Number.isInteger(parsedEntryYear) || parsedEntryYear < 1900 || parsedEntryYear > 2100)
    ) {
      setFormError("Ingresa un año de ingreso válido.");
      return;
    }

    setIsSaving(true);
    try {
      await apiClient("/users/me/studyplan", {
        method: "PATCH",
        body: JSON.stringify({
          universityId: Number(universityIdDraft),
          studyPlanId: Number(studyPlanIdDraft),
          campusId: Number(campusIdDraft),
          entryYear: parsedEntryYear,
          carnet: carnetDraft.trim() !== "" ? carnetDraft.trim() : null,
        }),
      });

      await queryClient.invalidateQueries({ queryKey: ["appState"] });
      toast.success("Perfil actualizado correctamente");
    } catch (err) {
      setFormError(getErrorMessage(err));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleSaveAffiliationCarnet(
    affiliation: UserAffiliation,
    carnet: string | null,
    entryYear: number | null,
  ) {
    try {
      const payload: Record<string, unknown> = {
        universityId: affiliation.university_id,
        carnet,
        entryYear,
      };
      if (affiliation.campus_id !== null) payload.campusId = affiliation.campus_id;
      if (affiliation.study_plan_id !== null) payload.studyPlanId = affiliation.study_plan_id;

      await apiClient("/users/me/studyplan", {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      await queryClient.invalidateQueries({ queryKey: ["appState"] });
      toast.success("Carnet actualizado correctamente");
    } catch (err) {
      toast.error(getErrorMessage(err));
      throw err;
    }
  }

  async function handleSetDefaultUniversity(nextUniversityId: number) {
    try {
      await setDefaultUniversity.mutateAsync(nextUniversityId);
      toast.success("Universidad principal actualizada");
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  }

  async function handleSaveIdentity(): Promise<void> {
    if (!authUser || !hasIdentityChanges) return;

    setIsSavingIdentity(true);
    try {
      const { error } = await authClient.updateUser({ name: nameDraft });
      if (error) throw error;

      await queryClient.invalidateQueries({ queryKey: ["appState"] });
      toast.success("Identidad actualizada correctamente");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Error al actualizar identidad");
    } finally {
      setIsSavingIdentity(false);
    }
  }

  if (isInitialLoading) {
    return (
      <div className="flex items-center justify-center py-12">
        <Spinner className="text-muted-foreground size-6" />
      </div>
    );
  }

  if (profileContext.isError) {
    return (
      <div className="bg-destructive/5 rounded-lg border p-4 text-sm">
        <div className="text-destructive font-medium">Error al cargar el perfil</div>
        <div className="text-muted-foreground mt-1">{getErrorMessage(profileContext.error)}</div>
      </div>
    );
  }

  if (!authUser) {
    return (
      <div className="py-12 text-center">
        <Icon icon={UserIcon} size={48} className="text-muted-foreground mx-auto mb-4 size-12" />
        <h3 className="mb-2 text-lg font-semibold">Inicia sesión para acceder a tu perfil</h3>
        <p className="text-muted-foreground mx-auto mb-6 max-w-md">
          Necesitas estar autenticado para ver y editar tu información académica.
        </p>
        <Button render={<a href="/auth/signin" aria-label="Iniciar sesión" />}>
          Iniciar sesión
        </Button>
      </div>
    );
  }

  const affiliations = profileContext.data?.affiliations ?? [];
  const defaultUniversityId =
    profileContext.data?.defaultUniversityId ?? profileContext.data?.default_university_id ?? null;

  return (
    <SettingsPage>
      <SettingsSection
        title="Resumen académico"
        description="Tu avance y proyección según tu plan de estudios."
      >
        <AcademicProgress />
      </SettingsSection>

      <SettingsSection title="Identidad" description="Visible en tu cuenta y menú de usuario.">
        <div className="space-y-4">
          <Field>
            <FieldLabel>Nombre</FieldLabel>
            <Input
              value={nameDraft}
              onChange={(event) => setNameDraft(event.target.value)}
              placeholder="Tu nombre"
              autoComplete="name"
            />
          </Field>
          <Field>
            <FieldLabel>Correo electrónico</FieldLabel>
            <Input
              value={emailDraft}
              placeholder="tu@correo.com"
              type="email"
              autoComplete="email"
              disabled
            />
          </Field>
          <div className="flex justify-end pt-2">
            <Button
              onClick={() => void handleSaveIdentity()}
              loading={isSavingIdentity}
              disabled={!hasIdentityChanges}
            >
              Guardar
            </Button>
          </div>
        </div>
      </SettingsSection>

      {affiliations.length > 0 ? (
        <SettingsSection
          title="Afiliaciones"
          description="Tus universidades y planes activos. El carnet se guarda por universidad."
        >
          <div className="space-y-3">
            {affiliations.map((affiliation) => {
              const university = (universities ?? []).find(
                (item) => item.id === affiliation.university_id,
              );
              const isDefault =
                affiliation.is_default ||
                affiliation.is_main ||
                affiliation.university_id === defaultUniversityId;
              return (
                <AffiliationRow
                  key={`${affiliation.university_id}-${affiliation.carnet ?? ""}-${affiliation.entry_year ?? ""}`}
                  affiliation={affiliation}
                  universityName={affiliation.university_name ?? university?.name ?? "Universidad"}
                  isDefault={isDefault}
                  isSavingDefault={setDefaultUniversity.isPending}
                  onSetDefault={(id) => void handleSetDefaultUniversity(id)}
                  onSaveCarnet={handleSaveAffiliationCarnet}
                />
              );
            })}
          </div>
        </SettingsSection>
      ) : null}

      <SettingsSection
        title="Información académica"
        description="Agrega o actualiza el plan de una universidad sin borrar tus otras afiliaciones."
      >
        <div className="space-y-4">
          {formError && (
            <div className="bg-destructive/10 text-destructive rounded-md p-3 text-sm">
              {formError}
            </div>
          )}

          <Field>
            <FieldLabel>Universidad</FieldLabel>
            <UniversitySwitcher
              value={effectiveUniversityId}
              onValueChange={(id) => handleUniversityChange(id !== null ? String(id) : "")}
              triggerClassName="justify-between font-normal"
            />
          </Field>

          <Field>
            <FieldLabel>Sede</FieldLabel>
            <SearchableCombobox
              label="Sede"
              placeholder="Selecciona tu sede"
              items={mainCampuses}
              value={mainCampuses.find((item) => String(item.id) === campusIdDraft) ?? null}
              onValueChange={(item) => handleCampusChange(item ? String(item.id) : "")}
              itemToString={(item) => (item.code ? `${item.code}: ${item.name}` : item.name)}
              loading={campuses.isLoading && mainCampuses.length === 0}
              disabled={!effectiveUniversityId || campuses.isLoading}
              triggerClassName="justify-between font-normal"
            />
          </Field>

          <Field>
            <FieldLabel>Escuela</FieldLabel>
            <SearchableCombobox
              label="Escuela"
              placeholder="Selecciona tu escuela"
              items={academicUnits.data ?? []}
              value={
                (academicUnits.data ?? []).find(
                  (item) => String(item.id) === academicUnitIdDraft,
                ) ?? null
              }
              onValueChange={(item) => handleAcademicUnitChange(item ? String(item.id) : "")}
              itemToString={(item) => (item.code ? `${item.code}: ${item.name}` : item.name)}
              loading={academicUnits.isLoading && (academicUnits.data ?? []).length === 0}
              disabled={!campusIdDraft || academicUnits.isLoading}
              triggerClassName="justify-between font-normal"
            />
          </Field>

          <Field>
            <FieldLabel>Plan de estudios</FieldLabel>
            <SearchableCombobox
              label="Plan de estudios"
              placeholder="Selecciona tu plan"
              items={studyPlans.data ?? []}
              value={
                (studyPlans.data ?? []).find((item) => String(item.id) === studyPlanIdDraft) ?? null
              }
              onValueChange={(item) => handleStudyPlanChange(item ? String(item.id) : "")}
              itemToString={(item) => item.name.replace(" - ", ": ")}
              loading={studyPlans.isLoading && (studyPlans.data ?? []).length === 0}
              disabled={!academicUnitIdDraft || studyPlans.isLoading}
              triggerClassName="justify-between font-normal"
            />
          </Field>

          <Field>
            <FieldLabel>{identityConfig?.label ?? "Carnet"}</FieldLabel>
            <Input
              value={carnetDraft}
              onChange={(e) => setCarnetDraft(e.target.value)}
              placeholder={
                identityConfig?.example
                  ? `Ej: ${identityConfig.example}`
                  : "Tu número de carnet (opcional)"
              }
              pattern={identityConfig?.pattern ?? undefined}
            />
          </Field>

          <Field>
            <FieldLabel>{identityConfig?.entryYearLabel ?? "Año de ingreso"}</FieldLabel>
            <Input
              value={entryYearDraft}
              onChange={(e) => setEntryYearDraft(e.target.value.replace(/[^0-9]/g, ""))}
              placeholder="Ej: 2024"
              inputMode="numeric"
            />
          </Field>

          <div className="flex justify-end pt-2">
            <Button
              onClick={() => void handleSave()}
              loading={isSaving}
              disabled={!hasUnsavedChanges}
            >
              Guardar
            </Button>
          </div>
        </div>
      </SettingsSection>
    </SettingsPage>
  );
}
