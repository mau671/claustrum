import type { Dispatch, SetStateAction } from "react";

import { Flag01Icon, ThumbsDownIcon, ThumbsUpIcon } from "@hugeicons/core-free-icons";
import {
  columnVisibilityFeature,
  createColumnHelper,
  flexRender,
  rowPaginationFeature,
  tableFeatures,
  useTable,
} from "@tanstack/react-table";
import { useCallback, useMemo, useState, useSyncExternalStore } from "react";

import type {
  ProfessorReviewPublicRow,
  ProfessorReviewReportReason,
} from "@/lib/professor-reviews/types";

import { NumberedPagination } from "@/components/numbered-pagination";
import { ReviewComment } from "@/components/review-comment";
import { TurnstileWidget } from "@/components/turnstile-widget";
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
import { Icon } from "@/components/ui/icon";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { toast } from "@/components/ui/toast";
import { useIsMobile } from "@/hooks/use-mobile";
import { useSession } from "@/lib/auth/client";
import { getTurnstileSiteKey } from "@/lib/env/public";
import {
  useSetProfessorReviewReaction,
  useSubmitProfessorReviewReport,
} from "@/lib/hooks/use-professor-reviews";

const REPORT_REASONS: Array<{ value: ProfessorReviewReportReason; label: string }> = [
  { value: "spam", label: "Spam" },
  { value: "ofensivo", label: "Contenido ofensivo" },
  { value: "acoso", label: "Acoso" },
  { value: "datos_personales", label: "Datos personales" },
  { value: "falso_enganoso", label: "Contenido falso o engañoso" },
  { value: "otro", label: "Otro" },
];

function subscribeToMounted(): () => void {
  return () => {};
}

function useMounted(): boolean {
  return useSyncExternalStore(
    subscribeToMounted,
    () => true,
    () => false,
  );
}

function formatReviewDateLocal(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const day = date.getDate().toString().padStart(2, "0");
  const month = (date.getMonth() + 1).toString().padStart(2, "0");
  const year = date.getFullYear();
  return `${day}/${month}/${year}`;
}

function ReviewDate({ iso }: { iso: string }) {
  const mounted = useMounted();
  if (!mounted) {
    return <Skeleton className="inline-block h-4 w-16 align-middle" aria-hidden="true" />;
  }
  return <time dateTime={iso}>{formatReviewDateLocal(iso)}</time>;
}

function scoreLabel(score: number | null): string {
  if (score === null) return "-";
  return score.toFixed(1);
}

function attendanceLabel(attendance: boolean | null): string {
  return attendance ? "Obligatoria" : "No obligatoria";
}

function scoreColor(score: number | null): string {
  if (score === null) return "text-muted-foreground";
  if (score >= 8) return "text-green-600 dark:text-green-400";
  if (score >= 6) return "text-yellow-600 dark:text-yellow-400";
  return "text-red-600 dark:text-red-400";
}

type ReactionValue = "like" | "dislike";

function ReviewCourses({ review }: { review: ProfessorReviewPublicRow }) {
  return (
    <div className="min-w-0 space-y-1">
      {review.courses.map((course) => (
        <p
          key={`${review.review_id}-${course.id}`}
          className="min-w-0 font-semibold wrap-anywhere break-all"
        >
          {course.code}: {course.name}
        </p>
      ))}
    </div>
  );
}

function OptionalReviewDetails({ review }: { review: ProfessorReviewPublicRow }) {
  return (
    <div className="space-y-1 text-sm">
      {review.attendance_required !== null && (
        <p>
          <span className="font-semibold">Asistencia:</span>{" "}
          <span className="text-muted-foreground">
            {attendanceLabel(review.attendance_required)}
          </span>
        </p>
      )}
      {review.grade_received !== null && (
        <p>
          <span className="font-semibold">Calificación recibida:</span>{" "}
          <span className="text-muted-foreground">{review.grade_received}</span>
        </p>
      )}
      {review.engagement_level !== null && (
        <p>
          <span className="font-semibold">Interés en la clase:</span>{" "}
          <span className="text-muted-foreground">{review.engagement_level}</span>
        </p>
      )}
    </div>
  );
}

function ReviewScores({ review }: { review: ProfessorReviewPublicRow }) {
  return (
    <div className="space-y-2 px-4 pt-3">
      <ScoreRow label="Facilidad" score={review.ease_score} />
      <ScoreRow label="Calidad" score={review.quality_score} />
      {review.clarity_score !== null && <ScoreRow label="Claridad" score={review.clarity_score} />}
      {review.fairness_score !== null && (
        <ScoreRow label="Justicia" score={review.fairness_score} />
      )}
    </div>
  );
}

