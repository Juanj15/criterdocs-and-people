# Especificación del cierre · CriterDocs and People

Proyecto de aula de Ingeniería de Software II. Este documento define lo que falta implementar antes de la sustentación final. Está escrito para que Claude Code lo ejecute desde la terminal, rama por rama. Las convenciones del repositorio están en `CLAUDE.md`, y este documento no las repite.

- **Fecha:** 27/11/2026. La entrega es el 28/11/2026, así que se prefiere menos alcance bien hecho a más alcance a medias.
- **Fuentes:** RTF2 (requisitos), RTF3 (diseño de pruebas estructurales), RTF4 v4 (pruebas funcionales, casos CP-41 a CP-55) y el tablero de Jira `CDP`.
- **Punto de partida:** HU-01 y HU-02 terminadas en `main`. El estado actual es:
  - 102 pruebas unitarias y de integración;
  - 38 pruebas de Playwright más 1 xfail (CP-14);
  - colecciones de Newman de HU-01 y HU-02;
  - 100 % de ramas y Pylint 10/10.
  
  Todo esto debe seguir pasando al final.

## 1. Alcance

| Entra | Jira | Sprint |
| --- | --- | --- |
| Base de datos PostgreSQL en Docker, en lugar de los repositorios en memoria | CDP-53 (CDP-59 a CDP-62) | Sprint 4 |
| HU-04 · Generación de cuentas de cobro | CDP-12 (CDP-31 a CDP-35, CDP-37, CDP-63, CDP-64) | Sprint 4 |
| HU-06 · Registro de trazabilidad | CDP-14 (CDP-65 a CDP-68) | Sprint 5 |
| HU-05 · Envío de documentos por correo | CDP-13 (CDP-69 a CDP-72) | Sprint 5 |
| README, datos de demostración y cierre | CDP-73 | Sprint 5 |

**Fuera de alcance.** Queda como trabajo futuro y deuda técnica, y no se debe implementar:

- HU-03, HU-07, HU-08 y HU-09.
- Los hallazgos de CDP-49, que siguen en espera; CP-14 continúa en xfail. El tipo de documento (cédula de Colombia, cédula de República Dominicana, pasaporte) ya está definido en CDP-52, pero no se programa ahora.
- La aprobación, devolución y pago de la cuenta de cobro (CP-53 y CP-54).
- La generación programada del día 25: por ahora solo se genera con el botón.
- El reintento de las cuentas que fallaron dentro de un corte ya procesado.
- El inicio de sesión real: se mantiene el encabezado `X-Rol` con el selector de perfil.
- El cifrado de datos en reposo y en tránsito (RNF-04), los respaldos automáticos (RNF-08), las pruebas de carga y seguridad, las pruebas de mutación, y SonarCloud en CI.

## 2. Requisitos funcionales

### 2.1 Base de datos (CDP-53)

| ID | Requisito |
| --- | --- |
| BD-01 | `docker-compose.yml` levanta PostgreSQL 16 (puerto del host 5433, para no chocar con una instalación local) y Mailpit (SMTP en 1025, bandeja web en 8025). Crea dos bases: `cdp`, para usar la aplicación, y `cdp_pruebas`, para las pruebas de integración. |
| BD-02 | La aplicación se configura con variables de entorno: `CDP_BD_URL`, `CDP_SMTP_HOST`, `CDP_SMTP_PUERTO` y `CDP_CORREO_REMITENTE`. Incluir un `.env.example` sin secretos. **Si `CDP_BD_URL` no está definida, la aplicación usa los repositorios en memoria y el enviador de correo en memoria**, como hasta hoy. Así `pytest` y Playwright corren sin Docker. |
| BD-03 | Las tablas se crean con migraciones de Alembic. La migración inicial también carga las dos plantillas de contrato que hoy están en `PLANTILLAS_BASE`. |
| BD-04 | Los repositorios SQLAlchemy tienen exactamente la misma interfaz pública que los de memoria, y viven en `app/persistencia/sql/`. Los servicios no se modifican para usarlos. |
| BD-05 | Los modelos ORM y las entidades del dominio (dataclasses) son clases distintas; el repositorio convierte de uno a otro. El dominio no importa SQLAlchemy. |
| BD-06 | Las operaciones que escriben más de una cosa son atómicas. Esto aplica al contrato con su registro de trazabilidad y a cada cuenta con su registro de trazabilidad. Si una parte falla, no queda nada. Una prueba de integración debe demostrarlo. |
| BD-07 | Los errores de base de datos se convierten en `ErrorPersistencia`, la excepción que hoy esperan los servicios. |

