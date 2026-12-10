import {
  ArrowDown01Icon,
  Clock01Icon,
  UserIcon,
  UserMultiple02Icon,
} from "@hugeicons/core-free-icons";
import { HugeiconsIcon } from "@hugeicons/react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useMemo, useCallback, memo, useRef, useState } from "react";

import type { ProfessorRatingRow } from "@/lib/professor-reviews/types";
import type { ScheduleCourse, ScheduleGroup } from "@/lib/types";

import { colorOptions } from "@/components/calendar/calendar-tailwind-classes";
import { ProfessorRatingBadge } from "@/components/professor-rating-badge";
import { Badge } from "@/components/ui/badge";
import { Card, CardPanel } from "@/components/ui/card";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Frame, FrameHeader, FrameTitle } from "@/components/ui/frame";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { getGroupId } from "@/lib/calendar-utils";
import { usePrefetchProfessorSummary } from "@/lib/hooks/use-professor-reviews";
import { cn } from "@/lib/utils";

type SelectedGroups = Set<string>;

const WEEKDAYS = [
  "Domingo",
  "Lunes",
  "Martes",
  "Miércoles",
  "Jueves",
  "Viernes",
  "Sábado",
  "Domingo",
];
const WEEKDAYS_SHORT = ["Dom", "Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];

function normalizeSearchText(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

const TruncatableText = ({ text }: { text: string }) => {
  const textRef = useRef<HTMLDivElement>(null);
  const [isTruncated, setIsTruncated] = useState(false);
  const [isOpen, setIsOpen] = useState(false);

  const handlePointerEnter = () => {
    const el = textRef.current;
    if (el) {
      setIsTruncated(el.scrollWidth > el.clientWidth);
    }
  };

  return (
    <Tooltip open={isOpen && isTruncated} onOpenChange={setIsOpen}>
      <TooltipTrigger
        render={
          <div
            ref={textRef}
            onPointerEnter={handlePointerEnter}
            className={cn("w-full truncate", isTruncated && "cursor-help")}
          />
        }
      >
        {text}
      </TooltipTrigger>
      <TooltipContent side="top" align="start">
        {text}
      </TooltipContent>
    </Tooltip>
  );
};

const formatWeekday = (weekday: number): string => WEEKDAYS[weekday] || "";
const formatWeekdayShort = (weekday: number): string => WEEKDAYS_SHORT[weekday] || "";

const formatTime = (time: string): string => {
  const [hours, minutes] = time.split(":");
  return `${hours.padStart(2, "0")}:${minutes}`;
};

const formatClassroom = (classroom: string | null | undefined): string | null => {
  if (!classroom) return null;
  const normalized = classroom.trim();
  if (!normalized) return null;
  if (normalized.toLowerCase().includes("no disponible")) return null;
  return normalized;
};

const COLOR_STYLE_MAP: Record<string, { bg: string; border: string; text: string }> = {
  blue: {
    bg: "bg-blue-100 dark:bg-blue-900/30",
    border: "border-blue-200 dark:border-blue-800",
    text: "text-blue-500",
  },
  emerald: {
    bg: "bg-emerald-100 dark:bg-emerald-900/30",
    border: "border-emerald-200 dark:border-emerald-800",
    text: "text-emerald-500",
  },
  yellow: {
    bg: "bg-yellow-100 dark:bg-yellow-900/30",
    border: "border-yellow-200 dark:border-yellow-800",
    text: "text-yellow-500",
  },
  red: {
    bg: "bg-red-100 dark:bg-red-900/30",
    border: "border-red-200 dark:border-red-800",
    text: "text-red-500",
  },
  orange: {
    bg: "bg-orange-100 dark:bg-orange-900/30",
    border: "border-orange-200 dark:border-orange-800",
    text: "text-orange-500",
  },
  fuchsia: {
    bg: "bg-fuchsia-100 dark:bg-fuchsia-900/30",
    border: "border-fuchsia-200 dark:border-fuchsia-800",
    text: "text-fuchsia-500",
  },
  violet: {
    bg: "bg-violet-100 dark:bg-violet-900/30",
    border: "border-violet-200 dark:border-violet-800",
    text: "text-violet-500",
  },
  slate: {
    bg: "bg-slate-100 dark:bg-slate-800/50",
    border: "border-slate-200 dark:border-slate-700",
    text: "text-slate-500",
  },
};

import { CourseListSkeleton } from "@/components/schedule/schedule-skeletons";

const getColorStyles = (color: string) => COLOR_STYLE_MAP[color] || COLOR_STYLE_MAP.blue;

interface CourseListProps {
  courses: ScheduleCourse[];
  selectedGroups: SelectedGroups;
  onSelectionChange: (selectedGroups: SelectedGroups) => void;
  campusById?: Map<number, { code: string; name: string }>;
  showCampus?: boolean;
  viewMode?: "card" | "table";
  courseColors?: Map<string, string>;
  professorRatings?: Map<string, ProfessorRatingRow>;
  searchQuery?: string;
  isLoading?: boolean;
}

interface GroupView {
  group: ScheduleGroup;
  groupId: string;
  campusCode: string | null;
  campusName: string | null;
  meetingViews: Array<{ id: string; label: string; shortLabel: string; classroom: string | null }>;
  sharedClassroom: string | null;
  professors: Array<{ id: number | null; name: string }>;
}

interface CourseViewData {
  course: ScheduleCourse;
  groupViews: GroupView[];
}

function createGroupView(
  course: ScheduleCourse,
  group: ScheduleGroup,
  showCampus: boolean,
  campusById?: Map<number, { code: string; name: string }>,
): GroupView {
  const campusId = group.campus_id ?? course.campus_id ?? null;
  const groupId = getGroupId(course.course_code, group.group_number);
  const campusData = showCampus && campusId ? campusById?.get(campusId) : null;
  const campusCode = campusData
    ? campusData.code
    : showCampus && campusId
      ? `Sede ${campusId}`
      : null;
  const campusName = campusData ? campusData.name : null;

  const meetings = group.meetings ?? [];
  const professors = group.professors?.length
    ? group.professors
    : [{ id: null, name: "Sin asignar" }];
  const meetingViews = meetings.map((session, idx) => {
    const classroom = formatClassroom(session.classroom);
    const label = `${formatWeekday(session.weekday)} ${formatTime(session.starts_at)}-${formatTime(session.ends_at)}`;
    return {
      id: `${groupId}-${idx}`,
      label,
      shortLabel: `${formatWeekdayShort(session.weekday)} ${formatTime(session.starts_at)}-${formatTime(session.ends_at)}`,
      classroom,
    };
  });

  const classrooms = meetingViews.map((meeting) => meeting.classroom);
  const sharedClassroom =
    meetings.length > 0 &&
    classrooms.every((classroom): classroom is string => classroom !== null) &&
    classrooms.every((classroom) => classroom === classrooms[0])
      ? classrooms[0]
      : null;

  return {
    group,
    groupId,
    campusCode,
    campusName,
    meetingViews,
    sharedClassroom,
    professors,
  };
}

function createCourseViewData(
  course: ScheduleCourse,
  showCampus: boolean,
  campusBy?: Map<number, { code: string; name: string }>,
): CourseViewData {
  const uniqueGroups = new Map<string, ScheduleGroup>();
  for (const group of course.groups ?? []) {
    const groupKey = getGroupId(course.course_code, group.group_number);
    if (!uniqueGroups.has(groupKey)) {
      uniqueGroups.set(groupKey, group);
    }
  }

  const groupViews = Array.from(uniqueGroups.values()).map((g) =>
    createGroupView(course, g, showCampus, campusBy),
  );
  return { course, groupViews };
}

function calculateConflictMap(courses: ScheduleCourse[]): Map<string, Set<string>> {
  const map = new Map<string, Set<string>>();
  const allGroupsList: Array<{ course: ScheduleCourse; group: ScheduleGroup }> = [];

  courses.forEach((course) => {
    if (!course.groups) return;
    course.groups.forEach((group) => {
      allGroupsList.push({ course, group });
    });
  });

  const length = allGroupsList.length;
  for (let i = 0; i < length; i++) {
    const { course: course1, group: group1 } = allGroupsList[i];
    const id1 = getGroupId(course1.course_code, group1.group_number);
    const meetings1 = group1.meetings;

    if (!meetings1) continue;

    for (let j = i + 1; j < length; j++) {
      const { course: course2, group: group2 } = allGroupsList[j];
      const meetings2 = group2.meetings;

      if (!meetings2) continue;

      const id2 = getGroupId(course2.course_code, group2.group_number);

      for (const s1 of meetings1) {
        for (const s2 of meetings2) {
          if (s1.weekday !== s2.weekday) continue;
          if (s1.starts_at < s2.ends_at && s1.ends_at > s2.starts_at) {
            if (!map.has(id1)) map.set(id1, new Set());
            if (!map.has(id2)) map.set(id2, new Set());
            map.get(id1)!.add(id2);
            map.get(id2)!.add(id1);
            break;
          }
        }
      }
    }
  }

  return map;
}

export interface ConflictReason {
  courseCode: string;
  courseName: string;
  groupNumber: number;
  campusLabel: string | null;
}

function createGroupLabelMap(
  courses: ScheduleCourse[],
  showCampus: boolean,
  campusById?: Map<number, { code: string; name: string }>,
): Map<string, ConflictReason> {
  const map = new Map<string, ConflictReason>();

  courses.forEach((course) => {
    course.groups?.forEach((group) => {
      const groupId = getGroupId(course.course_code, group.group_number);
      const campusId = group.campus_id ?? course.campus_id ?? null;
      const campusData = showCampus && campusId ? campusById?.get(campusId) : null;
      const campusLabel = campusData
        ? campusData.name
        : showCampus && campusId
          ? `Sede ${campusId}`
          : null;

      map.set(groupId, {
        courseCode: course.course_code,
        courseName: course.course_name,
        groupNumber: group.group_number,
        campusLabel,
      });
    });
  });

  return map;
}

function createConflictReasons(
  selectedGroups: SelectedGroups,
  conflictMap: Map<string, Set<string>>,
  courses: ScheduleCourse[],
  showCampus: boolean,
  campusById?: Map<number, { code: string; name: string }>,
): { conflictReasons: Map<string, ConflictReason[]>; disabledSet: Set<string> } {
  const conflictReasons = new Map<string, ConflictReason[]>();
  const disabledSet = new Set<string>();
  const groupLabelsById = createGroupLabelMap(courses, showCampus, campusById);

  selectedGroups.forEach((selectedId) => {
    const conflicts = conflictMap.get(selectedId);
    if (!conflicts) return;

    const label = groupLabelsById.get(selectedId);
    if (!label) return;

    conflicts.forEach((conflictId) => {
      if (selectedGroups.has(conflictId)) return;
      disabledSet.add(conflictId);

      const existing = conflictReasons.get(conflictId) ?? [];
      conflictReasons.set(conflictId, [...existing, label]);
    });
  });

  return { conflictReasons, disabledSet };
}

export default function CourseList({
  courses,
  selectedGroups,
  onSelectionChange,
  campusById,
  showCampus = false,
  viewMode = "card",
  courseColors: courseColorsProp,
  professorRatings,
  searchQuery = "",
  isLoading = false,
}: CourseListProps) {
  const courseColors = useMemo(() => {
    if (courseColorsProp) return courseColorsProp;
    const map = new Map<string, string>();
    courses.forEach((course, index) => {
      const color = colorOptions[index % colorOptions.length].value;
      map.set(course.course_code, color);
    });
    return map;
  }, [courses, courseColorsProp]);

  const courseColorStyles = useMemo(() => {
    const map = new Map<string, { bg: string; border: string; text: string }>();
    courses.forEach((course) => {
      const color = courseColors.get(course.course_code) || "blue";
      map.set(course.course_code, getColorStyles(color));
    });
    return map;
  }, [courses, courseColors]);

  const viewData = useMemo(() => {
    return courses.map((course) => createCourseViewData(course, showCampus, campusById));
  }, [courses, showCampus, campusById]);

  const filteredViewData = useMemo(() => {
    if (!searchQuery.trim()) return viewData;
    const query = normalizeSearchText(searchQuery);
    return viewData.filter((data) => {
      return (
        normalizeSearchText(data.course.course_code).includes(query) ||
        normalizeSearchText(data.course.course_name).includes(query)
      );
    });
  }, [viewData, searchQuery]);

  const conflictMap = useMemo(() => {
    return calculateConflictMap(courses);
  }, [courses]);

  const { conflictReasons, disabledSet } = useMemo(() => {
    return createConflictReasons(selectedGroups, conflictMap, courses, showCampus, campusById);
  }, [selectedGroups, conflictMap, courses, showCampus, campusById]);

  const handleGroupToggle = useCallback(
    (courseCode: string, groupNumber: number) => {
      const groupId = getGroupId(courseCode, groupNumber);
      const newSelection = new Set(selectedGroups);

      if (newSelection.has(groupId)) {
        newSelection.delete(groupId);
      } else {
        newSelection.forEach((selectedId) => {
          const [selectedCourseCode] = selectedId.split("-");
          if (selectedCourseCode === courseCode) {
            newSelection.delete(selectedId);
          }
        });
        newSelection.add(groupId);
      }

      onSelectionChange(newSelection);
    },
    [onSelectionChange, selectedGroups],
  );

  const [viewportEl, setViewportEl] = useState<HTMLDivElement | null>(null);
  const handleViewportRef = useCallback((node: HTMLDivElement | null) => {
    setViewportEl(node);
  }, []);

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex-1 overflow-hidden">
        <ScrollArea
          fade="auto"
          viewportRef={handleViewportRef}
          className="h-full w-full [&_[data-slot=scroll-area-content]]:block [&_[data-slot=scroll-area-content]]:w-full [&_[data-slot=scroll-area-scrollbar][data-orientation=vertical]]:mr-0"
          viewportClassName="[&>div]:!block [&>div]:!w-full"
        >
          {(isLoading && courses.length === 0) || !viewportEl ? (
            <CourseListSkeleton count={5} />
          ) : (
            <VirtualizedCourseList
              key={viewMode}
              viewMode={viewMode}
              viewportEl={viewportEl}
              items={filteredViewData}
              courseColorStyles={courseColorStyles}
              selectedGroups={selectedGroups}
              disabledSet={disabledSet}
              conflictReasons={conflictReasons}
              handleGroupToggle={handleGroupToggle}
              showCampus={showCampus}
              professorRatings={professorRatings}
            />
          )}
        </ScrollArea>
      </div>
    </div>
  );
}

interface VirtualizedCourseListProps {
  viewMode: "card" | "table";
  viewportEl: HTMLDivElement;
  items: CourseViewData[];
  courseColorStyles: Map<string, { bg: string; border: string; text: string }>;
  selectedGroups: SelectedGroups;
  disabledSet: Set<string>;
  conflictReasons: Map<string, ConflictReason[]>;
  handleGroupToggle: (courseCode: string, groupNumber: number) => void;
  showCampus: boolean;
  professorRatings?: Map<string, ProfessorRatingRow>;
}

function VirtualizedCourseList({
  viewMode,
  viewportEl,
  items,
  courseColorStyles,
  selectedGroups,
  disabledSet,
  conflictReasons,
  handleGroupToggle,
  showCampus,
  professorRatings,
}: VirtualizedCourseListProps) {
  // TanStack Virtual exposes functions that cannot be safely memoized, so React Compiler skips it.
  // oxlint-disable-next-line react/incompatible-library
  const rowVirtualizer = useVirtualizer({
    count: items.length,
    getScrollElement: () => viewportEl,
    estimateSize: () => (viewMode === "table" ? 52 : 220),
    getItemKey: (index) => items[index]?.course.offering_id ?? index,
    overscan: 3,
  });
  rowVirtualizer.shouldAdjustScrollPositionOnItemSizeChange = () => false;

  const virtualItems = rowVirtualizer.getVirtualItems();

  if (viewMode === "table") {
    return (
      <div className="bg-card/40 relative w-full overflow-hidden rounded-xl border">
        <div
          style={{
            height: `${rowVirtualizer.getTotalSize()}px`,
            width: "100%",
            position: "relative",
          }}
        >
          {virtualItems.map((virtualRow) => {
            const courseData = items[virtualRow.index];
            if (!courseData) return null;
            const course = courseData.course;
            const colorStyles = courseColorStyles.get(course.course_code) ?? getColorStyles("blue");

            return (
              <div
                key={virtualRow.key}
                ref={rowVirtualizer.measureElement}
                data-index={virtualRow.index}
                style={{
                  position: "absolute",
                  top: 0,
                  left: 0,
                  width: "100%",
                  transform: `translateY(${virtualRow.start}px)`,
                }}
              >
                <CourseTableItem
                  course={courseData.course}
                  groupViews={courseData.groupViews}
                  colorStyles={colorStyles}
                  selectedGroupIds={selectedGroups}
                  disabledGroupIdSet={disabledSet}
                  conflictReasonsByGroupId={conflictReasons}
                  onGroupToggle={handleGroupToggle}
                  showCampus={showCampus}
                  isLast={virtualRow.index === items.length - 1}
                />
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  return (
    <div
      className="w-full"
      style={{
        height: `${rowVirtualizer.getTotalSize()}px`,
        position: "relative",
      }}
    >
      {virtualItems.map((virtualRow) => {
        const courseData = items[virtualRow.index];
        if (!courseData) return null;
        const course = courseData.course;
        const colorStyles = courseColorStyles.get(course.course_code) ?? getColorStyles("blue");

        return (
          <div
            key={virtualRow.key}
            ref={rowVirtualizer.measureElement}
            data-index={virtualRow.index}
            className="w-full pb-3"
            style={{
              position: "absolute",
              top: 0,
              left: 0,
              width: "100%",
              transform: `translateY(${virtualRow.start}px)`,
            }}
          >
            <CourseCard
              course={courseData.course}
              groupViews={courseData.groupViews}
              colorStyles={colorStyles}
              selectedGroupIds={selectedGroups}
              disabledGroupIdSet={disabledSet}
              conflictReasonsByGroupId={conflictReasons}
              onGroupToggle={handleGroupToggle}
              professorRatings={professorRatings}
            />
          </div>
        );
      })}
    </div>
  );
}

const CourseCard = memo(function CourseCard({
  course,
  groupViews,
  colorStyles,
  selectedGroupIds,
  disabledGroupIdSet,
  conflictReasonsByGroupId,
  onGroupToggle,
  professorRatings,
}: {
  course: ScheduleCourse;
  groupViews: GroupView[];
  colorStyles: { bg: string; border: string; text: string };
  selectedGroupIds: SelectedGroups;
  disabledGroupIdSet: Set<string>;
  conflictReasonsByGroupId: Map<string, ConflictReason[]>;
  onGroupToggle: (courseCode: string, groupNumber: number) => void;
  professorRatings?: Map<string, ProfessorRatingRow>;
}) {
  const [hoveredGroupId, setHoveredGroupId] = useState<string | null>(null);
  const [isRatingPreviewOpen, setIsRatingPreviewOpen] = useState(false);
  const prefetchProfessorSummary = usePrefetchProfessorSummary();
  const hasSelectedGroup = groupViews.some((g) => selectedGroupIds.has(g.groupId));

  return (
    <Frame
      className={cn(
        "w-full max-w-full p-1.5 transition-[border-color,box-shadow,background-color] duration-150",
        hasSelectedGroup && "ring-primary/40 ring-1 ring-inset",
      )}
    >
      <FrameHeader className="flex flex-row items-baseline justify-between gap-2 px-3 pt-2 pb-1.5">
        <div className="min-w-0 flex-1">
          <FrameTitle className="leading-snug">
            <span className="text-muted-foreground mr-1.5 text-xs font-normal">
              {course.course_code}:
            </span>
            <span className="text-foreground text-sm font-medium">{course.course_name}</span>
          </FrameTitle>
        </div>
        <Badge
          variant="secondary"
          className="text-muted-foreground shrink-0 py-0.5 text-xs font-normal tabular-nums"
        >
          {course.credits} cr.
        </Badge>
      </FrameHeader>

      <div className="w-full max-w-full [scrollbar-width:none] scrollbar-none overflow-x-auto rounded-b-[calc(var(--radius-2xl)-0.375rem)] [&::-webkit-scrollbar]:hidden">
        <div className="flex snap-x snap-mandatory items-stretch gap-1.5">
          {groupViews.map((groupView) => {
            const isSelected = selectedGroupIds.has(groupView.groupId);
            const disabled = disabledGroupIdSet.has(groupView.groupId);
            const reasons = conflictReasonsByGroupId.get(groupView.groupId) ?? [];

            return (
              <Tooltip
                key={groupView.groupId}
                open={disabled && !isRatingPreviewOpen && hoveredGroupId === groupView.groupId}
              >
                <TooltipTrigger
                  render={
                    <Card
                      data-selected={isSelected}
                      data-disabled={disabled}
                      className={cn(
                        "bg-card relative flex w-auto min-w-fit shrink-0 cursor-pointer snap-start flex-col rounded-[calc(var(--radius-2xl)-0.375rem)] border text-left transition-colors duration-200 before:rounded-[inherit]",
                        disabled && "cursor-not-allowed opacity-50",
                        !disabled && !isSelected && "hover:bg-muted/40 border-border/80",
                        isSelected && colorStyles.bg,
                        isSelected && colorStyles.border,
                      )}
                      onClick={(event) => {
                        if (
                          event.target instanceof Element &&
                          event.target.closest('[data-slot="preview-card-popup"]')
                        ) {
                          return;
                        }
                        if (!disabled) {
                          onGroupToggle(course.course_code, groupView.group.group_number);
                        }
                      }}
                      onPointerEnter={() => {
                        setHoveredGroupId(groupView.groupId);
                        for (const professor of groupView.professors) {
                          if (professor.id !== null) prefetchProfessorSummary(String(professor.id));
                        }
                      }}
                      onPointerLeave={() =>
                        setHoveredGroupId((current) =>
                          current === groupView.groupId ? null : current,
                        )
                      }
                    />
                  }
                >
                  <CardPanel className="p-3">
                    <div className="mb-2 flex items-center gap-2">
                      <Badge
                        variant="secondary"
                        className={cn(
                          "text-xs whitespace-nowrap",
                          isSelected && "bg-background/50 border",
                          isSelected && colorStyles.border,
                        )}
                      >
                        GR {groupView.group.group_number}
                      </Badge>
                      <span
                        className={cn(
                          "text-foreground text-xs whitespace-nowrap",
                          isSelected && "opacity-80",
                        )}
                      >
                        {groupView.group.group_type}
                      </span>
                      {groupView.campusCode && (
                        <Tooltip>
                          <TooltipTrigger
                            render={
                              <Badge
                                variant="outline"
                                className={cn(
                                  "ml-auto h-5 cursor-help px-1.5 text-[10px]",
                                  isSelected
                                    ? "border-foreground/20 bg-background/50 text-inherit"
                                    : "bg-muted text-muted-foreground",
                                )}
                              />
                            }
                          >
                            {groupView.campusCode}
                          </TooltipTrigger>
                          <TooltipContent>
                            {groupView.campusName || groupView.campusCode}
                          </TooltipContent>
                        </Tooltip>
                      )}
                    </div>

                    <Separator
                      className={cn("mb-2 transition-colors", isSelected && "bg-foreground/20")}
                    />

                    <div className="space-y-1.5">
                      <div className="flex items-center gap-2">
                        <HugeiconsIcon
                          icon={UserIcon}
                          size={14}
                          className={cn(
                            "shrink-0 self-center",
                            isSelected ? "text-foreground opacity-70" : "text-muted-foreground",
                          )}
                        />
                        <div className="flex flex-col justify-center gap-1">
                          {groupView.professors.map((professor, i) => (
                            <div key={`${professor.id}-${i}`} className="flex items-center gap-1.5">
                              <span
                                className={cn(
                                  "text-foreground text-xs leading-tight whitespace-nowrap",
                                  isSelected && "opacity-80",
                                )}
                              >
                                {professor.name}
                              </span>
                              {professor.id !== null && (
                                <ProfessorRatingBadge
                                  professorId={professor.id}
                                  professorName={professor.name}
                                  rating={professorRatings?.get(String(professor.id)) ?? undefined}
                                  isSelected={isSelected}
                                  onPreviewOpenChange={setIsRatingPreviewOpen}
                                />
                              )}
                            </div>
                          ))}
                        </div>
                      </div>

                      <div className="flex items-center gap-2">
                        <HugeiconsIcon
                          icon={Clock01Icon}
                          size={14}
                          className={cn(
                            "shrink-0 self-center",
                            isSelected ? "text-foreground opacity-70" : "text-muted-foreground",
                          )}
                        />
                        <div className="min-w-0 flex-1">
                          {groupView.sharedClassroom ? (
                            <div className="flex w-full min-w-0 items-center gap-2">
                              <div className="flex min-w-0 flex-col gap-1">
                                {groupView.meetingViews.map((meeting) => (
                                  <span
                                    key={meeting.id}
                                    className={cn(
                                      "font-mono text-xs leading-tight whitespace-nowrap tabular-nums",
                                      isSelected ? "text-foreground opacity-80" : "text-foreground",
                                    )}
                                    title={meeting.label}
                                  >
                                    {meeting.shortLabel}
                                  </span>
                                ))}
                              </div>
                              <span
                                className={cn(
                                  "text-muted-foreground ml-auto self-center font-mono text-xs whitespace-nowrap",
                                  isSelected && "opacity-80",
                                )}
                              >
                                {groupView.sharedClassroom}
                              </span>
                            </div>
                          ) : (
                            <div className="grid w-full min-w-0 grid-cols-[auto_1fr] items-center gap-x-2.5 gap-y-1">
                              {groupView.meetingViews.map((meeting) => (
                                <div key={meeting.id} className="contents">
                                  <span
                                    className={cn(
                                      "font-mono text-xs leading-tight whitespace-nowrap tabular-nums",
                                      isSelected ? "text-foreground opacity-80" : "text-foreground",
                                    )}
                                    title={meeting.label}
                                  >
                                    {meeting.shortLabel}
                                  </span>
                                  <span
                                    className={cn(
                                      "text-muted-foreground justify-self-end text-right font-mono text-xs whitespace-nowrap",
                                      isSelected && "opacity-80",
                                    )}
                                  >
                                    {meeting.classroom ?? ""}
                                  </span>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-2">
                        <HugeiconsIcon
                          icon={UserMultiple02Icon}
                          size={14}
                          className={cn(
                            "shrink-0",
                            isSelected ? "text-foreground opacity-70" : "text-muted-foreground",
                          )}
                        />
                        <span
                          className={cn(
                            "text-foreground font-mono text-xs whitespace-nowrap tabular-nums",
                            isSelected && "opacity-70",
                          )}
                        >
                          {groupView.group.capacity}
                        </span>
                      </div>
                    </div>
                  </CardPanel>
                </TooltipTrigger>
                {disabled && reasons.length > 0 && (
                  <TooltipContent className="bg-destructive max-w-xs text-white">
                    <div className="space-y-1.5">
                      <p className="text-sm font-semibold">Este grupo choca con:</p>
                      <ul className="space-y-2">
                        {reasons.map((r, idx) => (
                          <li key={idx} className="flex flex-col gap-0.5">
                            <span className="text-xs font-semibold">
                              {r.courseCode}: {r.courseName}
                            </span>
                            <div className="ml-1 flex flex-col pl-2 text-xs opacity-90">
                              <span>Grupo {r.groupNumber}</span>
                              {r.campusLabel && <span>{r.campusLabel}</span>}
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </TooltipContent>
                )}
              </Tooltip>
            );
          })}
        </div>
      </div>
    </Frame>
  );
});

const CourseTableItem = memo(function CourseTableItem({
  course,
  groupViews,
  colorStyles,
  selectedGroupIds,
  disabledGroupIdSet,
  conflictReasonsByGroupId,
  onGroupToggle,
  showCampus,
  isLast = false,
}: {
  course: ScheduleCourse;
  groupViews: GroupView[];
  colorStyles: { bg: string; border: string; text: string };
  selectedGroupIds: SelectedGroups;
  disabledGroupIdSet: Set<string>;
  conflictReasonsByGroupId: Map<string, ConflictReason[]>;
  onGroupToggle: (courseCode: string, groupNumber: number) => void;
  showCampus: boolean;
  isLast?: boolean;
}) {
  const [isOpen, setIsOpen] = useState(false);

  return (
    <Collapsible
      open={isOpen}
      onOpenChange={setIsOpen}
      className={cn("bg-card/50 border-border/70 w-full", !isLast && "border-b")}
    >
      <CollapsibleTrigger
        render={
          <div className="hover:bg-muted/30 flex cursor-pointer items-center justify-between p-3 transition-colors sm:p-3.5" />
        }
      >
        <div className="flex min-w-0 flex-1 items-baseline justify-between gap-2 pr-3">
          <div className="min-w-0 flex-1">
            <div className="text-foreground text-sm leading-snug font-medium">
              <span className="text-muted-foreground mr-1.5 text-xs font-normal">
                {course.course_code}:
              </span>
              <span>{course.course_name}</span>
            </div>
          </div>
          <Badge
            variant="secondary"
            className="text-muted-foreground shrink-0 py-0.5 text-xs font-normal tabular-nums"
          >
            {course.credits} cr.
          </Badge>
        </div>
        <HugeiconsIcon
          icon={ArrowDown01Icon}
          size={16}
          className={cn(
            "text-muted-foreground shrink-0 transition-transform duration-200",
            isOpen && "rotate-180",
          )}
        />
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="bg-muted/10 border-t">
          <Table>
            <TableHeader className="bg-muted/30">
              <TableRow>
                <TableHead className="w-[1%] pl-4 text-center whitespace-nowrap">Grupo</TableHead>
                <TableHead className="w-[1%] whitespace-nowrap">Tipo</TableHead>
                {showCampus && (
                  <TableHead className="w-[1%] text-center whitespace-nowrap">Sede</TableHead>
                )}
                <TableHead className="w-auto min-w-[120px]">Profesor</TableHead>
                <TableHead className="w-[1%] whitespace-nowrap">Horario</TableHead>
                <TableHead className="w-[1%] text-center whitespace-nowrap">Aula</TableHead>
                <TableHead className="w-[1%] pr-4 text-center whitespace-nowrap">Cupos</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {groupViews.map((groupView) => {
                const isSelected = selectedGroupIds.has(groupView.groupId);
                const disabled = disabledGroupIdSet.has(groupView.groupId);
                const reasons = conflictReasonsByGroupId.get(groupView.groupId) ?? [];

                return (
                  <Tooltip key={groupView.groupId} open={disabled ? undefined : false}>
                    <TooltipTrigger
                      render={
                        <TableRow
                          onClick={() =>
                            !disabled &&
                            onGroupToggle(course.course_code, groupView.group.group_number)
                          }
                          className={cn(
                            "cursor-pointer transition-colors",
                            isSelected && "hover:bg-muted/90",
                            isSelected && !disabled && colorStyles.bg,
                            !isSelected && !disabled && "hover:bg-muted/50",
                            disabled && "cursor-not-allowed opacity-50 hover:bg-transparent",
                          )}
                        />
                      }
                    >
                      <TableCell className="pl-4 text-center">
                        <Badge
                          variant="secondary"
                          className={cn(
                            isSelected && "bg-background/50 text-foreground border",
                            isSelected && colorStyles.border,
                          )}
                        >
                          {groupView.group.group_number}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-muted-foreground text-xs">
                        {groupView.group.group_type}
                      </TableCell>
                      {showCampus && (
                        <TableCell className="text-muted-foreground text-center text-xs">
                          {groupView.campusName ? (
                            <Tooltip>
                              <TooltipTrigger
                                render={
                                  <span className="border-muted-foreground/50 cursor-help border-b border-dotted" />
                                }
                              >
                                {groupView.campusCode}
                              </TooltipTrigger>
                              <TooltipContent>{groupView.campusName}</TooltipContent>
                            </Tooltip>
                          ) : (
                            groupView.campusCode
                          )}
                        </TableCell>
                      )}
                      <TableCell className="w-full max-w-[0] min-w-[120px]">
                        <div className="flex w-full flex-col gap-1 text-xs">
                          {groupView.professors.map((prof, i) => (
                            <TruncatableText key={`${prof.id ?? "nop"}-${i}`} text={prof.name} />
                          ))}
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="flex flex-col gap-1 font-mono text-xs whitespace-nowrap">
                          {groupView.meetingViews.map((meeting) => (
                            <span key={meeting.id} title={meeting.label} className="tabular-nums">
                              {meeting.shortLabel}
                            </span>
                          ))}
                        </div>
                      </TableCell>
                      <TableCell className="text-center">
                        <div className="text-muted-foreground flex flex-col items-center gap-1 font-mono text-xs whitespace-nowrap">
                          {groupView.sharedClassroom ? (
                            <span>{groupView.sharedClassroom}</span>
                          ) : (
                            groupView.meetingViews.map((meeting) => (
                              <span key={meeting.id}>{meeting.classroom || "-"}</span>
                            ))
                          )}
                        </div>
                      </TableCell>
                      <TableCell className="pr-4 text-center font-mono text-xs">
                        <span className="text-muted-foreground tabular-nums">
                          {groupView.group.capacity}
                        </span>
                      </TableCell>
                    </TooltipTrigger>
                    {disabled && reasons.length > 0 && (
                      <TooltipContent className="bg-destructive max-w-xs text-white">
                        <div className="space-y-1.5">
                          <p className="text-sm font-semibold">Este grupo choca con:</p>
                          <ul className="space-y-2">
                            {reasons.map((r, idx) => (
                              <li key={idx} className="flex flex-col gap-0.5">
                                <span className="text-xs font-semibold">
                                  {r.courseCode}: {r.courseName}
                                </span>
                                <div className="ml-1 flex flex-col pl-2 text-xs opacity-90">
                                  <span>Grupo {r.groupNumber}</span>
                                  {r.campusLabel && <span>{r.campusLabel}</span>}
                                </div>
                              </li>
                            ))}
                          </ul>
                        </div>
                      </TooltipContent>
                    )}
                  </Tooltip>
                );
              })}
            </TableBody>
          </Table>
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
});