function ScoreRow({ label, score }: { label: string; score: number | null }) {
  return (
    <div className="flex items-center gap-2">
      <span
        className={
          "bg-muted inline-flex size-8 items-center justify-center rounded-md text-sm font-medium tabular-nums " +
          scoreColor(score)
        }
      >
        {scoreLabel(score)}
      </span>
      <span className="text-muted-foreground text-sm">{label}</span>
    </div>
  );
}

function ReviewActions({
  review,
  mobile = false,
  readOnly = false,
  disableReactions = false,
  onReaction,
  onReport,
}: {
  review: ProfessorReviewPublicRow;
  mobile?: boolean;
  readOnly?: boolean;
  disableReactions?: boolean;
  onReaction: (review: ProfessorReviewPublicRow, reaction: ReactionValue) => void;
  onReport: (review: ProfessorReviewPublicRow) => void;
}) {
  const isLiked = review.my_reaction === "like";
  const isDisliked = review.my_reaction === "dislike";
  const isReactionDisabled = readOnly || disableReactions;

  return (
    <div
      className={
        mobile
          ? "flex items-center justify-end gap-2 pt-2"
          : "absolute right-4 bottom-5 flex items-center justify-end gap-2"
      }
    >
      <button
        type="button"
        aria-label={isLiked ? "Quitar me gusta" : "Me gusta"}
        aria-pressed={isLiked}
        disabled={isReactionDisabled}
        onClick={() => onReaction(review, "like")}
        className={[
          "inline-flex items-center gap-1 rounded-md px-2 py-1 text-green-600 transition-colors hover:bg-green-100 disabled:pointer-events-none disabled:opacity-50 dark:text-green-400 dark:hover:bg-green-950",
          isLiked ? "bg-green-100 dark:bg-green-950" : "",
        ].join(" ")}
      >
        <Icon icon={ThumbsUpIcon} size={16} className="size-4" />
        <span className="text-xs tabular-nums">{review.like_count}</span>
      </button>
      <button
        type="button"
        aria-label={isDisliked ? "Quitar no me gusta" : "No me gusta"}
        aria-pressed={isDisliked}
        disabled={isReactionDisabled}
        onClick={() => onReaction(review, "dislike")}
        className={[
          "inline-flex items-center gap-1 rounded-md px-2 py-1 text-red-600 transition-colors hover:bg-red-100 disabled:pointer-events-none disabled:opacity-50 dark:text-red-400 dark:hover:bg-red-950",
          isDisliked ? "bg-red-100 dark:bg-red-950" : "",
        ].join(" ")}
      >
        <Icon icon={ThumbsDownIcon} size={16} className="size-4" />
        <span className="text-xs tabular-nums">{review.dislike_count}</span>
      </button>
      <div className="bg-border mx-1 h-4 w-px" />
      <button
        type="button"
        disabled={readOnly}
        onClick={() => onReport(review)}
        className="text-muted-foreground hover:bg-muted inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs transition-colors disabled:pointer-events-none disabled:opacity-50"
      >
        <Icon icon={Flag01Icon} size={14} className="size-3.5" />
        Reportar
      </button>
    </div>
  );
}

const reviewsTableFeatures = tableFeatures({
  columnVisibilityFeature,
  rowPaginationFeature,
});

const columnHelper = createColumnHelper<typeof reviewsTableFeatures, ProfessorReviewPublicRow>();

