/**
 * Deterministic information-value ("aporte") classifier for professor review
 * comments. No network, no external service, no machine learning.
 *
 * The rules are intentionally conservative: if a comment has any recognizable
 * academic, pedagogical, workload, support, organization or logistics signal,
 * it is never classified as `no-aporte`. Unknown vocabulary falls back to
 * `aporta-poco`, never to `no-aporte`.
 *
 * IMPORTANT: this file is duplicated in `apps/web/src/lib/professor-reviews/
 * comment-quality.ts` because the web app and the API are separate builds and
 * this repository has no shared workspace package. Any change to the rules,
 * lexicons or thresholds MUST be applied to both files, to the Python importer
 * port in `data/reviews/src/reviews/processing/comment_value.py`, and MUST bump
 * COMMENT_QUALITY_VERSION so the stored scores can be recalibrated.
 */

export const COMMENT_QUALITY_VERSION = 2;

export type CommentQualityTier = "no-aporte" | "aporta-poco" | "aporta";

export interface CommentQuality {
  readonly tier: CommentQualityTier;
  readonly score: number;
  readonly version: number;
  readonly reasons: readonly string[];
}

const scoreForTier = (tier: CommentQualityTier): number => {
  if (tier === "no-aporte") return 0;
  if (tier === "aporta-poco") return 50;
  return 100;
};

export const commentQualityTier = (score: number, version: number): CommentQualityTier => {
  if (version !== COMMENT_QUALITY_VERSION) {
    throw new Error(`Unsupported comment quality version: ${version}`);
  }
  if (score < 40) return "no-aporte";
  if (score < 70) return "aporta-poco";
  return "aporta";
};

const mergeSets = (...sets: readonly string[][]): Set<string> =>
  new Set(sets.flatMap((values) => values.flatMap((value) => value.split(/\s+/)).filter(Boolean)));

const mergePhrases = (...groups: readonly string[][]): string[] =>
  groups.flatMap((values) =>
    values.flatMap((value) =>
      value
        .split("\n")
        .map((phrase) => phrase.trim())
        .filter(Boolean),
    ),
  );

const STOP = mergeSets([
  `el la los las un una unos unas de del en y o u que es son era ser fue sea se su sus lo le les al a con por para como mas pero si no muy me mi yo`,
  `este esta estos estas ese esa su tu nosotros ustedes ellos ellas`,
  `hay han ha he hemos estoy estan tiene tienen haber asi tambien tan tanto ya todavia aun pues bien cada todo toda todos todas otro otra otros otras`,
  `cuando donde quien quienes cual cuales cuanto cuanta`,
  `the a an and or is are was were be been it he she they we you i my his her their our your this that with for to of in on at as`,
]);

const ROLE_NOUNS = mergeSets([
  `profe profesor profesora profesores profesoras prof docente docentes mae maestro maestra estudiante estudiantes gente persona personas`,
]);