**Modelo de datos mínimo:**

| Tabla | Restricciones clave |
| --- | --- |
| `colaborador` | `numero_documento` único |
| `vinculacion` | FK a colaborador; valores como `NUMERIC(14,2)` |
| `documento_soporte` | `contenido BYTEA`; único (`id_colaborador`, `tipo`). Cargar otra vez el mismo tipo lo reemplaza, como hoy |
| `plantilla_contrato` | Una vigente por forma de pago |
| `contrato` | `pdf BYTEA`; `id_vinculacion` único; `numero` único |
| `cuenta_cobro` | `pdf BYTEA`; único (`id_colaborador`, `consecutivo`); único (`id_vinculacion`, `periodo`) |
| `registro_trazabilidad` | Solo inserción. Un trigger rechaza `UPDATE` y `DELETE` (RF-16) |

### 2.2 HU-04 · Generación de cuentas de cobro (CDP-12)

*Como sistema, quiero generar cuentas de cobro automáticamente para reducir el trabajo manual* (RF-11, RF-12, RNF-01, RNF-07).

**Reglas de negocio:**

| ID | Regla |
| --- | --- |
| RN-01 | Una vinculación está **habilitada** para el periodo cuando se cumplen tres condiciones: el colaborador está ACTIVO, la vinculación está vigente en el mes (`fecha_inicio ≤ último día del mes` y `fecha_fin ≥ primer día del mes`) y la vinculación ya tiene contrato generado (CP-55). |
| RN-02 | Se genera una cuenta por vinculación habilitada, no por colaborador. Una persona con dos proyectos recibe dos cuentas. |
| RN-03 | El consecutivo lleva la numeración propia de cada colaborador: es el máximo consecutivo de sus cuentas más 1. Solo se gasta un número si la cuenta se guardó, así que no quedan huecos. |
| RN-04 | El periodo es un mes (`AAAA-MM`) y su fecha de corte es el día 25 de ese mes. Un periodo está **procesado** si ya existe al menos una cuenta con ese periodo. Si el periodo está procesado, no se genera nada. |
| RN-05 | Si falla una cuenta (el PDF o el guardado), se registra el error de esa vinculación y el proceso sigue con las demás. |
| RN-06 | **Valor del periodo.** La base es el honorario mensual, o el valor total dividido entre el número de meses. Si la vinculación cubre todo el mes, se cobra la base. Si inicia o termina dentro del mes, se cobra `base / 30 × días`, redondeado al peso con `ROUND_HALF_UP`. |
| RN-07 | **Días cobrados.** El mes se cuenta de 30 días. El día de inicio es `min(max(fecha_inicio, día 1).day, 30)`: el día 31 cuenta como 30. El día de fin es 30 si la vinculación no termina dentro del mes o si termina el último día del mes (30, 31, 28 o 29); en los demás casos es `fecha_fin.day`. Los días son `fin − inicio + 1`. Ejemplos: inicia el 16 → 15 días; termina el 10 → 10 días; termina el 1 → 1 día; inicia el 15 de febrero → 16 días; inicia el 31 → 1 día; inicia el 15 de febrero y termina el 28 de febrero → 16 días. |
| RN-08 | Toda cuenta nueva queda en estado GENERADA. El enum `EstadoCuenta` tiene los cuatro estados del diagrama de la RTF4 (GENERADA, DEVUELTA, APROBADA, PAGADA), pero en este alcance no hay transiciones. |

**Diseño estructural.** Viene de la RTF3, sección 5.4, y se respeta tal cual.

`ServicioCuentaCobro.generar_cuentas_del_periodo(periodo)` es el método "del sistema", sin usuario. Debe quedar con V(G) = 7 y con los nodos comentados como en HU-01 y HU-02:

| Nodo | Decisión | Camino que sale |
| --- | --- | --- |
| 2 | ¿El periodo ya está procesado? | C1: `PERIODO_YA_PROCESADO`, "El periodo 2026-11 ya fue procesado" |
| 5 | ¿Quedan vinculaciones? (ciclo) | — |
| 6 | ¿El colaborador está ACTIVO? | Se salta (C3) |
| 7 | ¿La vinculación está vigente en el mes **y** tiene contrato? (condición compuesta) | Se salta (C4) |
| 8-9 | Siguiente consecutivo, `valor_del_periodo()`, PDF, guardar cuenta y trazabilidad, todo dentro de `try` | — |
| 10 | ¿Hubo error? | C5: se agrega a errores y el ciclo sigue |
| 13 | ¿Hubo vinculaciones habilitadas (generadas + errores > 0)? | C2: `SIN_VINCULACIONES_HABILITADAS`, "No hay vinculaciones habilitadas para el periodo" |
| — | Camino feliz | C6/C7: `CORTE_PROCESADO` con el resumen |

Sobre la condición del contrato: la RTF4 agregó "tener contrato" (CP-55). Se incorpora a la condición compuesta del nodo 7 para no cambiar el grafo. Hay que documentarlo como diferencia entre el diseño y el código, igual que la sección 8.4 de la RTF3.

**Rol.** El botón lo usa una persona. Por eso hay un método aparte, `generar_corte(periodo, usuario)`, con V(G) = 2: revisa el rol ADMINISTRATIVO y delega en el método del sistema. Así el grafo de la RTF3 no cambia, y el proceso programado del día 25, que queda como deuda, podrá llamar directamente al método del sistema.

**Método de apoyo `valor_del_periodo(vinculacion, periodo)`.** Tiene V(G) = 3: la forma de pago (nodo 2) y si la vinculación cubre todo el mes (nodo 5).

**Resumen del corte.** El dato del resultado lleva tres cosas:

- `generadas`: lista de cuentas;
- `errores`: lista con colaborador, proyecto y motivo;
- `mensaje`. Ejemplos: "1 cuenta generada", "3 cuentas generadas", "2 cuentas generadas y 1 con error", "0 cuentas generadas y 1 con error".

**PDF de la cuenta de cobro.** Se reutiliza `GeneradorPDF.generar(titulo, parrafos)`. El PDF lleva estos datos:

- título "CUENTA DE COBRO N.° {consecutivo}";
- ciudad y fecha de generación (Medellín, igual que el contrato);
- "CRITERTEC debe a {nombre}, C.C. {cedula}";
- la suma de ${valor} por {dias} días de servicios como {cargo} en el proyecto {proyecto};
- el periodo {AAAA-MM}, con corte el {25/MM/AAAA}, según el contrato {numero_contrato};
- la forma de pago;
- la consignación en {banco}, cuenta {numero_cuenta};
- una línea para la firma del contratista.

**API:**

| Método y ruta | Qué hace | Rol | Respuestas |
| --- | --- | --- | --- |
| `POST /cuentas-cobro/cortes` con cuerpo `{"periodo": "2026-11"}` | Genera el corte | ADMINISTRATIVO | 201 `CORTE_PROCESADO`; 409 `PERIODO_YA_PROCESADO`; 409 `SIN_VINCULACIONES_HABILITADAS`; 422 `PERIODO_INVALIDO` (se valida en la API con el patrón `AAAA-MM`); 403 |
| `GET /cuentas-cobro?periodo=2026-11` | Cuentas del periodo | ADMINISTRATIVO o DIRECCION | 200 |
| `GET /colaboradores/{id}/cuentas-cobro` | Cuentas del colaborador | ADMINISTRATIVO o DIRECCION | 200 o 404 |
| `GET /cuentas-cobro/{id}/pdf` | Descarga el PDF | ADMINISTRATIVO o DIRECCION | 200 o 404 |

**Pantalla `/cuentas` ("Cuentas de cobro").** Tiene el mismo encabezado, menú y selector de perfil que las demás, y se agrega al menú común. Contiene:

- un selector de mes, con el texto "Corte: 25/MM/AAAA";
- el botón "Generar cuentas del corte", visible solo para el auxiliar;
- la tabla del corte con colaborador, proyecto, cuenta n.°, días, valor, etiqueta de estado y descarga del PDF;
- el recuadro común: verde si todo salió bien, rojo si hubo errores, con las filas con error en rojo y su motivo.

Dirección solo consulta. Los textos deben coincidir con los resultados esperados de CP-41 a CP-52 y CP-55.

### 2.3 HU-06 · Registro de trazabilidad (CDP-14)

*Como sistema, quiero registrar los documentos generados para mantener la trazabilidad* (RF-15, RF-16, RNF-04, RNF-08).

| ID | Requisito |
| --- | --- |
| TR-01 | Entidad `RegistroTrazabilidad` con estos campos: `id_registro`, `id_colaborador`, `tipo_documento` (CONTRATO o CUENTA_COBRO), `id_documento`, `numero_documento`, `evento` (GENERADO, ENVIADO o ENVIO_FALLIDO), `detalle`, `fecha_hora` y `usuario` (quién lo disparó, o "sistema"). |
| TR-02 | El registro **solo se inserta**. El repositorio no tiene métodos para actualizar ni para borrar. En PostgreSQL, un trigger rechaza `UPDATE` y `DELETE`, y una prueba de integración lo demuestra. Tampoco existe ningún endpoint para modificar o borrar registros. |
| TR-03 | El estado del envío de un documento no se guarda: se deduce del último evento de envío. Si no hay ninguno, es PENDIENTE; si el último es ENVIADO, es ENVIADO; si el último es ENVIO_FALLIDO, es ERROR. Por eso cada cambio es un registro nuevo, y eso respeta la regla de solo inserción. |
| TR-04 | El camino feliz de `generar_contrato` (C7) y el de cada cuenta del corte registran el evento GENERADO en la misma transacción que el documento (BD-06). Esto cumple lo que la RTF3 esperaba del C7 de HU-02 y que hoy falta. Si el PDF falla (C6), no se guarda ni el contrato ni la trazabilidad. Registrar el evento no agrega decisiones, así que V(G) no cambia. |
| TR-05 | `GET /colaboradores/{id}/trazabilidad` (ADMINISTRATIVO o DIRECCION) devuelve el historial documental. Por cada documento incluye tipo, número, fecha de generación, estado del envío y sus eventos ordenados. Si el colaborador no existe, responde 404. |
| TR-06 | La ficha del colaborador tiene una sección "Historial documental" con una tabla: fecha, tipo, número y una etiqueta con el estado del envío. El botón "Reenviar" (HU-05) aparece solo para el auxiliar y solo en los documentos en ERROR. |

### 2.4 HU-05 · Envío automático de documentos (CDP-13)

*Como sistema, quiero enviar documentos por correo para notificar al colaborador* (RF-13, RF-14, RNF-02, RNF-04).

