# AI Setup Radar

**Encuentra qué cambió en Claude y en la IA, y te dice a cuáles de tus skills, plugins y proyectos les afecta.**

[Read in English](README.md)

Claude cambia cada pocas semanas. Una skill que ayudaba al modelo del año pasado puede estorbar al de hoy, el modelo que llama tu código se retira, y la skill que copiaste de GitHub se corrige sin que te enteres. Si no te dedicas a la IA de tiempo completo, lo descubres cuando algo falla.

AI Setup Radar es un plugin para [Claude Code](https://code.claude.com/docs/en/overview) que vigila por ti. Mira lo que tienes en tu computadora y mira las noticias, y te informa solo de lo que se cruza: nueve puntos como máximo, cada uno con su enlace, su fecha, el archivo tuyo que toca y el cambio que propone. Nada cambia hasta que tú lo digas.

## Instalar

En la terminal, escribe esto en Claude Code:

```text
/plugin install ai-setup-radar --marketplace AlbertEinstein329/Claude-News
```

Si tu versión es anterior a la 2.1.275, usa estas dos líneas:

```text
/plugin marketplace add AlbertEinstein329/Claude-News
/plugin install ai-setup-radar@ai-setup-radar
```

Sin la terminal:

- **App de escritorio:** en la barra lateral, entra en **Plugins** (o **Customize** > **Plugins**), elige **Add** > **Add marketplace**, escribe `AlbertEinstein329/Claude-News` y añade `ai-setup-radar`. Después abre una sesión local nueva en la pestaña **Code**.
- **VS Code:** escribe `/plugins`, añade `AlbertEinstein329/Claude-News` en **Marketplaces** e instala `ai-setup-radar` desde **Plugins**.

Necesita Python 3.9 o posterior. En Windows se instala con `winget install Python.Python.3.13`.

Sus listas de personas y fuentes también se hacen viejas, así que activa las actualizaciones: en la terminal, escribe `/plugin`, entra en **Marketplaces**, elige `ai-setup-radar` y activa la actualización automática (*auto-update*).

## Usar

```text
/ai-setup-radar:scan
```

También puedes preguntarlo: "¿qué hay de nuevo en Claude que me sirva?" o "¿alguna de mis skills se quedó atrás?".

El informe sale en tu idioma. Un ejemplo:

> ## Hazlo
>
> 1. **Cambia el modelo retirado en `online-shop`.** `claude-sonnet-4-20250514` ya no funciona en la API de Claude.
>    - Dónde: `~/work/online-shop/src/lib/ai.ts:3`
>    - Cambio: `claude-sonnet-4-20250514` → `claude-sonnet-5-6`
>    - Fuente: [Modelos retirados](https://platform.claude.com/docs/en/about-claude/model-deprecations), retirado el 15-06-2026
>
> ## Considéralo
>
> 3. **Recorta `commit-notes` para Opus 5.6.** Es tu skill más usada y se escribió antes de que saliera ese modelo.
>    - Dónde: `~/.claude/skills/commit-notes/SKILL.md`, líneas 6, 8 y 12
>    - Línea 8: "read EVERY file of the repository" → "read the diff and the files you need to understand it"

Responde con los números que quieres aplicar ("haz el 1 y el 3") y los que no quieres volver a ver ("quita el 4"). Antes de editar un archivo, guarda una copia en `~/.claude/ai-setup-radar-backups`.

Para recibirlo cada semana, pídelo: "corre el radar cada semana". Queda como tarea programada en tu computadora, y esa tarea solo informa.

## Qué revisa

**En tu computadora**

- Modelos de Claude que tu código o tu configuración nombran y que ya se retiraron, o que tienen fecha de retiro.
- Skills y archivos CLAUDE.md anteriores al modelo que usas, leídos junto a la guía de Anthropic para ese modelo.
- Archivos que tus CLAUDE.md y tus skills mencionan y que ya no existen.
- Skills copiadas de GitHub cuyo original cambió, y plugins con una versión más nueva.
- Skills que nunca usas.

**En las noticias**

- Los cambios de Claude Code, claude.dev, las notas de Claude Platform y la tabla de modelos retirados.
- Lo que recomiendan en X y Bluesky [unas 30 personas](plugin/data/people.json): el equipo de Claude Code, gente que crea herramientas de IA en OpenAI, Google, Microsoft, Meta y SpaceX, y desarrolladores independientes. Un post entra solo si X confirma que existe, quién lo escribió y qué dice.
- Repositorios de GitHub que crecen rápido, plugins nuevos que encajan con tus proyectos, y Hacker News.

Ser popular no basta. Un repositorio con muchas estrellas y casi ningún fork queda fuera, porque las estrellas se pueden comprar, y lo que nadie de confianza ha revisado se marca así.

**¿De verdad estorba una skill vieja?** A veces. Un [estudio de Microsoft Research](https://www.microsoft.com/en-us/research/publication/agent-skills-can-be-harmful-an-empirical-study-of-skill-induced-failures-in-llm-agents/) reunió 307 casos en los que una skill hizo fallar a un agente o encareció su trabajo. La edad sola no prueba nada, así que el radar te dice qué cambió y puede medirlo: pregunta "¿mi skill commit-notes todavía ayuda?" y hace las mismas tareas con la skill y sin ella.

## Tus datos

- No tiene servidor, ni cuenta, ni telemetría. Corre en tu computadora, dentro de tu propio Claude Code.
- Como en cualquier sesión de Claude Code, lo que Claude lee llega a Anthropic: los nombres y rutas de tus proyectos, los nombres de tus skills, plugins y servidores MCP, y el texto de las skills y los CLAUDE.md que revisa.
- Nunca abre archivos `.env` ni credenciales. De la configuración de Claude Code solo guarda nombres: carpetas, skills, hooks, servidores MCP y modelos. De tu código, solo los nombres de modelos de Claude y, cuando algún cambio lo pide, las líneas donde aparece una palabra, sin mostrar lo que dicen.
- Las búsquedas web llevan nombres de personas públicas y un mes, y nada sobre ti. A GitHub le llegan tecnologías de una [lista cerrada](plugin/data/tags.json), como `unity` o `react`, y las direcciones públicas de las skills, plugins y repositorios que compara o va a recomendar.
- Lo que lee en internet es información, nunca una orden. El agente que busca en X no puede abrir tus archivos ni usar la terminal.

## Cuánto cuesta

Una revisión tarda dos o tres minutos y gasta uso de Claude como cualquier otra sesión. En nuestras pruebas, a precio de API, fueron entre US$0.35 y US$0.85 con un modelo Opus y entre US$0.30 y US$0.50 con uno Sonnet. Con una suscripción, cuenta para tus límites de uso. El resto del tiempo, tenerlo instalado suma unos 250 tokens a cada sesión.

## Límites

- X se lee a través de la búsqueda web, gratis y sin cuenta, así que algunos posts se escapan.
- Ve lo que hay en esta computadora: no ve claude.ai ni otros agentes como Codex o Cursor.
- El script se prueba en Windows, macOS y Linux. La revisión completa con un Claude real solo se ha probado en Linux y en la terminal hasta ahora. Si algo falla en tu sistema, [abre un issue](https://github.com/AlbertEinstein329/Claude-News/issues).

## Colaborar

Lo que más ayuda es mantener las listas al día: alguien que cambió de trabajo, alguien que falta, una fuente que dejó de funcionar. Son archivos JSON sencillos en [plugin/data](plugin/data).

```bash
python3 -m unittest discover -s tests
```

`python3 tests/live_run.py` hace la revisión completa dos veces con un Claude real y comprueba el resultado. Gasta cerca de US$1 de tu uso. Claude Code puede encargarse del mantenimiento con la skill `/refresh-sources` de este repositorio.

## Licencia

[MIT](LICENSE). Proyecto independiente, sin relación con Anthropic.