const STRONG_GROUPS: Readonly<Record<string, { tokens: Set<string>; stems: string[] }>> = {
  claridad_explicacion: {
    tokens: mergeSets([
      `explica explicando explicacion explicaciones explico ensena ensenando ensenanza claro clara claridad claras claros confuso confusa confusas confusos enreda enredado enredada enrreda enrredado enrredada enredarse entiende entendible comprensible incomprensible didactico didactica didacticos didacticas`,
    ]),
    stems: ["explic", "ensen", "aclar", "entend", "confus", "didact"],
  },
  metodologia_materiales: {
    tokens: mergeSets([
      `diapositivas diapositiva presentacion presentaciones ppt powerpoint pdf pizarra pizarron tablero apuntes folletos libro libros videos video simulacion simulaciones practica practicas laboratorio laboratorios lab labs virtual virtuales presencial presenciales presencialmente virtualidad material materiales metodos metodo modalidad magistral invertida zoom teams meet classroom plataforma moodle whatsapp telegram ejemplos ejemplo actividades actividad interactivas interactivo interactiva interactivos dinamicas dinamico dinamica dinamicos giras gira lecciones leccion`,
    ]),
    stems: [
      "diapositiv",
      "presentacion",
      "pizarra",
      "pizarron",
      "apunt",
      "follet",
      "simulac",
      "laboratori",
      "asincron",
      "interactiv",
      "dinamic",
      "virtual",
      "pratic",
    ],
  },
  evaluacion_calificacion: {
    tokens: mergeSets([
      `califica calificando calificacion calificaciones calificado evalua evaluando evaluacion evaluaciones examen examenes parcial parciales quiz quices puntos porcentaje ponderacion rubrica criterios justo justa injusto injusta injusticia riguroso rigurosa rigor duro dura duros duras suave suaves estricto estricta flexible exigente exigencia reponer repone reposicion repasos`,
    ]),
    stems: ["calific", "evalu", "examen", "parcial", "ponder", "repon"],
  },
  carga_trabajo: {
    tokens: mergeSets([
      `tarea tareas proyecto proyectos trabajo trabajos informe informes brete bretes quices quiz ejercicios ejercicio pesado pesada pesados pesadas matado matada matados largas largos largo`,
    ]),
    stems: ["proyect", "ejercici"],
  },
  retroalimentacion_apoyo: {
    tokens: mergeSets([
      `retroalimentacion retroalimenta retroalimentando feedback responde respondiendo resuelve resolviendo aclara aclarando contesta contestando atiende atendiendo consulta consultas disponible acompana acompanamiento evacua evacuan despeja despejan`,
    ]),
    stems: ["retroaliment", "respond", "resuelv", "contest", "atend", "acompan", "evacu", "despej"],
  },
  organizacion_ritmo: {
    tokens: mergeSets([
      `organizada organizado organizados desorganizada desorganizado desordenada desordenado ordenada ordenado estructura estructurado planifica planificacion programa cronograma calendario ritmo rapido rapida rapidisimo lento lenta lentos impuntual impuntuales puntual puntuales`,
    ]),
    stems: ["organiz", "desorden", "desorganiz", "planific", "estructur", "cronogram"],
  },
  asistencia_participacion: {
    tokens: mergeSets([
      `asistencia obligatoria obligatorio obligatorios obligatorias lista presente presentes ausente ausencias participacion participa participando`,
    ]),
    stems: ["asistenc", "particip", "obligatori"],
  },
  contenido_nivel: {
    tokens: mergeSets([`contenido contenidos basico basicos avanzada avanzado avanzados nivel`]),
    stems: ["contenid"],
  },
  trato_verbos_aula: {
    tokens: mergeSets([
      `grita gritando insulta insultando humilla humillando enoja enojando maltrato maltrata discrimina menosprecia acosa acosador acosadores respeta respetando`,
    ]),
    stems: ["grit", "humill", "enoj", "maltrat", "insultand", "acosand"],
  },
};

const STRONG_PHRASES = mergePhrases([
  `manera de dar
en word
llega tarde
llegar tarde
llegaba tarde`,
]);

const WEAK_TOKENS = mergeSets([
  `facil faciles dificil dificiles divertido divertida divertidas entretenido entretenida entretenidas comico comica comicos aburrido aburrida aburridas`,
  `amena ameno amenas amenos interesante interesantes amable amables humano humana empatico empatica respetuoso respetuosa paciente paciencia accesible cercana cercano atento atenta`,
  `carisma carismatica carismaticos motivador motivadora motivadores motiva inspirador inspiradora inspiracional inspiradores`,
  `simpatico simpatica acogedor acogedora tranquilo tranquila gracioso graciosa chistes chiste`,
  `sabe saben conoce conocen domina dominan aprende aprenden aprender aprenda aprendan aprendizaje aprendiendo`,
  `regalado regalada regalados regala barco chill vacilon vacilona easy grosero grosera groseros dedicada dedicado escucha escuchan preocupada preocupado preocupa preocupan interesado interesada`,
  `ayuda ayudas ayudando ayudarte ayudar apoya apoyo apoyos comprensivo comprensiva agradable agradables condescendiente dispuesta dispuesto dominio experto experta profesional profesionales experiencia`,
  `sencillo sencilla sencillos tuanis vacila vacilan corta cortas corto cortos responsable responsables irresponsable alarga tutoria tutorias argolla aburren aburre llevadero llevadera creativo creativa creativos comunicador ambiente conocedor conocedora provechosa provechosas mecanica mecanicas`,
  `chistosa chistoso abrumador abrumadora abrumadoras historias anecdota anecdotas`,
  // Corpus-calibrated additions: behaviour, logistics and ease signals.
  `vago vaga vagos playada playadas entrega entregas tema temas pregunta preguntas amen relajado relajada sede habilidad habilidades dificultad dificultades facilidad facilisimo facilito vocacion prepotente humor interesa interesan estudiar escuchar disciplina profesionalismo crecer crezca crecimiento`,
]);