| ID | Requisito |
| --- | --- |
| EN-01 | `EnviadorCorreo` es una clase separada, igual que `GeneradorPDF`, para poder simular fallas. Lanza `ErrorEnvioCorreo` cuando el envío falla: servidor caído, timeout de 10 s o destinatario rechazado. Antes de conectarse, rechaza un destinatario con formato inválido (por ejemplo, `laura.gomez`, sin arroba). Esto no corrige el hallazgo 4, que es la validación al registrar; solo evita intentar un envío imposible. |
| EN-02 | Hay dos implementaciones. `EnviadorCorreoSMTP` usa `smtplib` contra Mailpit en desarrollo. `EnviadorCorreoMemoria` guarda los mensajes en una lista y aplica la misma validación del destinatario; se usa cuando no hay `CDP_BD_URL`. |
| EN-03 | Hay una plantilla de correo por tipo de documento, con asunto y cuerpo, y el PDF va adjunto. Contrato: "Su contrato de prestación de servicios N.° {numero}". Cuenta de cobro: "Cuenta de cobro N.° {consecutivo}, periodo {AAAA-MM}". |
| EN-04 | **Envío automático.** Después de generar un contrato, o cada cuenta de un corte, se envía al correo registrado del colaborador y se registra el evento ENVIADO o ENVIO_FALLIDO con el motivo. Esta orquestación vive fuera de `ServicioContrato` y de `generar_cuentas_del_periodo`, en la API o en un servicio coordinador, para no cambiar los grafos de la RTF3. |
| EN-05 | Un envío fallido no deshace el documento. La respuesta del contrato incluye `envio: {estado, mensaje}`, y la pantalla muestra "Contrato generado, pero no se pudo enviar el correo. Puede reenviarlo desde el historial documental." El resumen del corte cuenta los envíos fallidos. |
| EN-06 | **Reenvío manual.** `POST /documentos/{tipo}/{id_documento}/reenvio`, donde `tipo` es `contrato` o `cuenta-cobro`, solo para ADMINISTRATIVO. Solo procede si el último evento es ENVIO_FALLIDO; si no, responde 409 `ENVIO_NO_REQUERIDO`, "El documento ya fue enviado". Si el documento no existe, 404. Si el rol no corresponde, 403. |
| EN-07 | Si el colaborador corrigió su correo en la ficha, el reenvío usa el correo actual. |

`ServicioEnvio` tiene dos métodos principales:

- `enviar(tipo, id_documento, usuario)`, el método del sistema. Pasos: ¿el documento existe? → intentar el envío dentro de `try` → registrar ENVIADO o ENVIO_FALLIDO.
- `reenviar(tipo, id_documento, usuario)`. Pasos: rol → ¿el documento existe? → ¿el último evento es ENVIO_FALLIDO? → `enviar`.

El grafo, V(G) y los caminos de cada método se documentan antes de programar (sección 4.1).

## 3. Requisitos no funcionales

| RNF | Qué se exige en este alcance | Cómo se verifica |
| --- | --- | --- |
| RNF-01 Rendimiento (3 s) | Un corte de 50 vinculaciones habilitadas, con PDF y envío en memoria, termina en menos de 3 s | Prueba de bucle con n = 50 y medición del tiempo |
| RNF-03 Seguridad por roles | Cada endpoint nuevo revisa el rol en el servicio, y la pantalla oculta lo que el perfil no puede hacer | Caminos C1 y pruebas 403 en la API |
| RNF-07 Escalabilidad | El ciclo del corte recorre las vinculaciones una sola vez, sin ciclos anidados. Las consultas del corte no hacen una consulta por vinculación para los datos básicos | Prueba con 50 vinculaciones y revisión del código |
| RF-16 / RNF-08 Confiabilidad | La trazabilidad no se puede modificar ni borrar, y los datos sobreviven a reiniciar la aplicación porque están en PostgreSQL | Prueba de integración del trigger, y prueba de que lo guardado se puede leer con un repositorio nuevo |
| Mantenibilidad | Pylint 10.00/10 en `app`. El dominio no depende de SQLAlchemy ni de FastAPI. La configuración va por variables de entorno | `pylint app` |
| Portabilidad | Funciona en Windows 11 con Python 3.12 y Docker Desktop. Los comandos del README están para PowerShell y bash | Ejecución local |
| Compatibilidad | Las pruebas existentes (102 unitarias, 38 de Playwright más 1 xfail, Newman HU-01 y HU-02) siguen pasando sin cambiar sus aserciones | Correr todas las suites al final de cada rama |

RNF-02, RNF-04, RNF-05, RNF-06 y RNF-08 (en lo que toca a respaldos) no se trabajan en este alcance. Van en la sección de trabajo futuro del README.

## 4. Estrategia de pruebas

### 4.1 Pruebas estructurales (caja blanca)

