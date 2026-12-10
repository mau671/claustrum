"use client";

import type React from "react";

import { StarIcon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import type { ProfessorRatingRow } from "@/lib/professor-reviews/types";

import { FormattedSummary } from "@/components/formatted-summary";
import { badgeVariants } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { PreviewCard, PreviewCardPopup, PreviewCardTrigger } from "@/components/ui/preview-card";
import { Skeleton } from "@/components/ui/skeleton";
import { useProfessorReviewSummary } from "@/lib/hooks/use-professor-reviews";
import { getProfessorReviewSummary } from "@/lib/professor-reviews/api";
import { cn } from "@/lib/utils";

function ratingVariant(score: number): "success" | "warning" | "error" {
  if (score >= 8) return "success";
  if (score >= 6) return "warning";
  return "error";
}

function ProfessorPreviewContent({ professorId }: { professorId: string }) {
  const summaryQuery = useProfessorReviewSummary(professorId);
  const summary = summaryQuery.data?.community_summary?.summary ?? null;

  return (
    <div className="flex flex-col gap-2.5">
      {summaryQuery.isLoading ? (
        <div className="flex flex-col gap-1.5" aria-hidden="true">
          <Skeleton className="h-3 w-full" />
          <Skeleton className="h-3 w-11/12" />
          <Skeleton className="h-3 w-4/5" />
        </div>
      ) : summary ? (
        <div className="max-h-56 overflow-y-auto overscroll-contain pr-1">
          <FormattedSummary summary={summary} />
        </div>
      ) : (
        <p className="text-muted-foreground text-xs">
          Este profesor todavía no tiene un resumen de reseñas.
        </p>
      )}

      <div className="border-border/70 flex justify-end border-t pt-2">
        <Button
          variant="ghost"
          size="xs"
          className="text-foreground"
          render={
            <Link
              to="/professors/$professorId"
              params={{ professorId }}
              preload="intent"
              onClick={(event) => event.stopPropagation()}
            />
          }
        >
          Ver todas las reseñas
        </Button>
      </div>
    </div>
  );
}

export function ProfessorRatingBadge({
  professorId,
  professorName,
  rating,
  isSelected = false,
  onPreviewOpenChange,
}: {
  professorId: number | null;
  professorName: string;
  rating?: ProfessorRatingRow;
  isSelected?: boolean;
  onPreviewOpenChange?: (open: boolean) => void;
}): React.ReactElement | null {
  const queryClient = useQueryClient();
  const score = rating?.average_overall_score ?? null;

  if (professorId === null || !rating || score === null || rating.approved_review_count <= 0) {
    return null;
  }

  const professorIdText = String(professorId);
  const formattedScore = score.toFixed(1);

  const prefetchSummary = () => {
    void queryClient.prefetchQuery({
      queryKey: ["professorReviewSummary", professorIdText],
      queryFn: () => getProfessorReviewSummary(professorIdText),
    });
  };

  return (
    <PreviewCard onOpenChange={(open) => onPreviewOpenChange?.(open)}>
      <PreviewCardTrigger
        delay={200}
        closeDelay={150}
        onClick={(event) => event.stopPropagation()}
        onPointerDown={(event) => event.stopPropagation()}
        onPointerEnter={prefetchSummary}
        onFocus={prefetchSummary}
        render={
          <button
            type="button"
            aria-label={`Calificación de ${professorName}: ${formattedScore} de 10. Ver resumen y reseñas`}
            className={cn(
              badgeVariants({ variant: ratingVariant(score), size: "sm" }),
              "cursor-help gap-0.5 px-1.5 tabular-nums",
              isSelected && "opacity-90",
            )}
          />
        }
      >
        <HugeiconsIcon icon={StarIcon} size={10} className="size-2.5" aria-hidden="true" />
        {formattedScore}
      </PreviewCardTrigger>
      <PreviewCardPopup side="top" align="start" className="p-3">
        <ProfessorPreviewContent professorId={professorIdText} />
      </PreviewCardPopup>
    </PreviewCard>
  );
}
