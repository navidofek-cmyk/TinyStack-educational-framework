# Tento soubor řeší KONFIGURACI — načítání nastavení z .env souboru.
#
# Co je .env soubor?
# ===================
# Soubor s proměnnými prostředí (environment variables).
# Ukládají se tam "tajné" hodnoty které nechceš mít v kódu:
#   SECRET_KEY=moje_tajne_heslo_123
#   DB_PATH=blog.db
#   DEBUG=true
#   PORT=8000
#
# Proč ne přímo v kódu?
# - Kód jde na GitHub (veřejně) — hesla tam nepatří
# - Každé prostředí (dev/test/produkce) má jiné hodnoty
# - Snadno změníš nastavení bez změny kódu
#
# Analogie: Recept vs. suroviny.
# Recept (kód) je vždy stejný.
# Suroviny (.env) se liší — doma jiné než v restauraci.

import os
from dataclasses import dataclass, field


@dataclass
class Settings:
    """
    Třída pro konfiguraci aplikace.
    dataclass automaticky vytvoří __init__, __repr__ atd.

    Hodnoty se načítají z:
    1. .env souboru (pokud existuje)
    2. Proměnných prostředí (os.environ)
    3. Výchozích hodnot zde
    """

    # Tajný klíč pro podepisování tokenů (auth)
    secret_key: str = "change-me-in-production"

    # Cesta k databázovému souboru
    db_path: str = ":memory:"

    # Debug režim — více výpisů, detailní chyby
    debug: bool = False

    # Host a port pro server
    host: str = "0.0.0.0"
    port: int = 8888

    # Název aplikace
    app_name: str = "TinyStack App"

    # Interní: seznam načtených proměnných (pro __repr__)
    _loaded_from: list = field(default_factory=list, repr=False)

    @classmethod
    def from_env(cls, env_file: str = ".env") -> "Settings":
        """
        Načte nastavení z .env souboru a proměnných prostředí.

        Pořadí priority (od nejnižší po nejvyšší):
        1. Výchozí hodnoty v dataclass
        2. .env soubor
        3. Skutečné proměnné prostředí (os.environ) — přepíší .env

        Je to jako vrstvy oblečení — vrchní vrstva vyhraje.
        """
        # Načteme .env soubor pokud existuje
        env_vars = {}
        if os.path.exists(env_file):
            env_vars = cls._parse_env_file(env_file)

        # os.environ přepíše hodnoty z .env
        env_vars.update(os.environ)

        # Sestavíme kwargs pro dataclass
        kwargs = {}
        loaded = []

        # Mapování: jméno v .env -> atribut v Settings -> typ
        field_map = {
            "SECRET_KEY": ("secret_key", str),
            "DB_PATH": ("db_path", str),
            "DEBUG": ("debug", cls._parse_bool),
            "HOST": ("host", str),
            "PORT": ("port", int),
            "APP_NAME": ("app_name", str),
        }

        for env_key, (attr, converter) in field_map.items():
            if env_key in env_vars:
                kwargs[attr] = converter(env_vars[env_key])
                loaded.append(env_key)

        settings = cls(**kwargs)
        settings._loaded_from = loaded
        return settings

    @staticmethod
    def _parse_env_file(path: str) -> dict:
        """
        Parsuje .env soubor na slovník.

        Formát:
            # Komentář
            KLIC=hodnota
            KLIC2="hodnota s mezerami"
        """
        result = {}
        with open(path, encoding="utf-8") as f:
            for line in f:
                # Odstraníme bílé znaky a přeskočíme prázdné řádky a komentáře
                line = line.strip()
                if not line or line.startswith("#"):
                    continue

                # Rozdělíme na klíč a hodnotu (jen první =)
                if "=" not in line:
                    continue

                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip()

                # Odstraníme uvozovky pokud existují
                if (value.startswith('"') and value.endswith('"')) or (
                    value.startswith("'") and value.endswith("'")
                ):
                    value = value[1:-1]

                result[key] = value
        return result

    @staticmethod
    def _parse_bool(value: str) -> bool:
        """Převede textový boolean na Python bool."""
        return value.lower() in ("1", "true", "yes", "on")


# Globální instance nastavení — načte se při importu
# Lze přepsat: settings = Settings.from_env(".env.test")
settings = Settings.from_env()
