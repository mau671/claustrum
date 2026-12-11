-- 0191_normalize_university_names_uppercase.sql
-- Normaliza public.university.name a mayúsculas, como ya estaba el ITCR
-- ("INSTITUTO TECNOLÓGICO DE COSTA RICA"), para todas las universidades.
-- 0190 sembró UCR/UNA/UNED/UTN en Title Case (y UTN sin acento); esta
-- migración corrige el dato sin tocar la 0190 ya aplicada.
-- Idempotente y reversible (los valores previos son reconstruibles desde 0190).

BEGIN;

UPDATE public.university
SET name = 'UNIVERSIDAD DE COSTA RICA'
WHERE short_name = 'UCR';

UPDATE public.university
SET name = 'UNIVERSIDAD NACIONAL'
WHERE short_name = 'UNA';

UPDATE public.university
SET name = 'UNIVERSIDAD ESTATAL A DISTANCIA'
WHERE short_name = 'UNED';

UPDATE public.university
SET name = 'UNIVERSIDAD TÉCNICA NACIONAL'
WHERE short_name = 'UTN';

UPDATE public.university
SET name = upper(name)
WHERE short_name = 'ITCR';

COMMIT;
