import { useDebouncedValue } from "@tanstack/react-pacer";
import { useRef, useState } from "react";

import type { CourseSearchOption } from "@/lib/evaluations/api";

import { useCourseSearch } from "@/lib/hooks/use-evaluations";

interface CourseSearchComboboxProps {
  id?: string;
  value: CourseSearchOption | null;
  onValueChange: (course: CourseSearchOption | null) => void;
  initialQuery?: string;
  universityId?: number | null;
  disabled?: boolean;
}

const MIN_QUERY_LENGTH = 2;

export function CourseSearchCombobox({
  id,
  value,
  onValueChange,
  initialQuery = "",
  universityId = null,
  disabled = false,
}: CourseSearchComboboxProps) {
  const [query, setQuery] = useState(initialQuery);
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement | null>(null);
  const [debouncedQuery] = useDebouncedValue(query, { wait: 300 });
  const normalizedQuery = debouncedQuery.trim();
  const searchQuery = useCourseSearch(normalizedQuery, universityId);
  const hasQuery = normalizedQuery.length >= MIN_QUERY_LENGTH;
  const options = hasQuery ? (searchQuery.data ?? []) : [];
  const isLoading = hasQuery && searchQuery.isFetching;

  const handleSelect = (course: CourseSearchOption) => {
    onValueChange(course);
    setIsOpen(false);
  };

  const handleChange = (course: CourseSearchOption | null) => {
    onValueChange(course);
    if (!course) {
      setQuery("");
    }
  };

  return (
    <div className="relative space-y-1">
      <input
        id={id}
        type="text"
        className="border-input bg-background ring-ring/24 placeholder:text-muted-foreground/72 focus-visible:ring-ring flex h-9 w-full rounded-lg border px-3 py-2 text-sm shadow-xs/5 outline-none focus-visible:ring-[3px] sm:h-8"
        placeholder="Ej: MA1102 o Cálculo Diferencial"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onFocus={() => setIsOpen(true)}
        onBlur={() => setTimeout(() => setIsOpen(false), 200)}
        disabled={disabled}
        aria-label="Curso"
        aria-expanded={isOpen}
        aria-haspopup="listbox"
        autoComplete="off"
      />
      {value && (
        <div className="text-muted-foreground flex items-center gap-2 text-xs">
          <span className="font-mono">{value.code}</span>
          <span className="truncate">{value.name}</span>
          <button
            type="button"
            className="text-muted-foreground hover:text-foreground ml-auto text-xs underline"
            onClick={() => handleChange(null)}
          >
            Cambiar
          </button>
        </div>
      )}
      {isOpen && query.trim().length >= MIN_QUERY_LENGTH && (
        <div
          ref={dropdownRef}
          className="border-border bg-popover absolute z-50 mt-1 max-h-56 w-full overflow-y-auto rounded-lg border shadow-lg"
        >
          {isLoading && <div className="text-muted-foreground px-3 py-2 text-xs">Buscando...</div>}
          {!isLoading && options.length === 0 && (
            <div className="text-muted-foreground px-3 py-2 text-xs">
              No se encontraron cursos con oferta.
            </div>
          )}
          {!isLoading &&
            options.map((course) => (
              <button
                key={course.id}
                type="button"
                className="hover:bg-accent flex w-full items-center gap-2 px-3 py-2 text-left text-sm"
                onClick={() => handleSelect(course)}
              >
                <span className="text-muted-foreground shrink-0 font-mono text-[11px]">
                  {course.code}
                </span>
                <span className="min-w-0 truncate">{course.name}</span>
              </button>
            ))}
        </div>
      )}
      {/* Close dropdown on outside click */}
    </div>
  );
}