const WEAK_STEMS = [
  "aburrid",
  "entretenid",
  "divertid",
  "carismatic",
  "motiv",
  "preocup",
  "aprende",
  "aprendi",
  "regalad",
  "interesant",
  "inspir",
  "ayud",
  "dificil",
  "interes",
];

const WEAK_PHRASES = mergePhrases([
  `se pasa facil
pasa facil
pasar facil
se pasa con
se pasa
pasa el curso
pasar el curso
piece of cake
hay que ponerle
estudiar solo
estudiar sola
aprender solo
aprenda solo
brinda apoyo
brinda ayuda
da risa
cero tolerancia
contando historias
contar historias`,
  // Corpus-calibrated ease / outcome / context phrases.
  `nadie puede perder
nadie pierde
curso ganado
con eso pasa
esta pasado
no tener profesor
curso importante
cursos importantes
me gusta
me gustan
me guste
me gusten
me gusto
hizo que me gust
me hizo gustar
da las notas
las notas
notas al final
notas hasta el final
entrega notas
entrega las notas`,
]);

const AUDIENCE_PHRASES = mergePhrases([
  `primer ingreso
primeros ingresos
primer semestre
primera vez
primera ves
principiantes
principiante
repitentes
repitente
recien ingresados
para novatos
para aprender
para pasar facil
pasar facil
si te cuesta
si le cuesta
para empezar
en verano
si quiere pasar
quieren pasar
quien no sepa
no sepa programar
para iniciar`,
]);

const AUDIENCE_TOKENS = mergeSets([
  `principiantes principiante repitentes repitente novatos novato`,
]);

const GENERIC_TOKENS = mergeSets([
  `excelente excelentes exelente buenisimo buenisima genial perfecto perfecta maravilloso maravillosa increible espectacular fenomenal fabuloso fantastico extraordinario sobresaliente impecable excepcional crack capo cracks`,
  `bueno buena buenos buenas buen malo mala malos malas mejor mejores peor peores optimo optima supremo`,
  `recomendado recomendada recomendados recomendadas recomiendo recomendar recomiendan recomendadisimo recomendadisima superrecomendado recomenado`,
  `matriculen matriculad matriculense matricule metan metase inscriban inscribanse matricular agarren tomaria tomenla lleve lleven eviten evite evita huyan huya corran salgan`,
  `pura vida mae compa bacanisimo chiva chivisimo nivel dios goat cabra estrella estrellas top teja tejas`,
  `pesimo pesima terrible horrible malisimo malisima inutil idiota estupido burro burra basura asco odio detesto detestable inservible incompetente incapaz desastre desastroso verguenza pena ladron estafador corrupto fatal`,
  `regular normal mediocre flojo floja simple sencillamente simplemente sinceramente honestamente`,
  `great best awesome amazing excellent fantastic wonderful perfect worst terrible awful horrible god diosa dios`,
  // Role nouns are not information on their own, and they make generic
  // comments such as "es un muy buen profesor" detectable.
  `profe profesor profesora profesores profesoras prof docente docentes maestro maestra`,
]);

const GENERIC_STEMS = [
  "recomend",
  "matricul",
  "excelent",
  "buenisim",
  "pesim",
  "malisim",
  "maravillos",
  "increib",
  "espectacular",
  "fantast",
  "desaprovech",
  "evit",
  "llev",
];

const GENERIC_PHRASES = mergePhrases([
  `no lo haga
no lo hagan
vale la pena
100%
sin miedo`,
]);

const COURSE_CONTEXT = mergeSets([`proba utn`]);

const PLACEHOLDER_TOKENS = mergeSets([
  `ninguno ninguna na n a sin comentario nada no comenta ningun ningunos ningunas`,
]);

