"use client";

import type React from "react";

import { ArrowUpRight01Icon } from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";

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
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain pr-1">
        {summaryQuery.isLoading ? (
          <div className="flex flex-col gap-1.5" aria-hidden="true">
            {Array.from({ length: 6 }, (_, index) => (
              <Skeleton
                key={index}
                className={cn("h-3", index === 5 ? "w-1/2" : index % 3 === 2 ? "w-4/5" : "w-full")}
              />
            ))}
          </div>
        ) : summary ? (
          <FormattedSummary summary={summary} />
        ) : (
          <p className="text-muted-foreground text-xs">
            Este profesor todavía no tiene un resumen de reseñas.
          </p>
        )}
      </div>

      <div className="flex shrink-0 justify-end">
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
          <HugeiconsIcon
            icon={ArrowUpRight01Icon}
            size={12}
            className="size-3"
            aria-hidden="true"
          />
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
  const [side, setSide] = useState<"top" | "bottom">("top");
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

  const updateSide = (element: HTMLElement) => {
    const rect = element.getBoundingClientRect();
    const spaceAbove = rect.top;
    const spaceBelow = window.innerHeight - rect.bottom;
    setSide(spaceAbove >= 240 || spaceAbove >= spaceBelow ? "top" : "bottom");
  };

  return (
    <PreviewCard onOpenChange={(open) => onPreviewOpenChange?.(open)}>
      <PreviewCardTrigger
        delay={200}
        closeDelay={150}
        onClick={(event) => event.stopPropagation()}
        onPointerDown={(event) => {
          event.stopPropagation();
          updateSide(event.currentTarget);
        }}
        onPointerEnter={(event) => {
          prefetchSummary();
          updateSide(event.currentTarget);
        }}
        onFocus={(event) => {
          prefetchSummary();
          updateSide(event.currentTarget);
        }}
        render={
          <button
            type="button"
            aria-label={`Calificación de ${professorName}: ${formattedScore} de 10. Ver resumen y reseñas`}
            className={cn(
              badgeVariants({ variant: ratingVariant(score), size: "sm" }),
              "cursor-help px-1.5 tabular-nums",
              isSelected && "opacity-90",
            )}
          />
        }
      >
        {formattedScore}
      </PreviewCardTrigger>
      <PreviewCardPopup side={side} align="start" className="p-3">
        <ProfessorPreviewContent professorId={professorIdText} />
      </PreviewCardPopup>
    </PreviewCard>
  );
}