function getColumns(
  onReaction: (review: ProfessorReviewPublicRow, reaction: ReactionValue) => void,
  onReport: (review: ProfessorReviewPublicRow) => void,
  readOnly: boolean,
  disableReactions: boolean,
) {
  return [
    columnHelper.display({
      id: "scores",
      header: "Calificación",
      cell: ({ row }) => (
        <div className="pb-5">
          <div className="flex h-10 items-center px-4">
            <div className="text-muted-foreground text-sm">
              <ReviewDate iso={row.original.created_at} />
            </div>
          </div>
          <Separator className="w-full" />
          <ReviewScores review={row.original} />
        </div>
      ),
    }),
    columnHelper.display({
      id: "course",
      header: "Curso",
      cell: ({ row }) => (
        <div className="px-4">
          <ReviewCourses review={row.original} />
          <div className="h-3" />
          <OptionalReviewDetails review={row.original} />
        </div>
      ),
    }),
    columnHelper.display({
      id: "tags-comment",
      header: "Comentario",
      cell: ({ row }) => (
        <div className="h-full max-w-full min-w-0 px-4 pb-12">
          <div className="min-w-0 space-y-2">
            {row.original.tags.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {row.original.tags.map((tag) => (
                  <Badge key={tag} variant="secondary">
                    {tag}
                  </Badge>
                ))}
              </div>
            )}
            <p className="max-w-full min-w-0 overflow-hidden wrap-anywhere break-all">
              <ReviewComment comment={row.original.comment} />
            </p>
          </div>
          <ReviewActions
            review={row.original}
            readOnly={readOnly}
            disableReactions={disableReactions}
            onReaction={onReaction}
            onReport={onReport}
          />
        </div>
      ),
    }),
  ];
}

type ProfessorReviewsListProps = {
  reviewRows: ProfessorReviewPublicRow[];
  isLoading: boolean;
  isFetching: boolean;
  page: number;
  totalCount?: number;
  totalPages: number;
  hasMore: boolean;
  onPageChange: Dispatch<SetStateAction<number>> | ((page: number) => void);
  pageSize?: number;
  firstRow?: number;
  lastRow?: number;
  onPageSizeChange?: Dispatch<SetStateAction<number>> | ((size: number) => void);
  showPagination?: boolean;
  frameless?: boolean;
  readOnly?: boolean;
  activeCourseLabels?: string[];
};