const PLACEHOLDERS = new Set([
  "ninguno",
  "ninguna",
  "na",
  "n a",
  "sin comentario",
  "sin comentarios",
  "nada",
  "ningun comentario",
  "no comenta",
  "comentario esperando revision",
]);

const RATING_RE = /\b\d+\s*\/\s*10\b|\b100\s*%|\b\d+\s*%\s*recomend|\b\d+\s+estrellas?\b/gi;

const normalize = (value: string): string => {
  let text = value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
  text = text.replace(/https?:\/\/\S+|www\.\S+/g, " url ");
  text = text.replace(/\./g, " ");
  text = text.replace(/[^a-z0-9 ]/g, " ");
  text = text.replace(/\s+/g, " ").trim();
  return text
    .split(" ")
    .map((token) => token.replace(/(.)\1{2,}/g, "$1"))
    .join(" ");
};

const hasPrefix = (token: string, prefixes: readonly string[]): boolean =>
  prefixes.some((prefix) => token.startsWith(prefix));

const includesPhrase = (text: string, phrase: string): boolean => text.includes(phrase);

/**
 * Academic artifacts that are only useful when they carry context (a quantity,
 * an adjective, a verb, a negation, etc.). A bare "quices" or "examen" is a
 * topic, not a description.
 */
const ARTIFACT_GROUPS: ReadonlyArray<{ readonly stem: string; readonly group: string }> = [
  { stem: "examen", group: "evaluacion" },
  { stem: "parcial", group: "evaluacion" },
  { stem: "quiz", group: "evaluacion" },
  { stem: "quices", group: "evaluacion" },
  { stem: "tarea", group: "carga" },
  { stem: "proyecto", group: "carga" },
  { stem: "trabajo", group: "carga" },
  { stem: "laboratorio", group: "carga" },
  { stem: "lectura", group: "carga" },
  { stem: "informe", group: "carga" },
  { stem: "ensayo", group: "carga" },
  { stem: "exposicion", group: "carga" },
  { stem: "practica", group: "carga" },
  { stem: "ejercicio", group: "carga" },
];

const BARE_VERB_STEMS = [
  "explic",
  "calific",
  "evalua",
  "ensen",
  "corrig",
  "revis",
  "respond",
  "resuelv",
  "aclara",
];

const CONTEXT_NOUNS = mergeSets([
  `curso cursos materia materias clase clases escuela carrera semestre`,
]);

const DETAIL_TOKENS = mergeSets([
  `mucho mucha muchos muchas poco poca pocos pocas varios varias demasiado demasiada demasiados demasiadas bastante bastantes tres dos cuatro cinco seis siete ocho nueve diez cien mitad`,
  `bien mal`,
  `deja dejan pone ponen hace hacen usa usan califica califican evalua evaluan corrige corrigen revisa revisan responde responden aclara aclaran repone reponer reposiciona`,
  `no nunca jamas hay tiene tienen`,
]);

const DETAIL_STEMS = [
  "much",
  "poc",
  "demasiad",
  "bastant",
  "clar",
  "confus",
  "dur",
  "suav",
  "facil",
  "dificil",
  "rapid",
  "lent",
  "larg",
  "cort",
  "just",
  "injust",
  "estrict",
  "flexibl",
  "organiz",
  "desorden",
  "sorpres",
  "oral",
  "escrit",
  "grupal",
  "individual",
  "pareja",
];

const GENERIC_DESCRIPTORS = mergeSets([
  `excelente exelente bueno buena buen buenas buenos malo mala malas malos genial increible maravilloso maravillosa perfecto perfecta pesimo pesima terrible horrible regular normal mediocre aceptable peor peores`,
]);

const BRIDGE_TOKENS = mergeSets([`muy super bastante`]);

const artifactGroupFor = (token: string): string | null => {
  for (const artifact of ARTIFACT_GROUPS) {
    if (token.startsWith(artifact.stem)) return artifact.group;
  }
  return null;
};

const isBareAspectToken = (token: string): boolean =>
  artifactGroupFor(token) !== null || BARE_VERB_STEMS.some((stem) => token.startsWith(stem));

