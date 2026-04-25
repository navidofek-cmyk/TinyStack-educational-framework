# Tento soubor implementuje TEMPLATE ENGINE — generátor HTML.
#
# Co je template engine?
# =======================
# Šablona (template) = HTML soubor s mezerami pro data.
# Template engine = stroj který vyplní mezery daty a vrátí hotové HTML.
#
# Příklad šablony:
#   <h1>Vítej, {{ jmeno }}!</h1>
#   {% if admin %}
#   <a href="/admin">Admin panel</a>
#   {% endif %}
#   <ul>
#   {% for post in posts %}
#   <li>{{ post.title }}</li>
#   {% endfor %}
#   </ul>
#
# Známé template enginy: Jinja2, Django templates, Mako
# My implementujeme jednoduchý vlastní.
#
# Klíčový koncept: XSS ochrana (Cross-Site Scripting)
# Útočník může vložit: jmeno = "<script>alert('hack')</script>"
# Escapování: < -> &lt;, > -> &gt; -> prohlížeč zobrazí text, nespustí script

import html
import os
import re


def escape(value) -> str:
    """
    Escapuje HTML speciální znaky pro bezpečné vložení do HTML.
    Chrání před XSS útoky.

    < -> &lt;   > -> &gt;   & -> &amp;   " -> &quot;
    """
    if value is None:
        return ""
    # html.escape() je standardní Python funkce pro HTML escapování
    return html.escape(str(value))


