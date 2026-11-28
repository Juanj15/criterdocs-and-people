# CriterDocs and People

Sistema de gestión de contratación por prestación de servicios y cuentas de cobro (SGPS) para Critertec.
Proyecto de aula de **Ingeniería de Software II** (Institución Universitaria Pascual Bravo).

- **Estudiante:** Juan José Jiménez Ortiz (Grupo 10). Trabajo individual.
- **Metodología:** Scrum, con sprints de una semana y seguimiento en Jira (espacio `CDP`).
- **Tablero:** https://pascualbravo-team-z2e9aeq5.atlassian.net/jira/software/projects/CDP/boards/1
- **Diseño de pruebas:** RTF3 (pruebas estructurales, caja blanca), RTF4 (pruebas funcionales, caja negra) y `docs/pruebas/` (análisis de caminos de lo que se diseñó después).
- **Alcance del cierre:** `docs/ESPECIFICACION.md`.

Contenido: [1. Planeado vs. entregado](#1-planeado-vs-entregado) · [2. Mapa de pruebas](#2-mapa-de-pruebas) · [3. Indicadores](#3-indicadores) · [4. Retos del testing](#4-retos-del-testing) · [5. Trabajo futuro y deuda técnica](#5-trabajo-futuro-y-deuda-técnica) · [6. Comandos](#6-comandos) · [7. Arquitectura y endpoints](#7-arquitectura-y-endpoints)

## 1. Planeado vs. entregado

El backlog tiene 9 historias de usuario (RTF2). Se entregaron 5, más el cambio de la persistencia a PostgreSQL. Las otras 4 quedaron fuera de alcance y están en la sección 5.

| Historia | Jira | Sprint | Estado | PR |
|---|---|---|---|---|
| HU-01 · Registro de colaborador | CDP-10 | 1 a 4 | **Entregada** | #1, #2, #3, #4, #5, #8, #9, #10 |
| HU-02 · Generación automática de contratos | CDP-11 | 3 (planeada para el 2) | **Entregada** | #6, #7 |
| HU-03 · Consulta de documentos | CDP-15 | — | Fuera de alcance | — |
| HU-04 · Generación automática de cuentas de cobro | CDP-12 | 4 (planeada para el 3) | **Entregada** | #17, #18, #19, #20 |
| HU-05 · Envío automático de documentos | CDP-13 | 5 | **Entregada** | #23, #24 |
| HU-06 · Registro de trazabilidad | CDP-14 | 5 | **Entregada** | #21, #22 |
| HU-07 · Visualización de estado de documentos | CDP-16 | — | Fuera de alcance | — |
| HU-08 · Consulta de información consolidada | CDP-17 | — | Fuera de alcance | — |
| HU-09 · Seguimiento de procesos administrativos | CDP-18 | — | Fuera de alcance | — |
| Base de datos PostgreSQL en Docker (tarea técnica) | CDP-53 | 4 | **Entregada** | #14, #15, #16 |
| Hallazgos pendientes de la caja negra | CDP-49 | — | En espera | — |
| Documentación, diagramas y cierre | CDP-39, CDP-57, CDP-73 | 3 a 5 | Entregada | #11, #12, #13 y el de este README |

Lo que cambió frente al plan:

- **La HU-02 pasó del Sprint 2 al 3 y la HU-04 del 3 al 4.** La HU-02 no alcanzó en el Sprint 2; quedó anotado en la RTF4 y en CDP-11.
- **La HU-01 se extendió hasta el Sprint 4.** La ficha del colaborador y el selector de perfil (PR #9 y #10) se hicieron en el Sprint 4, dentro de CDP-45 (ajustes de la RTF4 según la retroalimentación del profesor): varios casos de la HU-01 solo se podían hacer por la API.
- **La base de datos se aplazó del Sprint 2 al 4.** Preferí terminar la HU-02 con sus pruebas antes de cambiar la persistencia. Como los servicios solo conocen el repositorio, el cambio no tocó su lógica.
- **La HU-05 y la HU-06 se hicieron en orden inverso al número**: primero la trazabilidad (HU-06), porque el envío (HU-05) registra sus eventos en ella.

Qué quedó en cada historia entregada:

| Historia | Lo entregado | Lo que queda como deuda |
|---|---|---|
| HU-01 | `registrar()` con los 7 caminos de la RTF3, `editar()`, `agregar_vinculacion()`, `cambiar_estado()`, `consultar()`, formulario, ficha del colaborador y selector de perfil | Validar el formato del correo (CP-14, hallazgo 4) y los demás hallazgos de CDP-49 |
| HU-02 | Carga de los 4 documentos en PDF, `generar_contrato()` con los 7 caminos de la RTF3, plantillas por forma de pago, historial y pantalla | Tipo de documento para extranjeros (CDP-52) |
| HU-04 | `generar_cuentas_del_periodo()` con los 7 caminos de la RTF3, consecutivo por colaborador, valor proporcional, PDF, API y pantalla del corte | Aprobación, devolución y pago; corte programado del día 25; reintento de las cuentas que fallaron |
| HU-06 | Registro de solo inserción (con trigger en PostgreSQL), evento GENERADO en la misma transacción que el documento, historial documental en la API y en la ficha | Usuario real en el registro (hoy guarda el rol o SISTEMA) |
| HU-05 | Enviadores SMTP y en memoria, plantillas de correo, envío automático de contratos y cuentas, y reenvío manual | Cifrado en tránsito (RNF-04) |
| CDP-53 | Docker Compose con PostgreSQL 16 y Mailpit, migraciones de Alembic, repositorios SQL con la misma interfaz de los de memoria | Respaldos automáticos (RNF-08) |

## 2. Mapa de pruebas

Cada camino del diseño (RTF3 y `docs/pruebas/`) y cada caso de la matriz (RTF4) tiene una prueba. Las suites son:

| Suite | Qué prueba | Dónde |
|---|---|---|
| **pytest** | Unitarias de los servicios y API en memoria (no necesita Docker) | `tests/test_*.py` |
| **Integración** | Repositorios SQL, restricciones, trigger, atomicidad, API con la base real y correo en Mailpit | `tests/integracion/` (marca `integracion`) |
| **Playwright** | Caja negra en las pantallas, como lo haría el usuario | `tests/funcionales/e2e/` (marca `funcional`) |
| **Newman** | Caja negra por la API | `tests/funcionales/postman/` |

### HU-01 · Registro de colaborador

Diseño: RTF3, sección 5.2 (`registrar()`, V(G) = 7). Casos: CP-01 a CP-28 de la RTF4.

| Diseño | Prueba | Suite |
|---|---|---|
| C1 a C7 de `registrar()` | `test_c1_...` a `test_c7_...` en `tests/test_hu01_registro_colaborador.py` | pytest |
| Ciclo de campos y valores límite (fechas iguales, valor 0, espacios) | `test_ciclo_de_campos_...`, `test_fechas_iguales_...`, `test_valores_limite_...` en el mismo archivo | pytest |
| `editar()` y `agregar_vinculacion()` | `tests/test_hu01_editar_y_vinculaciones.py` | pytest |
| `cambiar_estado()` y `consultar()` | `tests/test_hu01_cambiar_estado.py`, `tests/test_hu01_consultar.py` | pytest |
| Endpoints | `tests/test_api_colaboradores.py`, `tests/test_api_consulta_y_estado.py` | pytest |
| CP-01 a CP-14 y CP-28 (formulario) | `test_cp01_...` a `test_cp14_...` y `test_cp28_...` en `tests/funcionales/e2e/test_formulario_registro.py` | Playwright |
| CP-15 a CP-27 (ficha) | `test_cp15_...` a `test_cp27_...` en `tests/funcionales/e2e/test_ficha_colaborador.py` | Playwright |
| CP-01 a CP-03, CP-05 a CP-13 y CP-15 a CP-27 por la API | `hu01_registro_colaborador.postman_collection.json` | Newman |
| CP-14 (correo sin arroba) | `test_cp14_correo_sin_arroba_es_rechazado`, en `xfail`: hallazgo abierto | Playwright |
| Los mismos servicios con PostgreSQL | `tests/integracion/test_repositorio_colaborador_sql.py`, `test_api_postgresql.py` | Integración |

### HU-02 · Generación automática de contratos

Diseño: RTF3, sección 5.3 (`generar_contrato()`, V(G) = 7; `validar_documentos()`, V(G) = 3). Casos: CP-29 a CP-40, CP-56 y CP-57.

| Diseño | Prueba | Suite |
|---|---|---|
| C1 a C7 de `generar_contrato()` | `test_c1_...` a `test_c7_...` en `tests/test_hu02_generar_contrato.py` | pytest |
| D1 a D3 de `validar_documentos()` | `test_d1_...` a `test_d3_...` en `tests/test_hu02_documentos.py` | pytest |
| CP-39 (falla el servicio de PDF) | `test_c6_falla_el_generador_de_pdf`, con `Mock(spec=GeneradorPDF)` | pytest |
| CP-40 (sin plantilla) | `test_c5_sin_plantilla_para_la_forma_de_pago` | pytest |
| C6 y C7 con la trazabilidad (HU-06) | `test_c6_si_falla_el_pdf_no_queda_ni_contrato_ni_trazabilidad`, `test_c7_el_contrato_generado_deja_su_registro_de_trazabilidad` en `tests/test_hu06_registro_trazabilidad.py` | pytest |
| CP-29 a CP-38, CP-56 y CP-57 (pantalla) | `test_cp29_...` a `test_cp57_...` en `tests/funcionales/e2e/test_contratos.py` | Playwright |
| CP-29 a CP-38 y CP-56 por la API | `hu02_contratos.postman_collection.json` | Newman |
| Falla de la base fuera de un `try` (500 controlado) | `tests/test_api_error_persistencia.py` | pytest |
| Contratos y plantillas en PostgreSQL | `tests/integracion/test_repositorios_contrato_y_plantilla_sql.py` | Integración |

### HU-04 · Generación automática de cuentas de cobro

Diseño: RTF3, sección 5.4, copiado en `docs/pruebas/HU-04.md` (`generar_cuentas_del_periodo()`, V(G) = 7; `generar_corte()`, V(G) = 2; `valor_del_periodo()`, V(G) = 3). Casos: CP-41 a CP-52 y CP-55.

| Diseño | Prueba | Suite |
|---|---|---|
| C1 a C7 de `generar_cuentas_del_periodo()` | `test_c1_...` a `test_c7_...` en `tests/test_hu04_generar_cuentas.py` | pytest |
| Bucles: 0, 1, 2 del mismo colaborador, 2 de distintos, n = 50 y error en medio | `test_bucle_...` en el mismo archivo | pytest |
| G1 y G2 de `generar_corte()` | `test_g1_...`, `test_g2_...` | pytest |
| V1, V2, V3 y V3b de `valor_del_periodo()` | `test_v1_a_v3b_valor_del_periodo` (parametrizada) en `tests/test_hu04_valor_del_periodo.py` | pytest |
| Días cobrados de RN-07 (12 casos, con el día 31 y el fin de febrero) | `test_rn07_dias_cobrados_y_valor_proporcional` | pytest |
| CP-41 a CP-51 y CP-55 (pantalla) | `test_cp41_...` a `test_cp55_...` en `tests/funcionales/e2e/test_cuentas_cobro.py` | Playwright |
| CP-52 (falla una de tres): no se puede forzar desde la pantalla | `test_cp52_falla_una_de_tres_cuentas_...` en `tests/test_api_cuentas_cobro.py` y `test_bucle_error_en_medio_falla_la_segunda_de_tres` | pytest |
| CP-41 a CP-51 y CP-55 por la API | `hu04_cuentas_cobro.postman_collection.json` | Newman |
| Endpoints (201, 409, 422, 403, 404) | `tests/test_api_cuentas_cobro.py` | pytest |
| Restricciones únicas y consultas fijas del corte (RNF-07) | `tests/integracion/test_cuentas_cobro_sql.py` | Integración |
| RNF-01: 50 cuentas con PDF y envío en menos de 3 s | `test_bucle_cincuenta_vinculaciones_en_menos_de_tres_segundos`, `test_rnf01_corte_de_50_cuentas_...` | pytest |

CP-53 y CP-54 (aprobar y pagar la cuenta) son del caso de uso UC-09, que está fuera del MVP: no tienen prueba.

### HU-06 · Registro de trazabilidad

Diseño: `docs/pruebas/HU-06.md` (`historial()`, V(G) = 3; `estado_del_envio()`, V(G) = 3). Casos: CP-58, CP-59 y CP-63.

| Diseño | Prueba | Suite |
|---|---|---|
| H1 a H3 de `historial()` | `test_h1_...` a `test_h3_...` en `tests/test_hu06_historial_documental.py` | pytest |
| E1 a E3 de `estado_del_envio()` | `test_e1_...` a `test_e3_...` (parametrizadas) | pytest |
| Solo inserción (TR-02) | `test_tr02_el_repositorio_solo_inserta_y_consulta` en `tests/test_hu06_registro_trazabilidad.py` | pytest |
| Atomicidad en memoria (BD-06) | `test_bd06_si_falla_el_registro_no_queda_el_contrato`, `test_bd06_si_falla_el_registro_no_queda_la_cuenta_y_el_ciclo_sigue` | pytest |
| Trigger que rechaza `UPDATE` y `DELETE` | `test_tr02_el_trigger_rechaza_modificar_o_borrar_un_registro` en `tests/integracion/test_trazabilidad_sql.py` | Integración |
| Atomicidad en PostgreSQL | `test_bd06_si_falla_el_registro_no_queda_el_contrato`, `..._no_queda_la_cuenta`, `test_bd06_si_falla_el_contrato_no_queda_el_registro` | Integración |
| CP-58 y CP-59 (historial en la ficha) | `test_cp58_...`, `test_cp59_...` en `tests/funcionales/e2e/test_envio_trazabilidad.py` | Playwright |
| CP-63 (`PUT` o `DELETE` responden 405) | `test_cp63_...` en el mismo archivo y en `tests/test_hu06_historial_documental.py` | Playwright y pytest |
| CP-58 y CP-63 por la API | `hu05_hu06_envio_trazabilidad.postman_collection.json` | Newman |

### HU-05 · Envío automático de documentos

Diseño: `docs/pruebas/HU-05.md` (`enviar()`, V(G) = 3; `reenviar()`, V(G) = 4; `enviar_varios()`, V(G) = 2). Casos: CP-60, CP-61 y CP-62.

| Diseño | Prueba | Suite |
|---|---|---|
| S1 a S3 de `enviar()` | `test_s1_...` a `test_s3_...` en `tests/test_hu05_envio.py` | pytest |
| R1 a R4 de `reenviar()` | `test_r1_...` a `test_r4_...` | pytest |
| Bucles de `enviar_varios()` | `test_bucle_...` | pytest |
| Enviador: destinatario inválido, servidor caído, tiempo de espera, rechazo | `tests/test_hu05_enviador_correo.py`, con `patch` de `smtplib.SMTP` | pytest |
| Plantillas de correo (EN-03) | `test_en03_...` en el mismo archivo | pytest |
| El correo llega a Mailpit con el PDF adjunto | `tests/integracion/test_enviador_mailpit.py` | Integración |
| CP-60, CP-61 y CP-62 (pantallas) | `test_cp60_...`, `test_cp61_...`, `test_cp62_...` en `tests/funcionales/e2e/test_envio_trazabilidad.py` | Playwright |
| CP-60, CP-61 y CP-62 por la API | `hu05_hu06_envio_trazabilidad.postman_collection.json` | Newman |

### Base de datos (CDP-53)

| Requisito | Prueba | Suite |
|---|---|---|
| Migraciones, plantillas iniciales y que los modelos coincidan con ellas (BD-03) | `tests/integracion/test_migraciones.py` | Integración |
| Guardar y leer cada entidad, restricciones únicas (BD-04, BD-05) | `test_repositorio_colaborador_sql.py`, `test_repositorios_contrato_y_plantilla_sql.py`, `test_cuentas_cobro_sql.py` | Integración |
| Atomicidad (BD-06) y errores convertidos en `ErrorPersistencia` (BD-07) | `test_bd06_...`, `test_bd07_...` | Integración |
| Los datos sobreviven a reiniciar la aplicación (RNF-08) | `test_rnf08_...`, `test_los_datos_siguen_ahi_al_reiniciar_la_aplicacion` | Integración |
| Memoria o PostgreSQL según `CDP_BD_URL` (BD-02) | `tests/test_configuracion.py`, `tests/test_api_fabrica.py` | pytest |
| Datos de demostración idempotentes | `tests/integracion/test_datos_demo.py` | Integración |

## 3. Indicadores

Medidos el **28/11/2026** en la rama `docs/CDP-73-readme-cierre`, en Windows 11 con Python 3.12.10, PostgreSQL 16.16 y Mailpit 1.34.0 en Docker.

| Indicador | Resultado | Comando que lo produce |
|---|---|---|
| Pruebas unitarias y de API en memoria | 279 pasan | `pytest --cov --cov-report=term-missing` |
| Cobertura de ramas en `app/servicios/` | 100 % en los 11 archivos | el mismo |
| Cobertura total sin Docker | 91 % | el mismo |
| Pruebas de integración (PostgreSQL y Mailpit) | 74 pasan | `pytest -m integracion tests/integracion` |
| Unitarias e integración juntas | 353 pasan | `pytest -m "not funcional" --cov` |
| Cobertura total combinada (con Docker) | 100 % | el mismo |
| Pruebas funcionales de Playwright | 58 pasan y 1 `xfail` (CP-14) | `pytest -m funcional tests/funcionales` |
| Newman HU-01 | 26 peticiones, 61 aserciones, 0 fallas | `npx newman run tests/funcionales/postman/hu01_registro_colaborador.postman_collection.json` |
| Newman HU-02 | 27 peticiones, 61 aserciones, 0 fallas | `... hu02_contratos.postman_collection.json` |
| Newman HU-04 | 66 peticiones, 147 aserciones, 0 fallas | `... hu04_cuentas_cobro.postman_collection.json` |
| Newman HU-05 y HU-06 | 26 peticiones, 63 aserciones, 0 fallas | `... hu05_hu06_envio_trazabilidad.postman_collection.json` |
| Pylint sobre `app` | 10.00/10 | `pylint app` |
| Pylint sobre `tests` | 10.00/10 | `pylint tests --disable=...` (sección 6) |

Cómo leer las dos coberturas:

- **Sin Docker (91 %)**: lo que no se cubre son los repositorios de `app/persistencia/sql/`, que solo corren contra PostgreSQL. Los servicios están al 100 % de ramas sin necesidad de Docker.
- **Combinada (100 %)**: con Docker arriba, las pruebas de integración cubren los repositorios SQL.

`.\scripts\ejecutar_pruebas.ps1` corre las tres primeras suites y Pylint en orden e imprime este resumen. Las cuatro colecciones de Newman se corrieron con la aplicación en memoria y también con PostgreSQL y Mailpit, con los mismos resultados.

Complejidad ciclomática de los métodos principales, verificada en el diseño con decisiones + 1:

| Método | V(G) | Análisis |
|---|---|---|
| `ServicioColaborador.registrar()` | 7 | RTF3, 5.2 |
| `ServicioContrato.generar_contrato()` | 7 | RTF3, 5.3 |
| `ServicioCuentaCobro.generar_cuentas_del_periodo()` | 7 | RTF3, 5.4 y `docs/pruebas/HU-04.md` |
| `ServicioCuentaCobro.generar_corte()` | 2 | `docs/pruebas/HU-04.md` |
| `valor_del_periodo()` | 3 | RTF3, 5.4 y `docs/pruebas/HU-04.md` |
| `ServicioTrazabilidad.historial()` | 3 | `docs/pruebas/HU-06.md` |
| `estado_del_envio()` | 3 | `docs/pruebas/HU-06.md` |
| `ServicioEnvio.enviar()` | 3 | `docs/pruebas/HU-05.md` |
| `ServicioEnvio.reenviar()` | 4 | `docs/pruebas/HU-05.md` |

## 4. Retos del testing

Solo lo que pasó en este proyecto: qué pasó, cómo se resolvió y dónde quedó.

**1. Simular las fallas de lo que depende de algo externo.**
El camino C6 de la HU-02 (falla el PDF) y los caminos S2 y R4 de la HU-05 (falla el correo) no se pueden provocar a propósito con el generador o el servidor reales. `GeneradorPDF` y `EnviadorCorreo` quedaron como clases separadas que el servicio recibe por el constructor, y las pruebas las reemplazan con `Mock(spec=...)` y `side_effect`. Para el enviador SMTP se usa `patch` sobre `smtplib.SMTP`, y aparte hay una prueba real contra Mailpit. PR #7 (GeneradorPDF) y PR #23, commit `0eb6b54` (EnviadorCorreo).

**2. Guardar el documento y su trazabilidad juntos sin cambiar los grafos de la RTF3.**
La RTF3 esperaba que el C7 de la HU-02 dejara el contrato y la trazabilidad. Atrapar en el servicio la falla de ese guardado agregaba una decisión, y V(G) pasaba de 7 a 8. Se resolvió en el repositorio: `guardar(documento, registro)` guarda los dos en una sola transacción, y el servicio sigue haciendo una sola llamada. La falla de la base que ningún servicio atrapa la convierte la API en un 500 controlado. Las pruebas de integración demuestran que si falla el registro no queda ni el contrato ni la cuenta. PR #21, commit `d41044e`; el manejador de la API, PR #16, commit `9e5daac`.

**3. El corte de un periodo solo se puede generar una vez.**
Cada prueba que genera el corte de 2026-11 lo deja gastado para la siguiente. En Playwright, un fixture reinicia los repositorios de la aplicación antes de cada prueba de la HU-04, porque la aplicación corre en el mismo proceso. En Newman no se puede reiniciar el servidor, así que el año del periodo sale del reloj (`2100 + minutos desde 1970 % 7000`, mes 11) y los colaboradores son nuevos en cada corrida; por eso esa colección revisa las cuentas 1 y 2 en lugar de la 7 y la 8. PR #20, commit `82d3311`.

**4. Una prueba de integración dejaba una plantilla desactivada en la base.**
Al correr Newman contra PostgreSQL fallaron la HU-02 y la HU-04 con `SIN_PLANTILLA`. No era un error de la aplicación: la última prueba de integración desactivaba una plantilla, y la base de pruebas solo se limpiaba *antes* de cada prueba, no al terminar. Ahora se limpia también al final de la sesión. Commit `0d6e3e4` (PR #20), ajustado en el PR #21.

**5. Las pruebas de base caída hacían lenta la suite.**
Las dos pruebas que conectan a un puerto cerrado esperaban el tiempo de conexión completo y la integración tardaba unos 19 s. `crear_motor()` ahora respeta el `connect_timeout` que venga en la URL, y esas pruebas usan 2 s. PR #17, commit `22aafc2`.

**6. Archivos que aparecían modificados sin haber cambiado.**
Los `.puml` de los diagramas aparecían como modificados en `git status` solo por el fin de línea (CRLF contra LF), y eso ensuciaba los PR. Se agregó `.gitattributes` con `* text=auto eol=lf`. PR #13, commit `d7fa838`.

**7. Casos límite que el diseño de pruebas encontró antes de programar.**
Al escribir los casos de `valor_del_periodo()` salieron dos resultados absurdos de la regla RN-07: una vinculación que inicia el día 31 daba 0 días (y una cuenta por $0), y una que termina el 28 de febrero cobraba menos que un mes completo. La regla se precisó (el 31 cuenta como 30; terminar el último día del mes cuenta como día 30) y los dos casos quedaron en las pruebas. PR #13 (regla) y PR #17, commit `bc15ba2` (pruebas).

**8. Un caso de la matriz que no se puede provocar desde la pantalla.**
CP-52 (falla una de tres cuentas) necesita que el PDF de una sola cuenta falle, y eso el usuario no lo puede causar. Se prueba por la API con el generador simulado y en la unitaria del camino C5; la prueba lo dice en su documentación. PR #18, commit `72f438f`.

**9. La cobertura depende de si Docker está arriba.**
Al pasar a PostgreSQL, el `pytest` sin Docker dejó de dar 100 % total, porque los repositorios SQL solo se cubren con integración. En lugar de excluirlos del reporte, se miden las dos cosas y se reportan por separado (sección 3). PR #16.

**10. Pruebas propias que dejaron de ser ciertas al crecer el sistema.**
Cuando la API empezó a enviar cada documento (HU-05), dos pruebas de la HU-06 que esperaban solo el evento GENERADO fallaron. En una se cambió la preparación (el corte se genera con el servicio, no por la API) y en la otra se actualizó la lista esperada. Ninguna prueba anterior al cierre cambió sus aserciones. PR #24, commit `0791811`.

## 5. Trabajo futuro y deuda técnica

### Funcionalidad

| Pendiente | Detalle |
|---|---|
| HU-03 · Consulta de documentos | Fuera de alcance |
| HU-07 · Visualización de estado de documentos | Fuera de alcance |
| HU-08 · Consulta de información consolidada | Fuera de alcance |
| HU-09 · Seguimiento de procesos administrativos | Fuera de alcance |
| Aprobación, devolución y pago de la cuenta de cobro | `EstadoCuenta` ya tiene los cuatro estados de la RTF4, pero no hay transiciones (CP-53 y CP-54) |
| Corte programado del día 25 | Hoy solo se genera con el botón. El proceso programado puede llamar directamente a `generar_cuentas_del_periodo()`, que no pide usuario |
| Reintento de las cuentas que fallaron | Si un corte se procesó con errores, las cuentas que fallaron no se pueden volver a generar |
| Tipo de documento (CDP-52) | Cédula de Colombia, cédula de República Dominicana o pasaporte: está definido, no programado |
| Hallazgos de CDP-49 | Siguen en espera. El más visible: el correo no valida su formato (CP-14, en `xfail`) |
| Usuario real en la trazabilidad | No hay inicio de sesión: el registro guarda el rol (`ADMINISTRATIVO`) o `SISTEMA`. El usuario real queda para cuando exista el login; mientras tanto el rol llega en el encabezado `X-Rol` |
| Novedades después del corte del 25 | Hoy se paga el mes completo y el ajuste se haría en el mes siguiente (anotado en la RTF3) |

### Pruebas no funcionales

| Pendiente | Cómo se haría |
|---|---|
| Carga | Locust sobre `POST /cuentas-cobro/cortes` con cientos de vinculaciones. Hoy RNF-01 solo se mide con 50 |
| Seguridad | OWASP ZAP sobre la API |
| Mutación | mutmut sobre `app/servicios/`, para saber si las pruebas vigilan de verdad el código que cubren |
| RNF-04 · Cifrado | Datos en reposo y en tránsito. Hoy el correo va sin TLS a Mailpit y los PDF se guardan sin cifrar |
| RNF-08 · Respaldos | Respaldos automáticos de PostgreSQL. Hoy solo se prueba que los datos sobreviven a reiniciar la aplicación |
| RNF-02, RNF-05 y RNF-06 | No se trabajaron en este alcance |

### Proceso

| Pendiente | Detalle |
|---|---|
| Integración continua completa | Ya hay un primer paso: `.github/workflows/calidad.yml` corre Pylint y las pruebas unitarias en cada Pull Request, sin Docker. Falta agregar la integración (PostgreSQL y Mailpit), Newman y Playwright, según la propuesta de la RTF9 (`docs/diagramas/rtf9/`). Esas suites se siguen corriendo a mano antes de cada PR |
| SonarCloud | Complejidad, duplicados y *code smells* en el pipeline, como se planeó en la RTF3 |
| Pruebas de mutación en la noche | Parte de la misma propuesta de la RTF9 |

## 6. Comandos

Requisitos: **Python 3.12** y **Docker Desktop**. Para las pruebas funcionales, además Node.js (Newman) y Chromium de Playwright.

### Instalar

PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-funcionales.txt
playwright install chromium
```

bash:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-funcionales.txt
playwright install chromium
```

`requirements-funcionales.txt` incluye `requirements-dev.txt`, y este incluye `requirements-bd.txt`.

> **`requirements-bd.txt` es necesario también para correr en memoria.** La aplicación importa SQLAlchemy al arrancar aunque no use la base. Para solo ejecutarla basta `pip install -r requirements-bd.txt`; para las pruebas, `requirements-dev.txt`.

### Levantar todo (con PostgreSQL y Mailpit)

PowerShell:

```powershell
Copy-Item .env.example .env        # solo la primera vez; no sobrescriba uno que ya exista
docker compose up -d
alembic upgrade head
python scripts/cargar_datos_demo.py   # opcional: datos de la demostración
uvicorn app.api.main:app --reload
```

bash:

```bash
cp -n .env.example .env            # solo la primera vez
docker compose up -d
alembic upgrade head
python scripts/cargar_datos_demo.py   # opcional: datos de la demostración
uvicorn app.api.main:app --reload
```

- Aplicación: http://127.0.0.1:8000 · documentación de la API: http://127.0.0.1:8000/docs
- Correos enviados (Mailpit): http://localhost:8025
- PostgreSQL queda en el puerto 5433, con las bases `cdp` (uso) y `cdp_pruebas` (integración).

La aplicación y Alembic leen el archivo `.env` solos; no hace falta `--env-file`. Una variable ya definida en la terminal tiene prioridad sobre el archivo.

### Arrancar en memoria (sin Docker)

Si no hay `.env` ni `CDP_BD_URL`, la aplicación guarda todo en memoria y los correos quedan en una lista. **Si ya existe un `.env`, hay que dejar `CDP_BD_URL` vacía en la terminal**, porque una variable definida, aunque esté vacía, no la pisa el archivo:

PowerShell:

```powershell
$env:CDP_BD_URL = ""
uvicorn app.api.main:app
```

bash:

```bash
CDP_BD_URL= uvicorn app.api.main:app
```

### Datos de demostración

`python scripts/cargar_datos_demo.py` carga en la base `cdp` los colaboradores del video y, al terminar, imprime qué cargó y qué se debe ver al generar el corte de 2026-11: seis cuentas (CP-41 a CP-44, CP-46, CP-48 y CP-49) y cuatro personas que no aparecen (CP-45, CP-47, CP-55 y Pedro Ruiz). Pedro queda con un contrato cuyo envío falló por el correo `pedro.ruiz`, listo para corregir y reenviar desde su ficha (CP-60 y CP-61). Es idempotente: si los datos ya existen, no los duplica.

Para volver a una base limpia (borra todo lo que haya en PostgreSQL):

```bash
docker compose down -v
docker compose up -d
alembic upgrade head
python scripts/cargar_datos_demo.py
```

### Pruebas

Todas menos Newman, en orden y con un resumen al final (PowerShell):

```powershell
.\scripts\ejecutar_pruebas.ps1              # unitarias, integración, Playwright y Pylint
.\scripts\ejecutar_pruebas.ps1 -SinDocker   # sin la integración
```

Una por una (iguales en PowerShell y en bash):

```bash
# Unitarias con cobertura de ramas (sin Docker); el reporte HTML queda en htmlcov/index.html
pytest --cov --cov-report=term-missing --cov-report=html

# Integración: necesita docker compose up -d
pytest -m integracion tests/integracion

# Cobertura combinada (unitarias e integración)
pytest -m "not funcional" --cov

# Playwright: levanta la aplicación solo, en memoria
pytest -m funcional tests/funcionales

# Análisis estático
pylint app
pylint tests --disable=missing-function-docstring,redefined-outer-name,too-many-arguments,too-many-positional-arguments
```

Las pruebas corren siempre en memoria, aunque exista un `.env`: `tests/conftest.py` deja `CDP_BD_URL` vacía. Las de integración usan la base `cdp_pruebas` y la dejan limpia al terminar.

**Newman** necesita la aplicación corriendo en otra terminal. En memoria:

PowerShell:

```powershell
# Terminal 1
$env:CDP_BD_URL = ""
uvicorn app.api.main:app

# Terminal 2, desde la raíz del repositorio
Get-ChildItem tests\funcionales\postman\*.json | ForEach-Object { npx newman run $_.FullName }
```

bash:

```bash
# Terminal 1
CDP_BD_URL= uvicorn app.api.main:app

# Terminal 2, desde la raíz del repositorio
for coleccion in tests/funcionales/postman/*.json; do npx newman run "$coleccion"; done
```

Las cuatro colecciones se pueden repetir sin reiniciar el servidor y también contra PostgreSQL: las cédulas y el periodo del corte salen del reloj. La de la HU-04 necesita un minuto entre una corrida y la siguiente, porque el año del periodo cambia cada minuto.

## 7. Arquitectura y endpoints

```
app/dominio/       Entidades (dataclasses), enumeraciones, Resultado y periodo. No importa FastAPI ni SQLAlchemy.
app/servicios/     Lógica del negocio. Cada servicio recibe sus repositorios y lo externo
                   (GeneradorPDF, EnviadorCorreo) por el constructor.
app/persistencia/  Repositorios en memoria y, en sql/, los de PostgreSQL con la misma interfaz.
app/api/           Endpoints FastAPI: traducen HTTP <-> servicios; CODIGOS_HTTP mapea los códigos.
app/web/           Pantallas en HTML, CSS y JS sin frameworks.
migraciones/       Migraciones de Alembic.
scripts/           Datos de demostración y ejecución de las suites.
tests/             Unitarias y API en memoria; integracion/ y funcionales/ aparte.
docs/pruebas/      Análisis de caminos de HU-04, HU-05 y HU-06.
```

La separación en capas es la del diagrama de clases de la RTF3. Cada servicio devuelve un `Resultado` con un código distinto por camino, y los métodos principales marcan sus decisiones con `# nodo N` y sus salidas con `# Cn`, para que el código se lea igual que el grafo.

Mientras no exista el inicio de sesión, el perfil se escoge en el encabezado de cada pantalla y viaja en el encabezado HTTP `X-Rol`. La pantalla oculta lo que el perfil no puede hacer y el servidor vuelve a revisar el rol en cada petición (RNF-03).

| Método y ruta | Qué hace | Rol |
|---|---|---|
| `POST /colaboradores` | Registra un colaborador con su primer proyecto | ADMINISTRATIVO |
| `GET /colaboradores/{id}` | Consulta el colaborador (cuenta bancaria enmascarada) | ADMINISTRATIVO o DIRECCION |
| `PATCH /colaboradores/{id}` | Edita datos personales o bancarios | ADMINISTRATIVO |
| `PATCH /colaboradores/{id}/estado` | Activa o desactiva (`{"estado": "INACTIVO"}`) | ADMINISTRATIVO |
| `POST /colaboradores/{id}/vinculaciones` | Agrega otro proyecto | ADMINISTRATIVO |
| `POST /colaboradores/{id}/documentos` | Carga un documento en PDF (form-data: `tipo`, `archivo`) | ADMINISTRATIVO |
| `GET /colaboradores/{id}/documentos` | Documentos cargados y los que faltan | ADMINISTRATIVO o DIRECCION |
| `POST /colaboradores/{id}/vinculaciones/{id_v}/contrato` | Genera el contrato en PDF y lo envía por correo | ADMINISTRATIVO |
| `GET /colaboradores/{id}/contratos` | Historial de contratos | ADMINISTRATIVO o DIRECCION |
| `GET /contratos/{id}/pdf` | Descarga el PDF del contrato | ADMINISTRATIVO o DIRECCION |
| `POST /cuentas-cobro/cortes` | Genera las cuentas del periodo (`{"periodo": "2026-11"}`) y las envía | ADMINISTRATIVO |
| `GET /cuentas-cobro?periodo=2026-11` | Cuentas del periodo | ADMINISTRATIVO o DIRECCION |
| `GET /colaboradores/{id}/cuentas-cobro` | Cuentas del colaborador | ADMINISTRATIVO o DIRECCION |
| `GET /cuentas-cobro/{id}/pdf` | Descarga el PDF de la cuenta | ADMINISTRATIVO o DIRECCION |
| `GET /colaboradores/{id}/trazabilidad` | Historial documental con el estado del envío | ADMINISTRATIVO o DIRECCION |
| `POST /documentos/{tipo}/{id}/reenvio` | Reenvía un `contrato` o una `cuenta-cobro` cuyo envío falló | ADMINISTRATIVO |

Pantallas: `/` (registro), `/ficha` (ficha del colaborador e historial documental), `/contratos` (documentos y contratos) y `/cuentas` (cuentas de cobro).

Respuestas de error comunes: 403 `ACCESO_NO_AUTORIZADO`, 404 cuando el recurso no existe, 409 cuando la regla de negocio no lo permite, 422 cuando faltan datos o son inválidos, y 500 `ERROR_PERSISTENCIA` si falla la base de datos.

## Convención de ramas y commits

Una rama por subtarea de Jira (`feature/CDP-XX-descripcion`, `fix/...` o `docs/...`) y un Pull Request hacia `main`. Los commits siguen `tipo(alcance): descripción (CDP-XX)`, con los tipos `feat`, `test`, `fix`, `refactor`, `docs` y `chore`. Primero va el commit de las pruebas y después el del código, para que el historial muestre el orden de TDD.