const isDetailToken = (token: string, names: Set<string>): boolean => {
  if (ROLE_NOUNS.has(token) || names.has(token) || CONTEXT_NOUNS.has(token)) {
    return false;
  }
  if (GENERIC_TOKENS.has(token) || hasPrefix(token, GENERIC_STEMS)) return false;
  if (isBareAspectToken(token)) return false;
  if (DETAIL_TOKENS.has(token) || hasPrefix(token, DETAIL_STEMS)) return true;
  if (STOP.has(token)) return false;
  if (WEAK_TOKENS.has(token) || hasPrefix(token, WEAK_STEMS)) return true;
  // Any other content token is context: a specific adjective, an object, a
  // number, a named assessment format, etc.
  return true;
};

const hasDescriptorNear = (
  tokens: readonly string[],
  index: number,
  names: Set<string>,
): boolean => {
  const start = Math.max(0, index - 3);
  const end = Math.min(tokens.length - 1, index + 3);
  for (let cursor = start; cursor <= end; cursor += 1) {
    if (cursor === index) continue;
    if (names.has(tokens[cursor])) continue;
    if (!GENERIC_DESCRIPTORS.has(tokens[cursor])) continue;
    let bridgeOk = true;
    const bridgeStart = Math.min(cursor, index) + 1;
    const bridgeEnd = Math.max(cursor, index) - 1;
    for (let bridge = bridgeStart; bridge <= bridgeEnd; bridge += 1) {
      const bridgeToken = tokens[bridge];
      if (!STOP.has(bridgeToken) && !BRIDGE_TOKENS.has(bridgeToken)) {
        bridgeOk = false;
        break;
      }
    }
    if (bridgeOk) return true;
  }
  return false;
};

const hasDetailNear = (tokens: readonly string[], index: number, names: Set<string>): boolean => {
  const start = Math.max(0, index - 3);
  const end = Math.min(tokens.length - 1, index + 3);
  for (let cursor = start; cursor <= end; cursor += 1) {
    if (cursor === index) continue;
    if (isDetailToken(tokens[cursor], names)) return true;
  }
  return hasDescriptorNear(tokens, index, names);
};

const findNameTokens = (raw: string): Set<string> => {
  const names = new Set<string>();
  const words = raw.match(/[A-Za-zÁÉÍÓÚÜáéíóúüÑñ]+/g) ?? [];
  for (let index = 0; index < words.length; index += 1) {
    const word = words[index];
    if (index === 0 || !/^[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]+$/.test(word)) continue;
    const normalized = normalize(word);
    if (!normalized) continue;
    if (STOP.has(normalized) || ROLE_NOUNS.has(normalized) || GENERIC_TOKENS.has(normalized)) {
      continue;
    }
    if (COURSE_CONTEXT.has(normalized)) continue;
    names.add(normalized);
  }
  return names;
};

const scoreTier = (tier: CommentQualityTier, reasons: readonly string[]): CommentQuality => ({
  tier,
  score: scoreForTier(tier),
  version: COMMENT_QUALITY_VERSION,
  reasons,
});

/**
 * Classifies one comment. Deterministic: the same input always returns the
 * same tier, score and reasons for a given COMMENT_QUALITY_VERSION.
 */
