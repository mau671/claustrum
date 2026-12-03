import { useDebouncedValue } from "@tanstack/react-pacer";
import { useEffect, useRef, useState } from "react";

import type { SearchableComboboxProps } from "@/components/ui/searchable-combobox";
import type { CourseSearchOption } from "@/lib/evaluations/api";

import { SearchableCombobox } from "@/components/ui/searchable-combobox";
import { useCourseSearch } from "@/lib/hooks/use-evaluations";

interface CourseSearchComboboxProps {
  id?: string;
  value: CourseSearchOption | null;
  onValueChange: (course: CourseSearchOption | null) => void;
  initialQuery?: string;
  container?: SearchableComboboxProps<CourseSearchOption>["container"];
  disabled?: boolean;
}

const MIN_QUERY_LENGTH = 2;

export function CourseSearchCombobox({
  id,
  value,
  onValueChange,
  initialQuery = "",
  container,
  disabled = false,
}: CourseSearchComboboxProps) {
  const [query, setQuery] = useState(initialQuery);
  const isOpenRef = useRef(false);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const lastQueryRef = useRef(initialQuery);
  const [debouncedQuery] = useDebouncedValue(query, { wait: 300 });
  const normalizedQuery = debouncedQuery.trim();
  const searchQuery = useCourseSearch(normalizedQuery);
  const hasQuery = normalizedQuery.length >= MIN_QUERY_LENGTH;
  const options = hasQuery ? (searchQuery.data ?? []) : [];
  const isLoading = hasQuery && searchQuery.isFetching;

  useEffect(() => {
    const restored = lastQueryRef.current || query;
    if (!restored) return;
    const timers: ReturnType<typeof setTimeout>[] = [];
    const attempt = (delay: number) => {
      const t = setTimeout(() => {
        const el = document.querySelector(
          'input[placeholder="Buscar curso..."]',
        ) as HTMLInputElement | null;
        if (el) {
          const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
            window.HTMLInputElement.prototype,
            "value",
          )?.set;
          nativeInputValueSetter?.call(el, restored);
          el.dispatchEvent(new Event("input", { bubbles: true }));
        } else {
          attempt(delay + 100);
        }
      }, delay);
      timers.push(t);
    };
    attempt(200);
    return () => timers.forEach(clearTimeout);
  });

  const emptyText = !hasQuery
    ? `Escribí al menos ${MIN_QUERY_LENGTH} caracteres.`
    : isLoading
      ? "Buscando cursos..."
      : "No se encontraron cursos con oferta.";

  return (
    <SearchableCombobox
      id={id}
      label="Curso"
      ariaLabel="Curso"
      placeholder="Ej: MA1102 o Cálculo Diferencial"
      items={options}
      filteredItems={options}
      onInputValueChange={(next, eventDetails) => {
        if (eventDetails?.reason === "inputClear" && !isOpenRef.current) return;
        lastQueryRef.current = next;
        setQuery(next);
      }}
      onOpenChange={(open) => {
        isOpenRef.current = open;
      }}
      inputRef={inputRef}
      value={value}
      onValueChange={onValueChange}
      itemToString={(course) => `${course.code}: ${course.name}`}
      valueToString={(course) => `${course.code}: ${course.name}`}
      renderItem={(course) => (
        <span className="flex min-w-0 items-baseline gap-2">
          <span className="text-muted-foreground shrink-0 font-mono text-[11px]">
            {course.code}
          </span>
          <span className="min-w-0 truncate">{course.name}</span>
        </span>
      )}
      showSearch
      autoHighlight
      searchThreshold={0}
      disabled={disabled}
      emptyText={emptyText}
      container={container}
      listClassName="max-h-56 scrollbar-none"
      triggerClassName="w-full min-w-0 justify-between overflow-hidden font-normal"
    />
  );
}