- Antes de programar cada método principal nuevo, se escribe su análisis en `docs/pruebas/`, en el mismo estilo de la RTF3: grafo en texto (nodos numerados), V(G) = A − N + 2 verificado con decisiones + 1, y la tabla de caminos con sus datos de prueba y el resultado esperado. La HU-04 copia el diseño de la RTF3 y agrega la nota sobre el nodo 7. Archivos: `docs/pruebas/HU-04.md`, `HU-05.md` y `HU-06.md`.
- Nombres de las pruebas:
  - `test_c1_...` a `test_cN_...` según el camino;
  - `test_v1_...` a `test_v3b_...` para `valor_del_periodo` (casos V1, V2, V3 y V3b de la RTF3, con `pytest.mark.parametrize`);
  - `test_bucle_...` para los casos de bucle.
- Casos de bucle obligatorios de HU-04 (RTF3):
  - 0 vueltas;
  - 1 vuelta;
  - 2 vueltas del mismo colaborador (consecutivos seguidos);
  - 2 vueltas de colaboradores distintos (numeraciones independientes, por ejemplo la 7 y la 3);
  - n = 50;
  - error en medio (falla la segunda de tres y se generan la primera y la tercera).
- Las fallas se simulan con `unittest.mock`: `Mock(spec=GeneradorPDF)` con `side_effect=ErrorGeneracionPDF`, `Mock(spec=EnviadorCorreo)` con `side_effect=ErrorEnvioCorreo`, y `patch.object` sobre `guardar` con `ErrorPersistencia`.
- Meta: **100 % de ramas** en todos los servicios (`app/servicios/`).
- Las pruebas unitarias usan los repositorios en memoria y no necesitan Docker.

### 4.2 Pruebas de integración (nuevas)

- Viven en `tests/integracion/` y llevan la marca `integracion`. Igual que `funcional`, quedan fuera del `pytest` normal (`addopts = -m "not funcional and not integracion"`).
- Corren contra `cdp_pruebas` del Compose. Un fixture aplica las migraciones al inicio y limpia las tablas entre pruebas. Si la base no responde, el error debe decir que hay que levantar Docker.
- Deben cubrir como mínimo:
  - guardar y leer cada entidad;
  - las restricciones únicas (cédula, contrato por vinculación, consecutivo por colaborador, cuenta por vinculación y periodo);
  - la atomicidad (BD-06);
  - el trigger de trazabilidad (TR-02);
  - la API completa con TestClient y la base real: registrar, cargar documentos, generar contrato, generar corte y consultar trazabilidad;
  - el envío real a Mailpit, revisando con la API de Mailpit (`http://localhost:8025/api/v1/messages`) que llegó el correo con el PDF adjunto.
- La cobertura de los repositorios SQL sale de estas pruebas. Meta: el reporte combinado (`pytest -m "not funcional" --cov`, con Docker arriba) queda en 95 % o más del proyecto, con 100 % de ramas en los servicios.

### 4.3 Pruebas funcionales (caja negra)

**Playwright, HU-04.** Casos CP-41 a CP-51 y CP-55, con el ID en el nombre de la prueba y los datos de la matriz de la RTF4:

| Caso | Datos | Resultado esperado |
| --- | --- | --- |
| CP-41 | Laura, Conecta Futuro, honorario de 3.000.000, última cuenta 6 | Cuenta 7 por 3.000.000, etiqueta GENERADA, "1 cuenta generada" |
| CP-42 | Carlos, valor total de 18.000.000 a 6 meses | 3.000.000 |
| CP-43 | Vinculación que inicia el 16/11 | 1.500.000 |
| CP-44 | Vinculación que termina el 10/11 | 1.000.000 |
| CP-45 | Vinculación que terminó el 31/10 | No aparece |
| CP-46 | Vinculación que termina el 01/11 | 100.000 |
| CP-47 | Colaborador inactivo | No aparece |
| CP-48 | Laura con dos proyectos | Cuentas 7 y 8 |
| CP-49 | Laura y Carlos | 7 y 3, cada uno con su numeración |
| CP-50 | Segundo corte del mismo periodo | "El periodo 2026-11 ya fue procesado" |
| CP-51 | Corte de 2027-07 | "No hay vinculaciones habilitadas para el periodo" |
| CP-55 | Vinculación sin contrato | No aparece |

