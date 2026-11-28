# CLAUDE.md · CriterDocs and People

Sistema de contratación por prestación de servicios y cuentas de cobro de Critertec. Es el proyecto de aula de Ingeniería de Software II de Juan José Jiménez Ortiz, un trabajo individual. Lo que falta implementar está en `docs/ESPECIFICACION.md`; léelo antes de empezar cualquier rama.

## Reglas de git (obligatorias)

- **Claude no aparece como contribuidor.**
  - Nunca agregues `Co-Authored-By`, enlaces o líneas de sesión de Claude, ni "Generated with Claude Code", ni nada parecido, en commits, descripciones de PR, comentarios ni archivos.
  - Si tu configuración agrega atribución por defecto, quítala antes de hacer el commit.
  - Revisa el mensaje con `git log -1` después de cada commit.
- Usa una rama por subtarea de Jira: `feature/CDP-XX-descripcion`, `fix/...` o `docs/...`.
- Formato de commit: `tipo(alcance): descripción en español (CDP-XX)`. Los tipos posibles son `feat`, `test`, `fix`, `refactor`, `docs` y `chore`.
- Primero va el commit de las pruebas y después el del código, para que el historial muestre el orden de TDD.
- Puedes hacer push de la rama y abrir el PR hacia `main` con `gh pr create`, con la descripción en español: qué hace, qué subtareas cubre y cómo se probó.
- **No hagas merge, no hagas force push y no reescribas historia ya publicada.** El merge lo hace Juan José.
- No borres archivos ni ramas sin preguntar. No subas secretos: `.env` va en `.gitignore`, y en el repositorio solo va `.env.example`.
- Los finales de línea van en LF. No reformatees archivos que no tocaste.

## Stack

- Python 3.12, FastAPI y uvicorn.
- HTML, CSS y JS sin frameworks, en `app/web/`.
- fpdf2 para los PDF.
- pytest con pytest-cov (cobertura de ramas), unittest.mock, Playwright (pytest-playwright), Postman/Newman y Pylint.
- PostgreSQL 16 y Mailpit en Docker Compose, con SQLAlchemy 2 y Alembic.
- Las dependencias van con versión exacta en los `requirements*.txt`.

## Arquitectura

La arquitectura sigue el diagrama de clases de la RTF3:

```
app/dominio/       Entidades (dataclasses), enums y Resultado. No importa FastAPI ni SQLAlchemy.
app/servicios/     Lógica del negocio. Cada servicio recibe sus repositorios y colaboradores
                   externos (GeneradorPDF, EnviadorCorreo) por el constructor.
app/persistencia/  Repositorios en memoria y, en sql/, los de PostgreSQL con la misma interfaz.
app/api/           Endpoints FastAPI: traducen HTTP <-> servicios; CODIGOS_HTTP mapea códigos.
app/web/           Pantallas; comun.js y comun.css se comparten (encabezado, perfil, avisos).
tests/             Unitarias e integración de API en memoria (pytest normal).
tests/integracion/ Contra PostgreSQL y Mailpit (marca `integracion`).
tests/funcionales/ Caja negra: e2e/ con Playwright (marca `funcional`) y postman/.
docs/pruebas/      Análisis de caminos (grafo, V(G), caminos) de cada método principal nuevo.
```

## Convenciones de código

- El código va en español: nombres en snake_case, docstrings, mensajes al usuario y comentarios.
- Cada servicio devuelve un `Resultado` con un `codigo` distinto por camino. En los métodos principales, marca las decisiones con `# nodo N` y las salidas con `# Cn`, igual que `ServicioColaborador.registrar()` y `ServicioContrato.generar_contrato()`.
- El rol se revisa primero, en el servicio (RNF-03). La pantalla oculta lo que el perfil no puede hacer, como segunda barrera.
- Lo que depende de algo externo va dentro de `try`. El `except` registra el error con `logging` y responde un mensaje entendible, sin dejar datos a medias.
- No cambies los grafos de la RTF3 de HU-01, HU-02 y HU-04. Si algo nuevo agregaría una decisión, ponlo en un método aparte o en la capa que orquesta.
- Pylint debe quedar en 10.00/10 sobre `app`. Si una regla choca con el diseño, ajusta `.pylintrc` con un comentario que explique por qué, como ya se hizo con `max-returns=7`. No uses `# pylint: disable` sueltos.
- En las pantallas, todo lo que viene del servidor pasa por `esc()` antes de ponerse en el HTML (CP-57).

## Pruebas

- Por cada método principal nuevo:
  1. Escribe el análisis en `docs/pruebas/HU-XX.md`: nodos, V(G) = A − N + 2 verificado con decisiones + 1, y la tabla de caminos con sus datos y el resultado esperado.
  2. Escribe las pruebas `test_c1_...` a `test_cN_...`.
  3. Programa.
- Las fallas se simulan con `Mock(spec=...)` y `side_effect`, y con `patch.object`.
- Meta: 100 % de ramas en `app/servicios/`.
- Las pruebas funcionales llevan el ID del caso (`CP-XX`) en el nombre.
- No cambies las aserciones de las pruebas que ya existen para que pasen. Si una prueba existente falla, el problema está en el código nuevo.
- CP-14 sigue en `xfail` (hallazgo abierto, CDP-49).

## Comandos

```bash
# Entorno
python -m venv .venv
source .venv/bin/activate          # PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# Base de datos y correo
docker compose up -d
alembic upgrade head

# Aplicación (sin CDP_BD_URL usa memoria)
uvicorn app.api.main:app --reload

# Pruebas
pytest --cov --cov-report=term-missing                    # unitarias (sin Docker)
pytest -m integracion tests/integracion                   # con Docker arriba
pytest -m funcional tests/funcionales                     # Playwright
npx newman run tests/funcionales/postman/<colección>.json # con la app corriendo
pylint app
pylint tests --disable=missing-function-docstring,redefined-outer-name,too-many-arguments,too-many-positional-arguments
```

Antes de abrir cada PR, corre las cuatro suites y Pylint, y pon los resultados en la descripción del PR.

## Qué no tocar

- Los diagramas de `docs/diagramas/`, salvo que la especificación lo pida.
- Las historias que están fuera de alcance: HU-03, HU-07, HU-08, HU-09 y los hallazgos de CDP-49.
- La configuración de Jira. Claude Code no tiene acceso a Jira; al terminar cada rama, deja en el PR un resumen que se pueda copiar como comentario de la subtarea.