class Template:
    """
    Jednoduchý template engine.

    Podporované tagy:
        {{ promenna }}          — výpis hodnoty (s escapováním)
        {{ promenna|safe }}     — výpis bez escapování (pro HTML obsah)
        {% if podminka %}       — podmíněné zobrazení
        {% else %}
        {% endif %}
        {% for item in seznam %} — smyčka
        {% endfor %}
        {% block name %}        — blok pro dědičnost šablon
        {% extends "base.html" %} — dědičnost šablon
    """

    def __init__(self, content: str, template_dir: str = "templates"):
        # Obsah šablony (HTML text)
        self.content = content
        # Adresář kde hledáme šablony
        self.template_dir = template_dir

    @classmethod
    def from_file(cls, filename: str, template_dir: str = "templates") -> "Template":
        """Načte šablonu ze souboru."""
        path = os.path.join(template_dir, filename)
        if not os.path.exists(path):
            raise FileNotFoundError(f"Šablona nenalezena: {path}")
        with open(path, encoding="utf-8") as f:
            return cls(f.read(), template_dir)

    def render(self, **context) -> str:
        """
        Vykreslí šablonu s danými proměnnými.
        context = slovník proměnných {jmeno: "Honza", posts: [...]}
        """
        content = self.content

        # 1. Zpracujeme extends (dědičnost)
        content = self._process_extends(content, context)

        # 2. Zpracujeme for smyčky
        content = self._process_for(content, context)

        # 3. Zpracujeme if podmínky
        content = self._process_if(content, context)

        # 4. Nahradíme {{ proměnné }}
        content = self._process_variables(content, context)

        return content

    def _process_extends(self, content: str, context: dict) -> str:
        """Zpracuje {% extends "base.html" %} — dědičnost šablon."""
        match = re.search(r'\{%\s*extends\s+"([^"]+)"\s*%\}', content)
        if not match:
            return content

        parent_file = match.group(1)
        try:
            parent = Template.from_file(parent_file, self.template_dir)
        except FileNotFoundError:
            # Pokud rodičovská šablona neexistuje, ignorujeme extends
            return content.replace(match.group(0), "")

        # Najdeme bloky v potomkovi
        child_blocks = self._extract_blocks(content)

        # Nahradíme bloky v rodiči bloky z potomka
        parent_content = parent.content
        for block_name, block_content in child_blocks.items():
            parent_content = re.sub(
                rf"\{{%\s*block\s+{block_name}\s*%\}}.*?\{{%\s*endblock\s*%\}}",
                block_content,
                parent_content,
                flags=re.DOTALL,
            )

        return parent_content

    def _extract_blocks(self, content: str) -> dict:
        """Extrahuje {% block name %}obsah{% endblock %} ze šablony."""
        blocks = {}
        pattern = r"\{%\s*block\s+(\w+)\s*%\}(.*?)\{%\s*endblock\s*%\}"
        for match in re.finditer(pattern, content, re.DOTALL):
            blocks[match.group(1)] = match.group(2)
        return blocks

    def _process_for(self, content: str, context: dict) -> str:
        """
        Zpracuje {% for item in seznam %}...{% endfor %}.

        re.DOTALL = tečka . odpovídá i novým řádkům (víceřádkový obsah bloku)
        """
        pattern = r"\{%\s*for\s+(\w+)\s+in\s+(\w+)\s*%\}(.*?)\{%\s*endfor\s*%\}"

        def replace_for(match):
            var_name = match.group(1)  # "item"
            list_name = match.group(2)  # "seznam"
            block = match.group(3)  # obsah smyčky

            items = context.get(list_name, [])
            if not items:
                return ""

            # Pro každý prvek vykreslíme blok
            result = []
            for item in items:
                # Dočasně přidáme proměnnou smyčky do kontextu
                loop_context = {**context, var_name: item}
                rendered = self._process_variables(block, loop_context)
                result.append(rendered)
            return "".join(result)

        return re.sub(pattern, replace_for, content, flags=re.DOTALL)

    def _process_if(self, content: str, context: dict) -> str:
        """Zpracuje {% if podminka %}...{% else %}...{% endif %}."""
        # Vzor s volitelnou {% else %} větví
        pattern = (
            r"\{%\s*if\s+(\w+)\s*%\}"
            r"(.*?)"
            r"(?:\{%\s*else\s*%\}(.*?))?"
            r"\{%\s*endif\s*%\}"
        )

        def replace_if(match):
            condition_var = match.group(1)  # název proměnné
            if_block = match.group(2)  # obsah if větve
            else_block = match.group(3) or ""  # obsah else větve (volitelná)

            # Vyhodnotíme podmínku — je proměnná pravdivá?
            condition = bool(context.get(condition_var))

            return if_block if condition else else_block

        return re.sub(pattern, replace_if, content, flags=re.DOTALL)

    def _process_variables(self, content: str, context: dict) -> str:
        """
        Nahradí {{ proměnné }} jejich hodnotami.

        Podporuje:
            {{ jmeno }}          — escapovaná hodnota
            {{ jmeno|safe }}     — neescapovaná hodnota (pro HTML)
            {{ post.title }}     — přístup k atributu objektu
        """

        def replace_var(match):
            expr = match.group(1).strip()  # "jmeno" nebo "jmeno|safe"

            # Zkontrolujeme |safe filter
            safe = False
            if expr.endswith("|safe"):
                safe = True
                expr = expr[:-5].strip()

            # Podpora tečkové notace: post.title -> context["post"].title
            value = self._resolve_expr(expr, context)

            if safe:
                return str(value) if value is not None else ""
            return escape(value)

        return re.sub(r"\{\{\s*(.*?)\s*\}\}", replace_var, content)

    def _resolve_expr(self, expr: str, context: dict):
        """
        Přeloží výraz jako 'post.title' nebo 'user' na hodnotu.
        Podporuje víceúrovňový přístup: a.b.c
        """
        parts = expr.split(".")
        value = context.get(parts[0])
        if value is None:
            return ""

        # Pro každou další část použijeme getattr nebo dict get
        for part in parts[1:]:
            if isinstance(value, dict):
                value = value.get(part, "")
            else:
                value = getattr(value, part, "")

        return value


class HTMLResponse:
    """
    HTTP Response s HTML obsahem.
    Nastaví správný Content-Type hlavičku.
    """

    def __init__(self, content: str, status_code: int = 200):
        self.content = content
        self.status_code = status_code

    def to_response(self):
        """Převede na Response objekt."""
        from .http import Response

        return Response(
            self.content,
            status_code=self.status_code,
            headers={"Content-Type": "text/html; charset=utf-8"},
        )