export const classifyReviewComment = (comment: string | null | undefined): CommentQuality => {
  const raw = comment ?? "";
  const normalized = normalize(raw);
  const tokens = normalized ? normalized.split(" ") : [];
  const tokenCount = tokens.length;
  const reasonPrefix = "comment-quality:v2";

  if (tokenCount === 0) return scoreTier("no-aporte", [`${reasonPrefix}:empty`]);

  if (PLACEHOLDERS.has(normalized) || tokens.every((token) => PLACEHOLDER_TOKENS.has(token))) {
    return scoreTier("no-aporte", [`${reasonPrefix}:placeholder`]);
  }

  if (
    /^(probando|prueba|test|testing)\b/.test(normalized) &&
    (tokenCount <= 8 || normalized.startsWith("prueba de flujo"))
  ) {
    return scoreTier("no-aporte", [`${reasonPrefix}:test-placeholder`]);
  }

  const names = findNameTokens(raw);
  const content = tokens.filter((token) => !STOP.has(token) && !ROLE_NOUNS.has(token));
  const contentCore = content.filter((token) => !names.has(token));
  const genericDensity =
    contentCore.length === 0
      ? 0
      : contentCore.filter((token) => GENERIC_TOKENS.has(token) || hasPrefix(token, GENERIC_STEMS))
          .length / contentCore.length;

  const strongMatches = new Map<string, { group: string; token: string; index: number }>();
  for (const [group, lexicon] of Object.entries(STRONG_GROUPS)) {
    for (let index = 0; index < tokens.length; index += 1) {
      const token = tokens[index];
      if (lexicon.tokens.has(token) || hasPrefix(token, lexicon.stems)) {
        const key = `${group}:${token}`;
        if (!strongMatches.has(key)) strongMatches.set(key, { group, token, index });
      }
    }
  }
  for (const phrase of STRONG_PHRASES) {
    if (includesPhrase(normalized, phrase)) {
      const key = `metodologia_materiales:${phrase}`;
      if (!strongMatches.has(key)) {
        strongMatches.set(key, { group: "metodologia_materiales", token: phrase, index: -1 });
      }
    }
  }
  const strongHits = new Set(strongMatches.keys());

  const weakHits = new Set<string>();
  for (const token of tokens) {
    if (WEAK_TOKENS.has(token) || hasPrefix(token, WEAK_STEMS)) weakHits.add(token);
  }
  for (const phrase of WEAK_PHRASES) {
    if (includesPhrase(normalized, phrase)) weakHits.add(phrase);
  }
  for (const token of tokens) {
    if (COURSE_CONTEXT.has(token)) weakHits.add(`context:${token}`);
  }

  const genericHits = new Set<string>();
  for (const token of tokens) {
    if (GENERIC_TOKENS.has(token) || hasPrefix(token, GENERIC_STEMS)) genericHits.add(token);
  }
  for (const phrase of GENERIC_PHRASES) {
    if (includesPhrase(normalized, phrase)) genericHits.add(phrase);
  }

  const audience =
    AUDIENCE_PHRASES.some((phrase) => includesPhrase(normalized, phrase)) ||
    tokens.some((token) => AUDIENCE_TOKENS.has(token));

  const digitTokens = tokens.filter((token) => /^\d+$/.test(token));
  let hasDigit = false;
  let isRating = false;
  if (digitTokens.length > 0) {
    const maskedTokens = normalize(raw.replace(RATING_RE, " rating ")).split(" ");
    const maskedDigits = maskedTokens.filter((token) => /^\d+$/.test(token));
    if (
      digitTokens.every((token) => token === "10" || token === "100") &&
      tokenCount <= 6 &&
      maskedDigits.length === 0
    ) {
      isRating = true;
    } else if (maskedDigits.length > 0) {
      hasDigit = true;
    } else {
      isRating = true;
    }
  }
  if (isRating) genericHits.add("rating");

  const anyAspect = strongHits.size > 0 || weakHits.size > 0 || audience;

  if (!anyAspect && !hasDigit) {
    if (tokenCount <= 12 && genericHits.size > 0) {
      return scoreTier("no-aporte", [`${reasonPrefix}:no-aspect`, `${reasonPrefix}:generic-only`]);
    }
    if (tokenCount <= 20 && genericDensity >= 0.6 && contentCore.length <= 12) {
      return scoreTier("no-aporte", [
        `${reasonPrefix}:no-aspect`,
        `${reasonPrefix}:generic-dominant`,
      ]);
    }
    if (tokenCount <= 3 && contentCore.length <= 3) {
      return scoreTier("no-aporte", [`${reasonPrefix}:no-aspect`, `${reasonPrefix}:too-short`]);
    }
  }

  const bareStrongMatches = Array.from(strongMatches.values()).filter((match) => {
    if (!isBareAspectToken(match.token) || match.index < 0) return false;
    return !hasDetailNear(tokens, match.index, names);
  });
  const allStrongBare = strongMatches.size > 0 && bareStrongMatches.length === strongMatches.size;
  const bareArtifactGroups = new Set(
    bareStrongMatches
      .map((match) => artifactGroupFor(match.token))
      .filter((group): group is string => group !== null),
  );

  if (allStrongBare) {
    if (audience) {
      return scoreTier("aporta", [
        `${reasonPrefix}:strong-aspect`,
        ...Array.from(strongHits).slice(0, 6),
        `${reasonPrefix}:audience`,
      ]);
    }
    if (weakHits.size > 0 || hasDigit) {
      return scoreTier("aporta-poco", [
        `${reasonPrefix}:bare-keyword`,
        `${reasonPrefix}:needs-context`,
        ...Array.from(strongHits).slice(0, 6),
      ]);
    }
    if (genericHits.size > 0 && genericDensity >= 0.6 && tokenCount <= 20) {
      if (bareArtifactGroups.size >= 2) {
        return scoreTier("aporta-poco", [
          `${reasonPrefix}:bare-keyword`,
          `${reasonPrefix}:artifact-list`,
          ...Array.from(strongHits).slice(0, 6),
        ]);
      }
      return scoreTier("no-aporte", [
        `${reasonPrefix}:bare-keyword`,
        `${reasonPrefix}:generic-dominant`,
        ...Array.from(strongHits).slice(0, 6),
      ]);
    }
    return scoreTier("aporta-poco", [
      `${reasonPrefix}:bare-keyword`,
      ...Array.from(strongHits).slice(0, 6),
    ]);
  }

  if (strongHits.size > 0 || audience || (weakHits.size > 0 && hasDigit)) {
    return scoreTier("aporta", [
      `${reasonPrefix}:strong-aspect`,
      ...Array.from(strongHits).slice(0, 6),
      ...(audience ? [`${reasonPrefix}:audience`] : []),
    ]);
  }

  if (weakHits.size > 0) {
    return scoreTier("aporta-poco", [
      `${reasonPrefix}:weak-aspect`,
      ...Array.from(weakHits).slice(0, 6),
    ]);
  }

  return scoreTier("aporta-poco", [`${reasonPrefix}:unknown-content`]);
};

