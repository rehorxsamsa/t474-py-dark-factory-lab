"""Quiz questions and glossary terms per chapter, keyed by the chapter file stem."""

from quiz_part1 import (
    GLOSSARY_1,
    GLOSSARY_2,
    GLOSSARY_3,
    GLOSSARY_4,
    QUIZ_1,
    QUIZ_2,
    QUIZ_3,
    QUIZ_4,
)
from quiz_part2 import (
    GLOSSARY_5,
    GLOSSARY_6,
    GLOSSARY_7,
    GLOSSARY_8,
    GLOSSARY_9,
    QUIZ_5,
    QUIZ_6,
    QUIZ_7,
    QUIZ_8,
    QUIZ_9,
)

KEYS = (
    "01-uvod",
    "02-instalace",
    "03-architektura",
    "04-varianta-a",
    "05-varianta-b",
    "06-holdout",
    "07-guardrails",
    "08-metriky-a-demo",
    "09-ai-v-praxi",
)
QUIZ: dict[str, list[tuple[str, str]]] = dict(
    zip(KEYS, (QUIZ_1, QUIZ_2, QUIZ_3, QUIZ_4, QUIZ_5, QUIZ_6, QUIZ_7, QUIZ_8, QUIZ_9), strict=True)
)
GLOSSARY: dict[str, list[tuple[str, str]]] = dict(
    zip(
        KEYS,
        (
            GLOSSARY_1,
            GLOSSARY_2,
            GLOSSARY_3,
            GLOSSARY_4,
            GLOSSARY_5,
            GLOSSARY_6,
            GLOSSARY_7,
            GLOSSARY_8,
            GLOSSARY_9,
        ),
        strict=True,
    )
)
