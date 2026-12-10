import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useCallback, useMemo, useState } from "react";

import { removePlanPrefixFromName } from "@/components/filters/shared-filters";
import { AuthLeftPanel, AuthPageBackdrop } from "@/components/inset-auth";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SearchableCombobox } from "@/components/ui/searchable-combobox";
import { Spinner } from "@/components/ui/spinner";
import { Stepper, type StepperStep } from "@/components/ui/stepper";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { apiClient } from "@/lib/api/client";
import {
  useAcademicUnits,
  useAuthUser,
  useCampuses,
  useProfileContext,
  useStudyPlans,
  useUniversities,
  useUniversityIdentityConfig,
} from "@/lib/hooks/use-queries";
import { resolveDefaultUniversityId } from "@/lib/university-context";
import { cn } from "@/lib/utils";

const TOTAL_STEPS = 5;

export function InsetOnboardingPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: authUser, isLoading: isAuthLoading } = useAuthUser();
  const { data: universities } = useUniversities();
  const { data: profileContext } = useProfileContext(authUser?.id ?? null);

  const [step, setStep] = useState(1);
  const [universityId, setUniversityId] = useState("");
  const [campusId, setCampusId] = useState("");
  const [academicUnitId, setAcademicUnitId] = useState("");
  const [studyPlanId, setStudyPlanId] = useState("");
  const [carnet, setCarnet] = useState("");
  const [entryYearDraft, setEntryYearDraft] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [showStepError, setShowStepError] = useState(false);
  const [hasAutoSelectedUniversity, setHasAutoSelectedUniversity] = useState(false);

  if (!universityId && !hasAutoSelectedUniversity) {
    const defaultId = resolveDefaultUniversityId(profileContext, universities ?? [], {
      email: authUser?.email ?? null,
      fallbackToFirst: false,
    });
    if (defaultId !== null) {
      setHasAutoSelectedUniversity(true);
      setUniversityId(String(defaultId));
    }
  }

  const selectedUniversity = useMemo(
    () => (universities ?? []).find((u) => String(u.id) === universityId) ?? null,
    [universities, universityId],
  );

  const campuses = useCampuses(selectedUniversity?.id ?? null);
  const academicUnits = useAcademicUnits(campusId ? Number(campusId) : null);
  const studyPlans = useStudyPlans(academicUnitId ? Number(academicUnitId) : null);
  const identityConfigQuery = useUniversityIdentityConfig(
    selectedUniversity?.slug ?? selectedUniversity?.short_name ?? null,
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

  const parsedEntryYear = entryYearDraft.trim() ? Number(entryYearDraft) : null;
  const isEntryYearValid =
    parsedEntryYear === null ||
    (Number.isInteger(parsedEntryYear) && parsedEntryYear >= 1900 && parsedEntryYear <= 2100);
  const isCarnetValid = !carnet || !carnetPattern || carnetPattern.test(carnet.trim());

  const skipForNow = () => {
    void (async () => {
      if (!authUser) return;
      try {
        await apiClient("/onboarding/dismiss", { method: "POST" });
        await queryClient.invalidateQueries({ queryKey: ["appState"] });
        void navigate({ to: "/schedule" });
      } catch (err) {
        setSubmitError(err instanceof Error ? err.message : "No se pudo omitir el onboarding.");
      }
    })();
  };

  const nextStep = () => {
    setSubmitError(null);
    if (isNextDisabled) {
      setShowStepError(true);
      return;
    }
    setShowStepError(false);
    setStep((prev) => Math.min(TOTAL_STEPS, prev + 1));
  };

  const prevStep = () => {
    setSubmitError(null);
    setShowStepError(false);
    setStep((prev) => Math.max(1, prev - 1));
  };

  const finishOnboarding = useCallback(async () => {
    if (!authUser) return;
    if (!universityId || !campusId || !academicUnitId || !studyPlanId) {
      setShowStepError(true);
      return;
    }
    if (!isCarnetValid || !isEntryYearValid) {
      setShowStepError(true);
      return;
    }

    setIsSaving(true);
    setSubmitError(null);

    try {
      const response = await apiClient<{ success: boolean }>("/onboarding/submit", {
        method: "POST",
        body: JSON.stringify({
          universityId: Number(universityId),
          campusId: Number(campusId),
          academicUnitId: Number(academicUnitId),
          studyPlanId: Number(studyPlanId),
          entryYear: isEntryYearValid ? parsedEntryYear : null,
          carnet: carnet.trim() || null,
        }),
      });

      if (!response?.success) {
        throw new Error("No se pudo guardar el onboarding.");
      }

      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["appState"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboardStats", authUser.id] }),
      ]);
      void navigate({ to: "/schedule" });
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "No se pudo guardar el onboarding.");
    } finally {
      setIsSaving(false);
    }
  }, [
    academicUnitId,
    authUser,
    campusId,
    carnet,
    isCarnetValid,
    isEntryYearValid,
    navigate,
    parsedEntryYear,
    queryClient,
    studyPlanId,
    universityId,
  ]);

  const isNextDisabled =
    (step === 1 && !universityId) ||
    (step === 2 && !campusId) ||
    (step === 3 && !academicUnitId) ||
    (step === 4 && !studyPlanId);

  const currentStepError =
    step === 1
      ? "Selecciona una universidad."
      : step === 2
        ? "Selecciona una sede."
        : step === 3
          ? "Selecciona una carrera."
          : step === 4
            ? "Selecciona un plan de estudios."
            : null;

  const showUniversityError = showStepError && step === 1 && !universityId;
  const showCampusError = showStepError && step === 2 && !campusId;
  const showAcademicUnitError = showStepError && step === 3 && !academicUnitId;
  const showStudyPlanError = showStepError && step === 4 && !studyPlanId;

  const mainCampuses = useMemo(
    () => (campuses.data ?? []).filter((c) => c.main || String(c.id) === campusId),
    [campuses.data, campusId],
  );

  const selectedCampus = useMemo(
    () => mainCampuses.find((c) => String(c.id) === campusId) ?? null,
    [mainCampuses, campusId],
  );
  const selectedAcademicUnit = useMemo(
    () => (academicUnits.data ?? []).find((a) => String(a.id) === academicUnitId) ?? null,
    [academicUnits.data, academicUnitId],
  );
  const selectedStudyPlan = useMemo(
    () => (studyPlans.data ?? []).find((p) => String(p.id) === studyPlanId) ?? null,
    [studyPlans.data, studyPlanId],
  );

  const onboardingSteps: StepperStep[] = useMemo(
    () => [
      {
        id: "university",
        label: "Universidad",
        summary: selectedUniversity ? selectedUniversity.name : undefined,
        error: showUniversityError ? (currentStepError ?? undefined) : undefined,
        content: (
          <SearchableCombobox
            items={universities ?? []}
            value={selectedUniversity}
            onValueChange={(item) => {
              const value = item ? String(item.id) : "";
              setUniversityId(value);
              setCampusId("");
              setAcademicUnitId("");
              setStudyPlanId("");
              setCarnet("");
              setEntryYearDraft("");
              setShowStepError(false);
              if (value) {
                setStep(2);
              }
            }}
            itemToString={(item) => item.name}
            label="Universidad"
            ariaLabel={
              selectedUniversity
                ? `Universidad: ${selectedUniversity.name}`
                : "Selecciona una universidad"
            }
            placeholder="Selecciona una universidad"
            triggerClassName={cn(
              "!h-10 w-full justify-between text-sm font-normal",
              showUniversityError &&
                "border-destructive text-destructive ring-destructive/40 ring-1",
            )}
          />
        ),
      },
      {
        id: "campus",
        label: "Sede",
        summary: selectedCampus
          ? selectedCampus.code
            ? `${selectedCampus.code}: ${selectedCampus.name}`
            : selectedCampus.name
          : undefined,
        error: showCampusError ? (currentStepError ?? undefined) : undefined,
        content: (
          <SearchableCombobox
            items={mainCampuses}
            value={selectedCampus}
            onValueChange={(item) => {
              const value = item ? String(item.id) : "";
              setCampusId(value);
              setAcademicUnitId("");
              setStudyPlanId("");
              setShowStepError(false);
              if (value) {
                setStep(3);
              }
            }}
            itemToString={(item) => (item.code ? `${item.code}: ${item.name}` : item.name)}
            label="Sede"
            ariaLabel={
              selectedCampus
                ? `Sede: ${selectedCampus.code ? `${selectedCampus.code}: ${selectedCampus.name}` : selectedCampus.name}`
                : "Selecciona una sede"
            }
            placeholder="Selecciona una sede"
            triggerClassName={cn(
              "!h-10 w-full justify-between text-sm font-normal",
              showCampusError && "border-destructive text-destructive ring-destructive/40 ring-1",
            )}
          />
        ),
      },
      {
        id: "career",
        label: "Carrera",
        summary: selectedAcademicUnit
          ? selectedAcademicUnit.code
            ? `${selectedAcademicUnit.code}: ${selectedAcademicUnit.name}`
            : selectedAcademicUnit.name
          : undefined,
        error: showAcademicUnitError ? (currentStepError ?? undefined) : undefined,
        content: (
          <SearchableCombobox
            items={academicUnits.data ?? []}
            value={selectedAcademicUnit}
            onValueChange={(item) => {
              const value = item ? String(item.id) : "";
              setAcademicUnitId(value);
              setStudyPlanId("");
              setShowStepError(false);
              if (value) {
                setStep(4);
              }
            }}
            itemToString={(item) => (item.code ? `${item.code}: ${item.name}` : item.name)}
            label="Carrera"
            ariaLabel={
              selectedAcademicUnit
                ? `Carrera: ${selectedAcademicUnit.code ? `${selectedAcademicUnit.code}: ${selectedAcademicUnit.name}` : selectedAcademicUnit.name}`
                : "Selecciona una carrera"
            }
            placeholder="Selecciona una carrera"
            triggerClassName={cn(
              "!h-10 w-full justify-between text-sm font-normal",
              showAcademicUnitError &&
                "border-destructive text-destructive ring-destructive/40 ring-1",
            )}
          />
        ),
      },
      {
        id: "plan",
        label: "Plan de estudios",
        summary: selectedStudyPlan
          ? selectedStudyPlan.external_plan_id
            ? `${selectedStudyPlan.external_plan_id}: ${selectedStudyPlan.name}`
            : selectedStudyPlan.name
          : undefined,
        error: showStudyPlanError ? (currentStepError ?? undefined) : undefined,
        content: (
          <SearchableCombobox
            items={studyPlans.data ?? []}
            value={selectedStudyPlan}
            onValueChange={(item) => {
              const value = item ? String(item.id) : "";
              setStudyPlanId(value);
              setShowStepError(false);
              if (value) {
                setStep(5);
              }
            }}
            itemToString={(item) =>
              item.external_plan_id
                ? `${item.external_plan_id}: ${removePlanPrefixFromName(item.name, item.external_plan_id)}`
                : item.name
            }
            label="Plan"
            ariaLabel={
              selectedStudyPlan
                ? `Plan de estudios: ${selectedStudyPlan.external_plan_id ? `${selectedStudyPlan.external_plan_id}: ${removePlanPrefixFromName(selectedStudyPlan.name, selectedStudyPlan.external_plan_id)}` : selectedStudyPlan.name}`
                : "Selecciona un plan de estudios"
            }
            placeholder="Selecciona un plan de estudios"
            triggerClassName={cn(
              "!h-10 w-full justify-between text-sm font-normal",
              showStudyPlanError &&
                "border-destructive text-destructive ring-destructive/40 ring-1",
            )}
          />
        ),
      },
      {
        id: "carnet",
        label: identityConfig?.label ?? "Carnet",
        summary: carnet ? carnet : entryYearDraft ? entryYearDraft : undefined,
        content: (
          <div className="space-y-3">
            <div className="space-y-1.5">
              <label htmlFor="onboarding-carnet" className="text-sm font-medium">
                {identityConfig?.label ?? "Carnet"}{" "}
                <span className="text-muted-foreground font-normal">(opcional)</span>
              </label>
              <Input
                id="onboarding-carnet"
                value={carnet}
                onChange={(e) => {
                  setCarnet(e.target.value);
                  setShowStepError(false);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    void finishOnboarding();
                  }
                }}
                placeholder={
                  identityConfig?.example
                    ? `Ej: ${identityConfig.example}`
                    : "Tu número de carnet (opcional)"
                }
                pattern={identityConfig?.pattern ?? undefined}
                className="!h-10 w-full text-sm font-normal"
              />
              {carnet && !isCarnetValid ? (
                <p className="text-destructive text-xs">
                  El formato del carnet no coincide con el esperado
                  {identityConfig?.example ? ` (ej: ${identityConfig.example})` : ""}.
                </p>
              ) : null}
            </div>
            <div className="space-y-1.5">
              <label htmlFor="onboarding-entry-year" className="text-sm font-medium">
                {identityConfig?.entryYearLabel ?? "Año de ingreso"}{" "}
                <span className="text-muted-foreground font-normal">(opcional)</span>
              </label>
              <Input
                id="onboarding-entry-year"
                value={entryYearDraft}
                onChange={(e) => {
                  setEntryYearDraft(e.target.value.replace(/[^0-9]/g, ""));
                  setShowStepError(false);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    void finishOnboarding();
                  }
                }}
                placeholder="Ej: 2024"
                inputMode="numeric"
                className="!h-10 w-full text-sm font-normal"
              />
              {entryYearDraft && !isEntryYearValid ? (
                <p className="text-destructive text-xs">Ingresa un año válido.</p>
              ) : null}
            </div>
          </div>
        ),
      },
    ],
    [
      universities,
      selectedUniversity,
      showUniversityError,
      mainCampuses,
      selectedCampus,
      showCampusError,
      academicUnits.data,
      selectedAcademicUnit,
      showAcademicUnitError,
      studyPlans.data,
      selectedStudyPlan,
      showStudyPlanError,
      carnet,
      entryYearDraft,
      isCarnetValid,
      isEntryYearValid,
      identityConfig,
      currentStepError,
      finishOnboarding,
    ],
  );

  const isLoading = isAuthLoading;
  if (isLoading) {
    return (
      <div className="flex min-h-svh items-center justify-center">
        <Spinner className="text-muted-foreground size-6" />
      </div>
    );
  }

  return (
    <div className="bg-background text-foreground relative h-dvh overflow-hidden">
      <AuthPageBackdrop />
      <div className="relative grid h-full w-full grid-cols-1 lg:grid-cols-[1fr_minmax(440px,560px)]">
        <AuthLeftPanel />
        <main className="bg-card text-foreground relative flex h-full flex-col overflow-y-auto overscroll-contain">
          <div className="mx-auto flex min-h-full w-full max-w-md flex-1 flex-col px-6 pt-[max(1.5rem,env(safe-area-inset-top))] pb-[max(2rem,env(safe-area-inset-bottom))] lg:justify-center lg:py-10">
            <div className="mb-6 flex items-center justify-between gap-3">
              <h1 className="text-xl font-semibold tracking-tight md:text-2xl">Completar perfil</h1>
              <Tooltip>
                <TooltipTrigger
                  render={
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={skipForNow}
                      className="text-muted-foreground hover:text-foreground shrink-0 text-xs"
                    >
                      Saltar
                    </Button>
                  }
                />
                <TooltipContent>Se te volverá a preguntar en 24 horas</TooltipContent>
              </Tooltip>
            </div>

            {submitError ? (
              <Alert variant="destructive" className="mb-4">
                <AlertTitle>No se pudo guardar</AlertTitle>
                <AlertDescription>{submitError}</AlertDescription>
              </Alert>
            ) : null}

            <Stepper
              steps={onboardingSteps}
              current={step - 1}
              onStepSelect={(index) => {
                setStep(index + 1);
                setShowStepError(false);
              }}
              orientation="responsive"
              className="my-4"
            />

            <div className="mt-8 flex items-center justify-between">
              <Button
                variant="outline"
                onClick={prevStep}
                disabled={step === 1 || isSaving}
                className="!h-10 px-4 text-sm"
              >
                Anterior
              </Button>
              {step < TOTAL_STEPS ? (
                <Button onClick={nextStep} disabled={isNextDisabled} className="!h-10 px-5 text-sm">
                  Siguiente
                </Button>
              ) : (
                <Button
                  onClick={finishOnboarding}
                  loading={isSaving}
                  disabled={isSaving || !isCarnetValid || !isEntryYearValid}
                  className="!h-10 px-5 text-sm"
                >
                  Finalizar
                </Button>
              )}
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}