export function ProfessorReviewsList({
  reviewRows,
  isLoading,
  isFetching,
  page,
  pageSize = 10,
  totalCount: _totalCount,
  totalPages,
  hasMore,
  onPageChange,
  showPagination = true,
  frameless = false,
  readOnly = false,
  activeCourseLabels = [],
}: ProfessorReviewsListProps) {
  const isMobile = useIsMobile();
  const reactionMutation = useSetProfessorReviewReaction();
  const reportMutation = useSubmitProfessorReviewReport();
  const turnstileSiteKey = getTurnstileSiteKey();
  const { data: session } = useSession();
  const [reviewToReport, setReviewToReport] = useState<ProfessorReviewPublicRow | null>(null);
  const [reportReason, setReportReason] = useState<ProfessorReviewReportReason>("spam");
  const [reportDescription, setReportDescription] = useState("");
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);

  const disableReactions = readOnly || !session?.session;

  const handleReaction = useCallback(
    (review: ProfessorReviewPublicRow, reaction: ReactionValue) => {
      if (disableReactions) return;

      reactionMutation.mutate(
        {
          reviewId: review.review_id,
          reaction: review.my_reaction === reaction ? null : reaction,
        },
        {
          onError: (error) => {
            toast.error(error instanceof Error ? error.message : "No se pudo guardar tu reacción");
          },
        },
      );
    },
    [disableReactions, reactionMutation],
  );

  const openReportDialog = useCallback(
    (review: ProfessorReviewPublicRow) => {
      if (readOnly) return;

      setReviewToReport(review);
      setReportReason("spam");
      setReportDescription("");
      setTurnstileToken(null);
    },
    [readOnly],
  );

  async function submitReport() {
    if (!reviewToReport) return;
    if (!turnstileToken) {
      toast.error("Completa la verificación anti-spam para reportar");
      return;
    }
    if (reportReason === "otro" && reportDescription.trim().length === 0) {
      toast.error("Describe el motivo cuando eliges 'Otro'");
      return;
    }

    try {
      await reportMutation.mutateAsync({
        reviewId: reviewToReport.review_id,
        reason: reportReason,
        description: reportDescription,
        turnstileToken,
      });
      toast.success("Reporte enviado", {
        description: "Nuestro equipo lo revisará a la mayor brevedad",
      });
      setReviewToReport(null);
      setTurnstileToken(null);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "No se pudo enviar el reporte");
    }
  }

  const columns = useMemo(
    () => getColumns(handleReaction, openReportDialog, readOnly, disableReactions),
    [disableReactions, handleReaction, openReportDialog, readOnly],
  );

  const table = useTable({
    features: reviewsTableFeatures,
    data: reviewRows,
    columns,
    manualPagination: true,
    pageCount: totalPages,
    state: {
      pagination: {
        pageIndex: page,
        pageSize,
      },
    },
  });

  return (
    <div className="space-y-4">
      {isLoading && reviewRows.length === 0 ? (
        <div className="text-muted-foreground text-sm">Cargando reseñas…</div>
      ) : reviewRows.length === 0 ? (
        <div className="text-muted-foreground text-sm">
          {activeCourseLabels.length === 1
            ? `Aún no hay reseñas de ${activeCourseLabels[0]} para este profesor.`
            : activeCourseLabels.length > 1
              ? "Aún no hay reseñas para los cursos seleccionados."
              : "Aún no hay reseñas para este profesor."}
        </div>
      ) : (
        <>
          <div className={frameless ? "md:hidden" : "bg-card rounded-xl border md:hidden"}>
            <div className="divide-y">
              {reviewRows.map((review) => (
                <article key={review.review_id}>
                  <section className="bg-muted/30">
                    <div className="flex h-14 items-center px-4">
                      <div className="text-muted-foreground text-sm leading-none">
                        <ReviewDate iso={review.created_at} />
                      </div>
                    </div>
                    <div className="border-border border-t" />
                    <div className="pb-4">
                      <ReviewScores review={review} />
                    </div>
                  </section>

                  <div className="border-border border-t" />

                  <section className="p-4">
                    <ReviewCourses review={review} />
                    <div className="h-3" />
                    <OptionalReviewDetails review={review} />
                  </section>

                  <div className="border-border border-t" />

                  <section className="min-w-0 p-4">
                    <div className="min-w-0 space-y-2">
                      {review.tags.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {review.tags.map((tag) => (
                            <Badge key={`${review.review_id}-${tag}`} variant="secondary">
                              {tag}
                            </Badge>
                          ))}
                        </div>
                      ) : null}
                      <p className="max-w-full min-w-0 overflow-hidden wrap-anywhere break-all">
                        <ReviewComment comment={review.comment} />
                      </p>
                    </div>
                    <ReviewActions
                      review={review}
                      mobile
                      readOnly={readOnly}
                      disableReactions={disableReactions}
                      onReaction={handleReaction}
                      onReport={openReportDialog}
                    />
                  </section>
                </article>
              ))}
            </div>
          </div>

          <div
            className={
              frameless
                ? "hidden md:block"
                : "bg-card hidden overflow-hidden rounded-xl border md:block"
            }
          >
            <table className="w-full table-fixed">
              <thead>
                {table.getHeaderGroups().map((headerGroup) => (
                  <tr key={headerGroup.id}>
                    {headerGroup.headers.map((header) => (
                      <th
                        key={header.id}
                        className="text-muted-foreground border-b px-4 py-3 text-left text-sm font-semibold uppercase"
                        style={
                          header.column.id === "scores"
                            ? { width: "20%" }
                            : header.column.id === "course"
                              ? { width: "30%" }
                              : { width: "50%" }
                        }
                      >
                        {flexRender(header.column.columnDef.header, header.getContext())}
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((row, index) => (
                  <tr
                    key={row.id}
                    className={index !== table.getRowModel().rows.length - 1 ? "border-b" : ""}
                  >
                    {row.getVisibleCells().map((cell, cellIndex) => (
                      <td
                        key={cell.id}
                        className={[
                          cell.column.id === "scores"
                            ? "bg-muted/30 pt-0 align-top"
                            : "py-5 align-top",
                          cell.column.id === "tags-comment" ? "relative" : "",
                          cellIndex !== row.getVisibleCells().length - 1 ? "border-r" : "",
                        ]
                          .filter(Boolean)
                          .join(" ")}
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {showPagination && (
        <div className="flex justify-center p-2 sm:px-4 sm:py-3">
          <NumberedPagination
            page={page}
            totalPages={totalPages}
            hasMore={hasMore}
            isFetching={isFetching}
            onPageChange={onPageChange}
          />
        </div>
      )}

      {isMobile ? (
        <Sheet
          open={reviewToReport !== null}
          onOpenChange={(open) => {
            if (!open) {
              setReviewToReport(null);
              setTurnstileToken(null);
            }
          }}
        >
          <SheetContent
            side="bottom"
            className="grid max-h-[90vh] grid-rows-[auto_minmax(0,1fr)] gap-0 p-0"
            initialFocus={false}
          >
            <SheetHeader className="px-4 pt-4 pb-2 text-left">
              <SheetTitle>Reportar reseña</SheetTitle>
              <SheetDescription>Reporte anónimo para revisión de moderación.</SheetDescription>
            </SheetHeader>

            <div className="min-h-0 space-y-4 overflow-y-auto px-4 pb-4">
              <div className="space-y-2">
                <p className="text-sm font-medium">Motivo</p>
                <Select
                  items={REPORT_REASONS}
                  value={reportReason}
                  onValueChange={(value) => setReportReason(value as ProfessorReviewReportReason)}
                >
                  <SelectTrigger>
                    <SelectValue placeholder="Selecciona un motivo" />
                  </SelectTrigger>
                  <SelectContent>
                    {REPORT_REASONS.map((reason) => (
                      <SelectItem key={reason.value} value={reason.value}>
                        {reason.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-2">
                <p className="text-sm font-medium">
                  {reportReason === "otro" ? "Descripción" : "Descripción (opcional)"}
                </p>
                <Textarea
                  value={reportDescription}
                  onChange={(event) => setReportDescription(event.target.value)}
                  placeholder={
                    reportReason === "otro"
                      ? "Describe el motivo del reporte"
                      : "Contexto adicional para moderación"
                  }
                />
              </div>

              {turnstileSiteKey ? (
                <TurnstileWidget
                  siteKey={turnstileSiteKey}
                  options={{ language: "es", size: "flexible", appearance: "interaction-only" }}
                  onSuccess={(token) => setTurnstileToken(token)}
                  onError={() => setTurnstileToken(null)}
                  onExpire={() => setTurnstileToken(null)}
                />
              ) : (
                <p className="text-muted-foreground text-xs">
                  Turnstile no está configurado. Define VITE_TURNSTILE_SITE_KEY para habilitar
                  reportes.
                </p>
              )}

              <div className="flex justify-end">
                <Button
                  className="w-full sm:w-auto"
                  onClick={() => void submitReport()}
                  disabled={
                    !turnstileSiteKey ||
                    reportMutation.isPending ||
                    (reportReason === "otro" && reportDescription.trim().length === 0)
                  }
                >
                  Enviar reporte
                </Button>
              </div>
            </div>
          </SheetContent>
        </Sheet>
      ) : (
        <Dialog
          open={reviewToReport !== null}
          onOpenChange={(open) => {
            if (!open) {
              setReviewToReport(null);
              setTurnstileToken(null);
            }
          }}
        >
          <DialogContent initialFocus={false}>
            <DialogHeader>
              <DialogTitle>Reportar reseña</DialogTitle>
              <DialogDescription>Reporte anónimo para revisión de moderación.</DialogDescription>
            </DialogHeader>

            <div className="space-y-3">
              <div className="space-y-1">
                <p className="text-sm font-medium">Motivo</p>
                <Select
                  items={REPORT_REASONS}
                  value={reportReason}
                  onValueChange={(value) => setReportReason(value as ProfessorReviewReportReason)}
                >
                  <SelectTrigger>
                    <SelectValue placeholder="Selecciona un motivo" />
                  </SelectTrigger>
                  <SelectContent>
                    {REPORT_REASONS.map((reason) => (
                      <SelectItem key={reason.value} value={reason.value}>
                        {reason.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-1">
                <p className="text-sm font-medium">
                  {reportReason === "otro" ? "Descripción" : "Descripción (opcional)"}
                </p>
                <Textarea
                  value={reportDescription}
                  onChange={(event) => setReportDescription(event.target.value)}
                  placeholder={
                    reportReason === "otro"
                      ? "Describe el motivo del reporte"
                      : "Contexto adicional para moderación"
                  }
                />
              </div>

              {turnstileSiteKey ? (
                <TurnstileWidget
                  siteKey={turnstileSiteKey}
                  options={{ language: "es", size: "flexible", appearance: "interaction-only" }}
                  onSuccess={(token) => setTurnstileToken(token)}
                  onError={() => setTurnstileToken(null)}
                  onExpire={() => setTurnstileToken(null)}
                />
              ) : (
                <p className="text-muted-foreground text-xs">
                  Turnstile no está configurado. Define VITE_TURNSTILE_SITE_KEY para habilitar
                  reportes.
                </p>
              )}
            </div>

            <DialogFooter>
              <Button
                onClick={() => void submitReport()}
                disabled={
                  !turnstileSiteKey ||
                  !turnstileToken ||
                  reportMutation.isPending ||
                  (reportReason === "otro" && reportDescription.trim().length === 0)
                }
              >
                Enviar reporte
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}
