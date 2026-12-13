"""Deterministic information-value ("aporte") classifier for review comments.

No network, no external service and no machine learning. This is the Python
port of ``apps/api/src/domain/reviewQuality.ts`` (and its web mirror). Keep the
lexicons, rules and thresholds in sync and bump ``COMMENT_QUALITY_VERSION`` in
both languages when they change.

The classifier is intentionally conservative: any recognizable academic,
pedagogical, workload, support, organization or logistics signal prevents
``no-aporte``. Unknown vocabulary falls back to ``aporta-poco``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

COMMENT_QUALITY_VERSION = 2

STOP = frozenset(
    """
    el la los las un una unos unas de del en y o u que es son era ser fue sea se
    su sus lo le les al a con por para como mas pero si no muy me mi yo
    este esta estos estas ese esa su tu nosotros ustedes ellos ellas
    hay han ha he hemos estoy estan tiene tienen haber asi tambien tan tanto ya
    todavia aun pues bien cada todo toda todos todas otro otra otros otras
    cuando donde quien quienes cual cuales cuanto cuanta
    the a an and or is are was were be been it he she they we you i my his her
    their our your this that with for to of in on at as
    """.split()
)

ROLE_NOUNS = frozenset(
    """
    profe profesor profesora profesores profesoras prof docente docentes mae
    maestro maestra estudiante estudiantes gente persona personas
    """.split()
)

STRONG_GROUPS: dict[str, tuple[frozenset[str], tuple[str, ...]]] = {
    "claridad_explicacion": (
        frozenset(
            """
            explica explicando explicacion explicaciones explico ensena ensenando
            ensenanza claro clara claridad claras claros confuso confusa confusas
            confusos enreda enredado enredada enrreda enrredado enrredada
            enredarse entiende entendible comprensible incomprensible didactico
            didactica didacticos didacticas
            """.split()
        ),
        ("explic", "ensen", "aclar", "entend", "confus", "didact"),
    ),
    "metodologia_materiales": (
        frozenset(
            """
            diapositivas diapositiva presentacion presentaciones ppt powerpoint
            pdf pizarra pizarron tablero apuntes folletos libro libros videos
            video simulacion simulaciones practica practicas laboratorio
            laboratorios lab labs virtual virtuales presencial presenciales
            presencialmente virtualidad material materiales metodos metodo
            modalidad magistral invertida zoom teams meet classroom plataforma
            moodle whatsapp telegram ejemplos ejemplo actividades actividad
            interactivas interactivo interactiva interactivos dinamicas dinamico
            dinamica dinamicos giras gira lecciones leccion
            """.split()
        ),
        (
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
        ),
    ),
    "evaluacion_calificacion": (
        frozenset(
            """
            califica calificando calificacion calificaciones calificado evalua
            evaluando evaluacion evaluaciones examen examenes parcial parciales
            quiz quices puntos porcentaje ponderacion rubrica criterios justo
            justa injusto injusta injusticia riguroso rigurosa rigor duro dura
            duros duras suave suaves estricto estricta flexible exigente
            exigencia reponer repone reposicion repasos
            """.split()
        ),
        ("calific", "evalu", "examen", "parcial", "ponder", "repon"),
    ),
    "carga_trabajo": (
        frozenset(
            """
            tarea tareas proyecto proyectos trabajo trabajos informe informes brete
            bretes quices quiz ejercicios ejercicio pesado pesada pesados pesadas
            matado matada matados largas largos largo
            """.split()
        ),
        ("proyect", "ejercici"),
    ),
    "retroalimentacion_apoyo": (
        frozenset(
            """
            retroalimentacion retroalimenta retroalimentando feedback responde
            respondiendo resuelve resolviendo aclara aclarando contesta
            contestando atiende atendiendo consulta consultas disponible
            acompana acompanamiento evacua evacuan despeja despejan
            """.split()
        ),
        (
            "retroaliment",
            "respond",
            "resuelv",
            "contest",
            "atend",
            "acompan",
            "evacu",
            "despej",
        ),
    ),
    "organizacion_ritmo": (
        frozenset(
            """
            organizada organizado organizados desorganizada desorganizado
            desordenada desordenado ordenada ordenado estructura estructurado
            planifica planificacion programa cronograma calendario ritmo rapido
            rapida rapidisimo lento lenta lentos impuntual impuntuales puntual
            puntuales
            """.split()
        ),
        ("organiz", "desorden", "desorganiz", "planific", "estructur", "cronogram"),
    ),
    "asistencia_participacion": (
        frozenset(
            """
            asistencia obligatoria obligatorio obligatorios obligatorias lista
            presente presentes ausente ausencias participacion participa
            participando
            """.split()
        ),
        ("asistenc", "particip", "obligatori"),
    ),
    "contenido_nivel": (
        frozenset(
            """
            contenido contenidos basico basicos avanzada avanzado avanzados nivel
            """.split()
        ),
        ("contenid",),
    ),
    "trato_verbos_aula": (
        frozenset(
            """
            grita gritando insulta insultando humilla humillando enoja enojando
            maltrato maltrata discrimina menosprecia acosa acosador acosadores
            respeta respetando
            """.split()
        ),
        ("grit", "humill", "enoj", "maltrat", "insultand", "acosand"),
    ),
}

STRONG_PHRASES = (
    "manera de dar",
    "en word",
    "llega tarde",
    "llegar tarde",
    "llegaba tarde",
)

WEAK_TOKENS = frozenset(
    """
    facil faciles dificil dificiles divertido divertida divertidas entretenido
    entretenida entretenidas comico comica comicos aburrido aburrida aburridas
    amena ameno amenas amenos interesante interesantes amable amables humano
    humana empatico empatica respetuoso respetuosa paciente paciencia accesible
    cercana cercano atento atenta carisma carismatica carismaticos motivador
    motivadora motivadores motiva inspirador inspiradora inspiracional
    inspiradores simpatico simpatica acogedor acogedora tranquilo tranquila
    gracioso graciosa chistes chiste sabe saben conoce conocen domina dominan
    aprende aprenden aprender aprenda aprendan aprendizaje aprendiendo regalado
    regalada regalados regala barco chill vacilon vacilona easy grosero grosera
    groseros dedicada dedicado escucha escuchan preocupada preocupado preocupa
    preocupan interesado interesada ayuda ayudas ayudando ayudarte ayudar apoya
    apoyo apoyos comprensivo comprensiva agradable agradables condescendiente
    dispuesta dispuesto dominio experto experta profesional profesionales
    experiencia sencillo sencilla sencillos tuanis vacila vacilan corta cortas
    corto cortos responsable responsables irresponsable alarga tutoria tutorias
    argolla aburren aburre llevadero llevadera creativo creativa creativos
    comunicador ambiente conocedor conocedora provechosa provechosas mecanica
    mecanicas chistosa chistoso abrumador abrumadora abrumadoras historias
    anecdota anecdotas vago vaga vagos playada playadas entrega entregas tema
    temas pregunta preguntas amen relajado relajada sede habilidad habilidades
    dificultad dificultades facilidad facilisimo facilito vocacion prepotente
    humor interesa interesan estudiar escuchar disciplina profesionalismo crecer
    crezca crecimiento
    """.split()
)

WEAK_STEMS = (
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
)

WEAK_PHRASES = (
    "se pasa facil",
    "pasa facil",
    "pasar facil",
    "se pasa con",
    "se pasa",
    "pasa el curso",
    "pasar el curso",
    "piece of cake",
    "hay que ponerle",
    "estudiar solo",
    "estudiar sola",
    "aprender solo",
    "aprenda solo",
    "brinda apoyo",
    "brinda ayuda",
    "da risa",
    "cero tolerancia",
    "contando historias",
    "contar historias",
    "nadie puede perder",
    "nadie pierde",
    "curso ganado",
    "con eso pasa",
    "esta pasado",
    "no tener profesor",
    "curso importante",
    "cursos importantes",
    "me gusta",
    "me gustan",
    "me guste",
    "me gusten",
    "me gusto",
    "hizo que me gust",
    "me hizo gustar",
    "da las notas",
    "las notas",
    "notas al final",
    "notas hasta el final",
    "entrega notas",
    "entrega las notas",
)

AUDIENCE_PHRASES = (
    "primer ingreso",
    "primeros ingresos",
    "primer semestre",
    "primera vez",
    "primera ves",
    "principiantes",
    "principiante",
    "repitentes",
    "repitente",
    "recien ingresados",
    "para novatos",
    "para aprender",
    "para pasar facil",
    "pasar facil",
    "si te cuesta",
    "si le cuesta",
    "para empezar",
    "en verano",
    "si quiere pasar",
    "quieren pasar",
    "quien no sepa",
    "no sepa programar",
    "para iniciar",
)

AUDIENCE_TOKENS = frozenset(
    "principiantes principiante repitentes repitente novatos novato".split()
)

GENERIC_TOKENS = frozenset(
    """
    excelente excelentes exelente buenisimo buenisima genial perfecto perfecta
    maravilloso maravillosa increible espectacular fenomenal fabuloso fantastico
    extraordinario sobresaliente impecable excepcional crack capo cracks bueno
    buena buenos buenas buen malo mala malos malas mejor mejores peor peores
    optimo optima supremo recomendado recomendada recomendados recomendadas
    recomiendo recomendar recomiendan recomendadisimo recomendadisima
    superrecomendado recomenado matriculen matriculad matriculense matricule
    metan metase inscriban inscribanse matricular agarren tomaria tomenla lleve
    lleven eviten evite evita huyan huya corran salgan pura vida mae compa
    bacanisimo chiva chivisimo nivel dios goat cabra estrella estrellas top teja
    tejas pesimo pesima terrible horrible malisimo malisima inutil idiota
    estupido burro burra basura asco odio detesto detestable inservible
    incompetente incapaz desastre desastroso verguenza pena ladron estafador
    corrupto fatal regular normal mediocre flojo floja simple sencillamente
    simplemente sinceramente honestamente great best awesome amazing excellent
    fantastic wonderful perfect worst terrible awful horrible god diosa dios
    profe profesor profesora profesores profesoras prof docente docentes maestro
    maestra
    """.split()
)

GENERIC_STEMS = (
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
)

GENERIC_PHRASES = ("no lo haga", "no lo hagan", "vale la pena", "100%", "sin miedo")

COURSE_CONTEXT = frozenset("proba utn".split())

PLACEHOLDER_TOKENS = frozenset(
    "ninguno ninguna na n a sin comentario nada no comenta ningun ningunos ningunas".split()
)

PLACEHOLDERS = frozenset(
    {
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
    }
)

RATING_RE = re.compile(
    r"\b\d+\s*/\s*10\b|\b100\s*%|\b\d+\s*%\s*recomend|\b\d+\s+estrellas?\b",
    re.IGNORECASE,
)

ARTIFACT_GROUPS = (
    ("examen", "evaluacion"),
    ("parcial", "evaluacion"),
    ("quiz", "evaluacion"),
    ("quices", "evaluacion"),
    ("tarea", "carga"),
    ("proyecto", "carga"),
    ("trabajo", "carga"),
    ("laboratorio", "carga"),
    ("lectura", "carga"),
    ("informe", "carga"),
    ("ensayo", "carga"),
    ("exposicion", "carga"),
    ("practica", "carga"),
    ("ejercicio", "carga"),
)

BARE_VERB_STEMS = (
    "explic",
    "calific",
    "evalua",
    "ensen",
    "corrig",
    "revis",
    "respond",
    "resuelv",
    "aclara",
)

CONTEXT_NOUNS = frozenset(
    "curso cursos materia materias clase clases escuela carrera semestre".split()
)

DETAIL_TOKENS = frozenset(
    """
    mucho mucha muchos muchas poco poca pocos pocas varios varias demasiado
    demasiada demasiados demasiadas bastante bastantes tres dos cuatro cinco
    seis siete ocho nueve diez cien mitad bien mal deja dejan pone ponen hace
    hacen usa usan califica califican evalua evaluan corrige corrigen revisa
    revisan responde responden aclara aclaran repone reponer reposiciona no
    nunca jamas hay tiene tienen
    """.split()
)

DETAIL_STEMS = (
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
)

GENERIC_DESCRIPTORS = frozenset(
    """
    excelente exelente bueno buena buen buenas buenos malo mala malas malos
    genial increible maravilloso maravillosa perfecto perfecta pesimo pesima
    terrible horrible regular normal mediocre aceptable peor peores
    """.split()
)

BRIDGE_TOKENS = frozenset("muy super bastante".split())


def _artifact_group(token: str) -> str | None:
    for stem, group in ARTIFACT_GROUPS:
        if token.startswith(stem):
            return group
    return None


def _is_bare_aspect_token(token: str) -> bool:
    return _artifact_group(token) is not None or any(
        token.startswith(stem) for stem in BARE_VERB_STEMS
    )


def _is_detail_token(token: str, names: frozenset[str]) -> bool:
    if token in ROLE_NOUNS or token in names or token in CONTEXT_NOUNS:
        return False
    if token in GENERIC_TOKENS or _has_prefix(token, GENERIC_STEMS):
        return False
    if _is_bare_aspect_token(token):
        return False
    if token in DETAIL_TOKENS or _has_prefix(token, DETAIL_STEMS):
        return True
    if token in STOP:
        return False
    if token in WEAK_TOKENS or _has_prefix(token, WEAK_STEMS):
        return True
    return True


def _has_descriptor_near(
    tokens: list[str], index: int, names: frozenset[str]
) -> bool:
    start = max(0, index - 3)
    end = min(len(tokens) - 1, index + 3)
    for cursor in range(start, end + 1):
        if cursor == index:
            continue
        if tokens[cursor] in names:
            continue
        if tokens[cursor] not in GENERIC_DESCRIPTORS:
            continue
        bridge_start = min(cursor, index) + 1
        bridge_end = max(cursor, index) - 1
        bridge_ok = True
        for bridge in range(bridge_start, bridge_end + 1):
            bridge_token = tokens[bridge]
            if bridge_token not in STOP and bridge_token not in BRIDGE_TOKENS:
                bridge_ok = False
                break
        if bridge_ok:
            return True
    return False


def _has_detail_near(
    tokens: list[str], index: int, names: frozenset[str]
) -> bool:
    start = max(0, index - 3)
    end = min(len(tokens) - 1, index + 3)
    for cursor in range(start, end + 1):
        if cursor == index:
            continue
        if _is_detail_token(tokens[cursor], names):
            return True
    return _has_descriptor_near(tokens, index, names)


@dataclass(frozen=True)
class CommentQuality:
    tier: str
    score: int
    version: int
    reasons: tuple[str, ...]


def _score_tier(tier: str, reasons: tuple[str, ...]) -> CommentQuality:
    score = 0 if tier == "no-aporte" else 50 if tier == "aporta-poco" else 100
    return CommentQuality(tier=tier, score=score, version=COMMENT_QUALITY_VERSION, reasons=reasons)


def normalize(value: str | None) -> str:
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(char for char in text if not unicodedata.combining(char)).lower()
    text = re.sub(r"https?://\S+|www\.\S+", " url ", text)
    text = text.replace(".", " ")
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return " ".join(re.sub(r"(.)\1{2,}", r"\1", token) for token in text.split())


def _has_prefix(token: str, prefixes: tuple[str, ...]) -> bool:
    return any(token.startswith(prefix) for prefix in prefixes)


def _find_name_tokens(raw: str) -> frozenset[str]:
    names: set[str] = set()
    words = re.findall(r"[A-Za-zÁÉÍÓÚÜáéíóúüÑñ]+", raw)
    for index, word in enumerate(words):
        if (
            index == 0
            or not word[:1].isupper()
            or word != word[:1] + word[1:].lower()
        ):
            continue
        normalized = normalize(word)
        if not normalized:
            continue
        if normalized in STOP or normalized in ROLE_NOUNS or normalized in GENERIC_TOKENS:
            continue
        if normalized in COURSE_CONTEXT:
            continue
        names.add(normalized)
    return frozenset(names)


def classify_comment_value(comment: str | None) -> CommentQuality:
    """Classify one comment. Deterministic for a given rules version."""
    raw = comment or ""
    normalized = normalize(raw)
    tokens = normalized.split() if normalized else []
    token_count = len(tokens)
    prefix = "comment-quality:v2"

    if token_count == 0:
        return _score_tier("no-aporte", (f"{prefix}:empty",))

    if normalized in PLACEHOLDERS or set(tokens) <= PLACEHOLDER_TOKENS:
        return _score_tier("no-aporte", (f"{prefix}:placeholder",))

    if re.match(r"^(probando|prueba|test|testing)\b", normalized) and (
        token_count <= 8 or normalized.startswith("prueba de flujo")
    ):
        return _score_tier("no-aporte", (f"{prefix}:test-placeholder",))

    names = _find_name_tokens(raw)
    content = [token for token in tokens if token not in STOP and token not in ROLE_NOUNS]
    content_core = [token for token in content if token not in names]
    generic_density = (
        sum(
            1
            for token in content_core
            if token in GENERIC_TOKENS or _has_prefix(token, GENERIC_STEMS)
        )
        / len(content_core)
        if content_core
        else 0.0
    )

    strong_matches: dict[str, tuple[str, str, int]] = {}
    for group, (lexicon, stems) in STRONG_GROUPS.items():
        for index, token in enumerate(tokens):
            if token in lexicon or _has_prefix(token, stems):
                key = f"{group}:{token}"
                if key not in strong_matches:
                    strong_matches[key] = (group, token, index)
    for phrase in STRONG_PHRASES:
        if phrase in normalized:
            key = f"metodologia_materiales:{phrase}"
            if key not in strong_matches:
                strong_matches[key] = ("metodologia_materiales", phrase, -1)
    strong_hits = set(strong_matches)

    weak_hits: set[str] = set()
    for token in tokens:
        if token in WEAK_TOKENS or _has_prefix(token, WEAK_STEMS):
            weak_hits.add(token)
    for phrase in WEAK_PHRASES:
        if phrase in normalized:
            weak_hits.add(phrase)
    for token in tokens:
        if token in COURSE_CONTEXT:
            weak_hits.add(f"context:{token}")

    generic_hits: set[str] = set()
    for token in tokens:
        if token in GENERIC_TOKENS or _has_prefix(token, GENERIC_STEMS):
            generic_hits.add(token)
    for phrase in GENERIC_PHRASES:
        if phrase in normalized:
            generic_hits.add(phrase)

    audience = any(phrase in normalized for phrase in AUDIENCE_PHRASES) or any(
        token in AUDIENCE_TOKENS for token in tokens
    )

    digit_tokens = [token for token in tokens if token.isdigit()]
    has_digit = False
    is_rating = False
    if digit_tokens:
        masked_tokens = normalize(RATING_RE.sub(" rating ", raw)).split()
        masked_digits = [token for token in masked_tokens if token.isdigit()]
        if (
            all(token in {"10", "100"} for token in digit_tokens)
            and token_count <= 6
            and not masked_digits
        ):
            is_rating = True
        elif masked_digits:
            has_digit = True
        else:
            is_rating = True
    if is_rating:
        generic_hits.add("rating")

    any_aspect = bool(strong_hits or weak_hits or audience)

    if not any_aspect and not has_digit:
        if token_count <= 12 and generic_hits:
            return _score_tier(
                "no-aporte",
                (f"{prefix}:no-aspect", f"{prefix}:generic-only"),
            )
        if token_count <= 20 and generic_density >= 0.6 and len(content_core) <= 12:
            return _score_tier(
                "no-aporte",
                (f"{prefix}:no-aspect", f"{prefix}:generic-dominant"),
            )
        if token_count <= 3 and len(content_core) <= 3:
            return _score_tier(
                "no-aporte",
                (f"{prefix}:no-aspect", f"{prefix}:too-short"),
            )

    bare_strong = [
        (group, token, index)
        for group, token, index in strong_matches.values()
        if _is_bare_aspect_token(token)
        and index >= 0
        and not _has_detail_near(tokens, index, names)
    ]
    all_strong_bare = bool(strong_matches) and len(bare_strong) == len(strong_matches)

    if all_strong_bare:
        if audience:
            return _score_tier(
                "aporta",
                (
                    f"{prefix}:strong-aspect",
                    *sorted(strong_hits)[:6],
                    f"{prefix}:audience",
                ),
            )
        if weak_hits or has_digit:
            return _score_tier(
                "aporta-poco",
                (
                    f"{prefix}:bare-keyword",
                    f"{prefix}:needs-context",
                    *sorted(strong_hits)[:6],
                ),
            )
        if generic_hits and generic_density >= 0.6 and token_count <= 20:
            artifact_groups = {
                group
                for group in (_artifact_group(token) for _, token, _ in bare_strong)
                if group is not None
            }
            if len(artifact_groups) >= 2:
                return _score_tier(
                    "aporta-poco",
                    (
                        f"{prefix}:bare-keyword",
                        f"{prefix}:artifact-list",
                        *sorted(strong_hits)[:6],
                    ),
                )
            return _score_tier(
                "no-aporte",
                (
                    f"{prefix}:bare-keyword",
                    f"{prefix}:generic-dominant",
                    *sorted(strong_hits)[:6],
                ),
            )
        return _score_tier(
            "aporta-poco",
            (f"{prefix}:bare-keyword", *sorted(strong_hits)[:6]),
        )

    if strong_hits or audience or (weak_hits and has_digit):
        reasons = [f"{prefix}:strong-aspect", *sorted(strong_hits)[:6]]
        if audience:
            reasons.append(f"{prefix}:audience")
        return _score_tier("aporta", tuple(reasons))

    if weak_hits:
        return _score_tier(
            "aporta-poco",
            (f"{prefix}:weak-aspect", *sorted(weak_hits)[:6]),
        )

    return _score_tier("aporta-poco", (f"{prefix}:unknown-content",))


def is_low_value_comment(comment: str | None) -> bool:
    """True only for the conservative ``no-aporte`` tier."""
    return classify_comment_value(comment).tier == "no-aporte"


if __name__ == "__main__":
    examples = (
        ("Muy buena profesora! Recomendada", "no-aporte"),
        ("El profe Godínez es un crack matriculen con el sin miedo", "no-aporte"),
        ("Ninguno", "no-aporte"),
        ("Excelente profesor", "no-aporte"),
        ("10/10", "no-aporte"),
        ("No lo haga compa", "no-aporte"),
        ("Muy irresponsable", "aporta-poco"),
        ("Profe Vaga", "aporta-poco"),
        ("Es gracioso", "aporta-poco"),
        ("Explica muy bien, pero califica muy duro.", "aporta"),
        ("Deja 3 proyectos y 2 parciales.", "aporta"),
        ("Es muy organizada.", "aporta"),
        ("Siempre responde dudas.", "aporta"),
        ("No explica, solo lee diapositivas.", "aporta"),
        ("No recomendado para Proba de Compu", "aporta-poco"),
        ("Nadie puede perder el curso con él.", "aporta-poco"),
        ("Con matricular con él ya tiene el curso ganado.", "aporta-poco"),
        ("Me gustó el curso.", "aporta-poco"),
        ("Entrega todo al final.", "aporta-poco"),
        ("Muy mala nota, muchas playadas en clase.", "aporta-poco"),
        ("Es un inútil, no explica nada y nunca responde correos.", "aporta"),
        ("recomendado, super buen profe muy recomendado, quices", "no-aporte"),
        ("quices", "aporta-poco"),
        ("muchos quices", "aporta"),
        ("quices difíciles", "aporta"),
        ("explica", "aporta-poco"),
        ("explica bien", "aporta"),
        ("no hace quices", "aporta"),
        ("quices y tareas", "aporta-poco"),
        ("califica duro", "aporta"),
        ("responde dudas", "aporta"),
        ("tareas", "aporta-poco"),
    )
    failures = 0
    for comment, expected in examples:
        result = classify_comment_value(comment)
        if result.tier != expected:
            failures += 1
            print(f"FAIL {result.tier} != {expected} | {comment}")
    print(f"fixtures={len(examples)} failures={failures}")
    raise SystemExit(1 if failures else 0)

