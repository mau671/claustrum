"""Seeded ficha PDF URLs harvested by web search (route ``seed-pdf``).

Origin: cosecha web dic-2026 (websearch por carrera/escuela) verificada en
vivo el 2026-12-11: cada URL se descargó por ``requests`` (200 + ``%PDF``),
se confirmó el código de carrera en el texto (pypdf) y se parseó con el
parser de producción de fichas antes de registrarla aquí. Las URLs semilla
verificadas tienen precedencia sobre la adivinación de patrones
(``ficha_pdf_candidates``): el pipeline las intenta primero tras las vías
HTML. Si una semilla deja de responder, se cae a los patrones y queda
registrado en el manifiesto/coverage.

``00093`` (Bibliotecología NTIC): ficha 2025 del plan modificado (II-2025);
reemplaza a la ed. 2021 previa, que ya no se siembra.
"""

from __future__ import annotations

# career code -> [ficha URLs in preference order]
SEED_FICHA_URLS: dict[str, list[str]] = {
    # ECEN
    "00010": [
        "https://www.uned.ac.cr/sites/default/files/content/Ficha%20profesiogr%C3%A1fica%20Administracion%20de%20servicios%20de%20salud,%20edici%C3%B3n%202023_0.pdf"
    ],
    "00025": [
        "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/Desplegable%202026%20Ense%C3%B1anza%20de%20la%20matem%C3%A1tica.pdf",
        "https://uned.ac.cr/sites/default/files/2025-04/EM%20desplegable_2025.pdf",
    ],
    "00027": [
        "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/brochure_ens_ciencias_naturales_nuevo_2023.pdf",
        "http://ecen.uned.ac.cr/sites/ecen/files/content/documents/brochure_ens_ciencias_naturales_nuevo_2023.pdf",
    ],
    "00065": [
        "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/FP_IngAgronomica2026.pdf"
    ],
    "00113": [
        "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/Estructura%20curricular%20BIT%20-%202025-2026.pdf",
        "https://www.uned.ac.cr/sites/default/files/2025-02/ecen-telecomunicaciones-estructura%20curricular-BIT-2024-ver-1.1.pdf",
    ],
    "00087": [
        "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/Ficha_profesiografica_Informatica_diplomado_act-2025.pdf"
    ],
    "00088": [
        "https://www.uned.ac.cr/sites/default/files/2024-02/Ficha%20profesiogr%C3%A1fica%20Ingenieria%20informatica%20bachillerato%2C%20edici%C3%B3n%202024.pdf"
    ],
    "00090": [
        "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/Ficha_profesiografica_Ingenieria_informatica_administracion_proyectos_edicion_2024.pdf"
    ],
    "00091": [
        "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/Ficha_profesiografica_Ingenieria_informatica_y_calidad_software_edicion_2024.pdf"
    ],
    "00092": [
        "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/Ficha_profesiografica_Ingenieria_informatica_y_desarrollo_de_aplicaciones_web_edicion_2024.pdf"
    ],
    "00135": [
        "https://www.uned.ac.cr/sites/default/files/2024-07/Ficha_profesiografica_Sistemas_de_Informacion_en_Salud_2024.pdf"
    ],
    # ECA (00004: plan vigente desde la transición 2022; códigos coinciden
    # con el plan actual publicado por la carrera)
    "00004": [
        "https://feriavocacional.uned.ac.cr/wp-content/uploads/2021/12/Ficha-profesiografica-Administracion-de-Empresas-diplomado-edicion-2022.pdf"
    ],
    # ECSH (una misma ficha cubre varios códigos de la misma carrera)
    "00068": [
        "https://www.uned.ac.cr/sites/default/files/2023-02/Ficha%20profesiogr%C3%A1fica%20%20Ciencias%20policiales%2C%20edici%C3%B3n%202023.pdf"
    ],
    "00102": [
        "https://www.uned.ac.cr/sites/default/files/2023-02/Ficha%20profesiogr%C3%A1fica%20%20Ciencias%20policiales%2C%20edici%C3%B3n%202023.pdf"
    ],
    "00103": [
        "https://www.uned.ac.cr/sites/default/files/2023-02/Ficha%20profesiogr%C3%A1fica%20%20Ciencias%20policiales%2C%20edici%C3%B3n%202023.pdf"
    ],
    "00107": [
        "https://www.uned.ac.cr/sites/default/files/2023-02/Ficha%20profesiogr%C3%A1fica%20Ciencias%20criminologicas%202023.pdf"
    ],
    "00108": [
        "https://www.uned.ac.cr/sites/default/files/2023-02/Ficha%20profesiogr%C3%A1fica%20Ciencias%20criminologicas%202023.pdf"
    ],
    "00109": [
        "https://www.uned.ac.cr/sites/default/files/2023-02/Ficha%20profesiogr%C3%A1fica%20Ciencias%20criminologicas%202023.pdf"
    ],
    "00093": [
        "https://uned.ac.cr/sites/default/files/2025-05/Fichas%20Bibliotecologia%20nuevas%20tecnologias-2025.pdf"
    ],
    "00094": [
        "https://uned.ac.cr/sites/default/files/2025-05/Fichas%20Bibliotecologia%20bibliotecas%20educativas-2025.pdf"
    ],
    "00111": [
        "https://uned.ac.cr/sites/default/files/2021-12/Ficha%20Profesiogr%C3%A1fica%20Ejecuci%C3%B3n%20y%20Docencia%20Musical%2C%20edici%C3%B3n%202022.pdf"
    ],
    "00112": ["https://uned.ac.cr/sites/default/files/2025-06/Gestion%20secretarial.pdf"],
    "00080": [
        "https://uned.ac.cr/sites/default/files/2026-03/Gestion%20turistica%20sostenible.pdf"
    ],
    "00110": [
        "https://uned.ac.cr/sites/default/files/2026-03/Gestion%20y%20gerencia%20del%20turismo%20sostenible.pdf"
    ],
    "00099": [
        "https://uned.ac.cr/sites/default/files/2024-02/Ficha%20profesiogra%CC%81fica%20Ensenanza%20del%20ingles%2C%20edicio%CC%81n%202024.pdf"
    ],
    "00136": ["https://uned.ac.cr/sites/default/files/2025-03/Salidas%20Laterales%20.pdf"],
    "00137": ["https://uned.ac.cr/sites/default/files/2025-03/Salidas%20Laterales%20.pdf"],
    "00139": [
        "https://uned.ac.cr/sites/default/files/2023-02/Ficha%20profesiogr%C3%A1fica%20%20Ensenanza%20del%20frances%2C%20edici%C3%B3n%202023.pdf"
    ],
    # ECE
    "00072": [
        "https://www.uned.ac.cr/sites/default/files/2026-03/licenciatura_en_docenci%CC%81a_profesiografica2026.pdf"
    ],
    "00104": [
        "https://www.uned.ac.cr/sites/default/files/2026-02/ficha-profesiografica-estudios-sociales-educacion-civica2026.pdf"
    ],
}