- **Datos históricos.** "Última cuenta 6" quiere decir que existen cuentas anteriores del colaborador. Las pruebas las crean directamente en el repositorio, como si vinieran del Excel que se usa hoy. No hay que agregar campos nuevos al colaborador para esto.
- **Aislamiento.** El corte de un periodo se gasta una sola vez. Cada prueba de HU-04 necesita estado limpio: un fixture que reinicie los repositorios de la aplicación que corre en el mismo proceso, o la base de pruebas truncada. No se puede depender del orden de las pruebas.
- **CP-52** (falla una de tres) no se puede forzar desde la pantalla. Se prueba en la API (TestClient con el generador simulado) y en la unitaria del camino C5. Hay que anotarlo en la prueba.

**Playwright, HU-06 y HU-05.** La RTF4 no los diseñó, así que se agregan con IDs nuevos que siguen la numeración:

| ID | Caso | Resultado esperado |
| --- | --- | --- |
| CP-58 | El auxiliar genera el contrato de Laura (correo válido) | El historial documental de la ficha muestra el contrato con su fecha, número y la etiqueta ENVIADO |
| CP-59 | Dirección abre la ficha de Laura | Ve el historial documental, sin el botón Reenviar |
| CP-60 | Se registra a Pedro con el correo `pedro.ruiz` (sin arroba; el registro lo permite por el hallazgo 4) y se genera su contrato | Aviso de que el contrato se generó pero no se pudo enviar. El historial muestra ERROR y el botón Reenviar |
| CP-61 | Se corrige el correo de Pedro en la ficha y se pulsa Reenviar | La etiqueta pasa a ENVIADO y se agrega un evento al historial |
| CP-62 | Se intenta reenviar un documento ya enviado (por la API) | 409 "El documento ya fue enviado" |
| CP-63 | `PUT` o `DELETE` sobre la trazabilidad (por la API) | No existe el endpoint (405) y el historial no cambia |

**Postman y Newman.**

- `hu04_cuentas_cobro.postman_collection.json`: lleva los CP de HU-04 que se pueden probar por la API, con código HTTP, código de negocio y valores. Debe poder correrse varias veces sin reiniciar el servidor. Para eso usa un periodo de un año al azar (por ejemplo, entre 2040 y 2090) y crea vinculaciones en ese periodo, con colaboradores nuevos cuyo consecutivo empieza en 1.
- `hu05_hu06_envio_trazabilidad.postman_collection.json`: CP-58, CP-60, CP-61, CP-62 y CP-63 por la API.

## 5. Plan de implementación

Una rama por subtarea, o por un grupo pequeño de subtareas como en `feature/CDP-27-contrato-pdf`. Cada rama sale de la anterior, para no esperar el merge, y su PR va hacia `main`. En cada rama, en este orden:

1. Análisis en `docs/pruebas/` (cuando aplica).
2. Pruebas, en un commit `test`, que fallan.
3. Código, en un commit `feat`.
4. Todas las suites pasando, con Pylint en 10/10.
5. Push y PR.

El merge lo hace Juan José, en orden.

