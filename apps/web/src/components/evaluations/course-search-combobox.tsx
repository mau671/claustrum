import type { ComboboxRootChangeEventDetails } from "@base-ui/react/combobox";

import { useDebouncedValue } from "@tanstack/react-pacer";
import { useCallback, useState } from "react";

import type { ComboboxContentProps } from "@/components/ui/combobox";
import type { CourseSearchOption } from "@/lib/evaluations/api";

import { SearchableCombobox } from "@/components/ui/searchable-combobox";
import { useCourseSearch } from "@/lib/hooks/use-evaluations";

interface CourseSearchComboboxProps {
  id?: string;
  value: CourseSearchOption | null;
  onValueChange: (course: CourseSearchOption | null) => void;
  initialQuery?: string;
  universityId?: number | null;
  disabled?: boolean;
  container?: ComboboxContentProps["container"];
}

const MIN_QUERY_LENGTH = 2;

function formatCourseLabel(course: CourseSearchOption) {
  return `${course.code}: ${course.name}`;
}

export function CourseSearchCombobox({
  id,
  value,
  onValueChange,
  initialQuery = "",
  universityId = null,
  disabled = false,
  container,
}: CourseSearchComboboxProps) {
  const [query, setQuery] = useState(initialQuery);
  const [debouncedQuery] = useDebouncedValue(query, { wait: 300 });
  const normalizedQuery = debouncedQuery.trim();
  const searchQuery = useCourseSearch(normalizedQuery, universityId);
  const hasQuery = normalizedQuery.length >= MIN_QUERY_LENGTH;
  const options = hasQuery ? (searchQuery.data ?? []) : [];
  const isLoading = hasQuery && searchQuery.isFetching;

  // Base UI clears the popup input when it unmounts (after closing) so the next
  // open starts blank. Cancelling that clear keeps the last search and its
  // results when the user reopens the popup.
  const handleInputValueChange = useCallback(
    (nextValue: string, eventDetails: ComboboxRootChangeEventDetails) => {
      if (eventDetails.reason === "input-clear") {
        eventDetails.cancel();
        return;
      }
      setQuery(nextValue);
    },
    [],
  );

  const emptyText =
    universityId === null
      ? "Selecciona una universidad para buscar cursos."
      : query.trim().length < MIN_QUERY_LENGTH
        ? `Escribe al menos ${MIN_QUERY_LENGTH} caracteres.`
        : isLoading
          ? "Buscando cursos..."
          : "No se encontraron cursos con oferta.";

  return (
    <SearchableCombobox
      id={id}
      label="Curso"
      placeholder="Selecciona un curso"
      items={options}
      value={value}
      onValueChange={onValueChange}
      itemToString={formatCourseLabel}
      isItemEqualToValue={(item, selected) => item.id === selected.id}
      renderItem={(course) => (
        <span className="flex min-w-0 items-center gap-2">
          <span className="text-muted-foreground shrink-0 font-mono text-[11px]">
            {course.code}
          </span>
          <span className="min-w-0 truncate">{course.name}</span>
        </span>
      )}
      showSearch
      showIndicator
      clearable
      disabled={disabled}
      emptyText={emptyText}
      status={isLoading ? "Buscando cursos..." : undefined}
      inputValue={query}
      onInputValueChange={handleInputValueChange}
      container={container}
      triggerClassName="w-full min-w-0 justify-between overflow-hidden font-normal"
    />
  );
}