/** Fixtures used by the parity/validation script and by the importer tests. */
export const REVIEW_QUALITY_EXAMPLES: ReadonlyArray<{
  readonly comment: string;
  readonly tier: CommentQualityTier;
}> = [
  { comment: "Muy buena profesora! Recomendada", tier: "no-aporte" },
  { comment: "El profe Godínez es un crack matriculen con el sin miedo", tier: "no-aporte" },
  { comment: "Ninguno", tier: "no-aporte" },
  { comment: "Excelente profesor", tier: "no-aporte" },
  { comment: "10/10", tier: "no-aporte" },
  { comment: "No lo haga compa", tier: "no-aporte" },
  { comment: "Muy irresponsable", tier: "aporta-poco" },
  { comment: "Profe Vaga", tier: "aporta-poco" },
  { comment: "Es gracioso", tier: "aporta-poco" },
  { comment: "Explica muy bien, pero califica muy duro.", tier: "aporta" },
  { comment: "Deja 3 proyectos y 2 parciales.", tier: "aporta" },
  { comment: "Es muy organizada.", tier: "aporta" },
  { comment: "Siempre responde dudas.", tier: "aporta" },
  { comment: "No explica, solo lee diapositivas.", tier: "aporta" },
  { comment: "No recomendado para Proba de Compu", tier: "aporta-poco" },
  { comment: "Nadie puede perder el curso con él.", tier: "aporta-poco" },
  { comment: "Con matricular con él ya tiene el curso ganado.", tier: "aporta-poco" },
  { comment: "Me gustó el curso.", tier: "aporta-poco" },
  { comment: "Entrega todo al final.", tier: "aporta-poco" },
  { comment: "Muy mala nota, muchas playadas en clase.", tier: "aporta-poco" },
  { comment: "Es un inútil, no explica nada y nunca responde correos.", tier: "aporta" },
  { comment: "recomendado, super buen profe muy recomendado, quices", tier: "no-aporte" },
  { comment: "quices", tier: "aporta-poco" },
  { comment: "muchos quices", tier: "aporta" },
  { comment: "quices difíciles", tier: "aporta" },
  { comment: "explica", tier: "aporta-poco" },
  { comment: "explica bien", tier: "aporta" },
  { comment: "no hace quices", tier: "aporta" },
  { comment: "quices y tareas", tier: "aporta-poco" },
  { comment: "califica duro", tier: "aporta" },
  { comment: "responde dudas", tier: "aporta" },
  { comment: "tareas", tier: "aporta-poco" },
];