| # | Rama | Subtareas | Contenido |
| --- | --- | --- | --- |
| 0 | `docs/CDP-73-especificacion-cierre` | CDP-73 | Agrega `docs/ESPECIFICACION.md`, `CLAUDE.md` y `.gitattributes` (`* text=auto`), para evitar el problema de fin de línea que apareció en los `.puml` |
| 1 | `feature/CDP-59-docker-compose` | CDP-59 | Compose, `.env.example`, configuración, selección memoria/PostgreSQL al arrancar, y `requirements-bd.txt` o equivalente con versiones exactas |
| 2 | `feature/CDP-60-modelo-datos-alembic` | CDP-60 | Modelos ORM, Alembic y la migración inicial con las plantillas |
| 3 | `feature/CDP-61-repositorios-sql` | CDP-61, CDP-62 | Repositorios SQL, mecanismo de transacción (BD-06) y pruebas de integración |
| — | **Punto de control 1** | | Detenerse y mostrar el resumen: todas las suites en verde y la aplicación corriendo con PostgreSQL |
| 4 | `feature/CDP-37-valor-del-periodo` | CDP-37, CDP-34 | `docs/pruebas/HU-04.md`, entidad `CuentaCobro`, `EstadoCuenta`, `valor_del_periodo` y pruebas V1 a V3b |
| 5 | `feature/CDP-32-generar-cuentas` | CDP-31, CDP-32, CDP-33, CDP-35 | Repositorio de cuentas (memoria y SQL, con migración), servicio con C1 a C7, pruebas de bucle, PDF y API |
| 6 | `feature/CDP-63-pantalla-cuentas` | CDP-63 | Pantalla `/cuentas` y enlace en el menú |
| 7 | `feature/CDP-64-funcionales-hu04` | CDP-64 | Playwright CP-41 a CP-51 y CP-55, CP-52 por la API, y colección de Newman HU-04 |
| — | **Punto de control 2** | | HU-04 completa |
| 8 | `feature/CDP-65-trazabilidad` | CDP-65, CDP-66 | `docs/pruebas/HU-06.md`, entidad, repositorio solo de inserción, trigger y registro en el C7 del contrato y en las cuentas |
| 9 | `feature/CDP-67-historial-documental` | CDP-67, CDP-68 | Endpoint, sección de la ficha y pruebas |
| 10 | `feature/CDP-69-enviador-correo` | CDP-69 | `docs/pruebas/HU-05.md`, enviadores SMTP y memoria, y plantillas de correo |
| 11 | `feature/CDP-70-envio-y-reenvio` | CDP-70, CDP-71, CDP-72 | Envío automático, reenvío, pantalla y pruebas (unitarias, Mailpit, Playwright CP-58 a CP-63 y Newman) |
| — | **Punto de control 3** | | HU-05 y HU-06 completas |
| 12 | `docs/CDP-73-readme-cierre` | CDP-73 | README actualizado (sección 6) y `scripts/cargar_datos_demo.py` |

Si el tiempo no alcanza, se corta por el final: la HU-05 se recorta antes que la HU-06, y la HU-06 antes que la HU-04. Lo que no se implemente se anota en el README como trabajo futuro, sin dejar código a medias en `main`.

## 6. Cierre: README y datos de demostración

**README.** Debe quedar con lo siguiente:

- el estado de cada historia, con lo entregado y lo que queda como deuda;
- los requisitos previos: Python 3.12 y Docker Desktop;
- los comandos para levantar todo, en PowerShell y en bash: `docker compose up -d`, migraciones, `uvicorn`, y abrir Mailpit en http://localhost:8025;
- cómo correr cada suite: unitarias con cobertura, integración, Playwright, Newman y Pylint;
- la tabla de indicadores con los números **medidos en ese momento**. No se copian los anteriores;
- la tabla de endpoints completa;
- la sección "Trabajo futuro y deuda técnica" con todo lo que está fuera de alcance en la sección 1.

**`scripts/cargar_datos_demo.py`.** Carga, en la base `cdp`, los datos de la demostración del video:

- Laura Gómez: Conecta Futuro y Soy Digital, con documentos, contratos y 6 cuentas históricas;
- Carlos Pérez: valor total de 18.000.000 a 6 meses, con 2 cuentas históricas;
- Sofía Restrepo: sin contrato;
- Andrés Ruiz: inactivo;
- una vinculación vencida el 31/10/2026.

Con esos datos, el corte de 2026-11 muestra en una sola pantalla los casos de CP-41 a CP-49 y CP-55. El script es idempotente: si los datos ya existen, no los duplica.

## 7. Criterio de terminado

- [ ] Todas las suites pasan: unitarias, integración, Playwright (con CP-14 como único xfail) y Newman (HU-01, HU-02, HU-04 y HU-05/HU-06).
- [ ] 100 % de ramas en `app/servicios/` y 95 % o más en el reporte combinado.
- [ ] Pylint 10.00/10 en `app`.
- [ ] Cada método principal nuevo tiene su análisis en `docs/pruebas/` y sus pruebas `test_cN`.
- [ ] La aplicación corre con `docker compose up -d` y `uvicorn`, y también sin Docker, en memoria.
- [ ] El README está al día, con los números reales.
- [ ] Commits y PR sin ninguna atribución a Claude.
