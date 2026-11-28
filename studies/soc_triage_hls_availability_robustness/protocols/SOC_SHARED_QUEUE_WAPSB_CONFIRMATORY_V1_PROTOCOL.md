# Protocolo confirmatorio SOCTRA-HLS: WAPS en cola compartida

**Versión:** 1.0, preregistrada antes de ejecutar los episodios confirmatorios
**Commit de partida:** `301adf286bf88c94070b7e41312381a18c4bbaee`
**Configuración inmutable:** `config/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1.json`
**SHA-256 de la configuración:** `82360f54bf51b28c2ef6409ff263e8bfe2cce0aa44c9e0a40c3e172f10ddd999`

Este protocolo responde si HLS-B/WAPS supera simultáneamente a D1 y P1 en el
CONOPS de cola única y recursos junior/senior compartidos. Se registra antes de
la ejecución confirmatoria; cualquier desviación se informará como desviación
del protocolo y no se cambiará tras conocer los resultados.

## 1. Organización y parámetros congelados

- Configuración: `SOC_SHARED_QUEUE_JUNIOR_SENIOR_SOCTRA_V1.json`.
- Una cola lógica; cinco junior elegibles para ordinarias y tres senior
  elegibles para ordinarias y especializadas; todos 24x7.
- Una investigación terminal por alerta; sin transferencia ni reescalado.
- Se mantienen generador, prevalencia proxy, clasificador por condición,
  competencias, velocidades, distribución de complejidad, función de esfuerzo,
  severidades y deadlines sintéticos existentes.
- Severidades y deadlines: CRITICAL 1 h, HIGH 4 h, MEDIUM 12 h.
- Políticas: D1, P1 y HLS-B/WAPS existentes, sin modificar sus reglas.
- Presión de WAPS: ventana 4 h; umbrales 1,20/1,05; capacidad compartida LP
  `31.40222385540781` alertas/h; se congela la normalización utilizada en la
  exploración.
- Prevalencia primaria `19/14449 = 0.001314969894110319`, usada como proxy
  experimental de necesidad L2, no como observación directa de tareas.
- Clasificadores congelados: LightGBM A+C (pD .8421, pFA .0450), LSEnsemble
  A+C (.8421, .0743), Bayesian MLP A+C (.7042, .0154).

Se usan exclusivamente `pulse_4_5x_24h` y `pulse_4x_48h`, con inicio de pulso
en h=36. Sus segmentos, fijados en la configuración, son:

| Perfil | Carga base | Pulso | Recuperación |
|---|---|---|---|
| `pulse_4_5x_24h` | 1×, [0,36) h | 4,5×, [36,60) h | 1×, [60,168) h |
| `pulse_4x_48h` | 1×, [0,36) h | 4×, [36,84) h | 1×, [84,168) h |

Horizonte de admisión: 168 h. Horizonte de evaluación: 336 h.

## 2. Semillas, unidad experimental y emparejamiento

Se ejecutan las semillas enteras `202612010001` a `202612010100`, ambas
inclusive, n=100. Antes de ejecutarlas se comprobaron por igualdad exacta los
artefactos JSON/JSON.GZ previos del directorio de resultados de SOCTRA-HLS;
el manifiesto conserva el inventario y no hubo ninguna colisión. Estas
semillas tampoco coinciden con las cinco de la exploración exploratoria
(2026112901–2026112905).

Diseño completo: 2 perfiles × 3 clasificadores × 3 políticas × 100 semillas =
**1.800 episodios**. La unidad estadística es la semilla dentro del bloque
perfil × clasificador. Las tres políticas reciben los mismos instantes de
llegada, marcas de proyecto, severidad, complejidad, necesidad y realización
del triaje para cada semilla y bloque. No se comparan políticas con trazas
distintas.

## 3. Métrica principal

Se conserva exactamente `R_over_N_shared` de la exploración:

`sum[competence × (1 − 0.35 × q)] / N_admitted`.

El sumando solo se incluye cuando la investigación terminó antes del deadline
absoluto de la alerta y antes del corte de evaluación. Tardías y pendientes
contribuyen cero. El denominador incluye todas las alertas admitidas en [0,168
h). No se modifica la calidad proxy ni se sustituye por `S_plus` del modelo
viejo. Servicio, espera, resolución, SLA, carga, ocupación, colas y trabajo
senior se reportan por separado como mecanismos/desenlaces secundarios.

## 4. Hipótesis y contrastes

### Contraste primario

Perfil `pulse_4_5x_24h`, clasificador LightGBM A+C. Se definen por semilla:

- `d1 = R/N(HLS-B) − R/N(D1)`.
- `d2 = R/N(HLS-B) − R/N(P1)`.

Se aplican pruebas t pareadas unilaterales a nivel `alpha=0.05`, con hipótesis
nulas respectivas `E[d1] ≤ 0` y `E[d2] ≤ 0`. La hipótesis conjunta se acepta
solo si **ambas** nulas se rechazan. Es una prueba de intersección-unión; no se
divide alpha para esos dos componentes. Se reportan diferencia absoluta,
intervalo t bilateral del 95 %, p unilateral y efecto relativo a la media de
la política comparadora.

### Robustez secundaria

Los cinco pares perfil × clasificador restantes se analizan sin convertirlos
en afirmaciones confirmatorias individuales sin ajuste. Para cada par, el p
conjunto de intersección-unión es `max(p(HLS-B−D1), p(HLS-B−P1))`. Se aplica
Holm step-down a esos cinco p conjuntos con FWER 0,05. Se reportan las
diferencias, intervalos, p de cada componente y p conjunto ajustado.

### Incertidumbre complementaria

Se calculan 10.000 réplicas bootstrap percentiles del 95 %. En cada réplica se
remuestrean con reemplazo 100 bloques de semillas; todos los contrastes de
política, fases, perfiles y clasificadores usan los mismos índices de semilla
de esa réplica para conservar el emparejamiento cruzado. Generador NumPy y
semilla bootstrap: `default_rng(9102026)`.

## 5. Criterios de validez y éxito

El contraste primario apoya la hipótesis solo si las dos diferencias medias
son positivas y cada p unilateral es <0,05. Si no, se informa que no se
confirmó superioridad simultánea, aun cuando una comparación o escenario
secundario resulte favorable. Para los cinco secundarios, solo se harán
afirmaciones confirmatorias si el p conjunto supera Holm con `p_adj < .05`.
No se definió un umbral de relevancia práctica posterior a los resultados; se
reportan tamaño absoluto y relativo para que su magnitud sea explícita.

La ejecución solo es interpretable si pasa la verificación de semillas
disjuntas, hashes de traza coincidentes por política, invariantes de cola
compartida/elegibilidad, asignación única, ausencia de solapamientos,
deadlines, balance de estados, denominadores y reproducibilidad. Un fallo se
documentará; no se corregirá alterando políticas o parámetros.

## 6. Mecanismos preespecificados

Se desglosarán por carga base, pulso y recuperación: R/N de cohorte de llegada,
calidad esperada, SLA, espera, tiempo de resolución, longitud/tiempo de cola y
utilización. Para HLS-B se resumirán modo y tiempo en modo, cada conmutación,
hora, presión estimada, número ocupado y cola en relación con la fase. El
triaje se describe con TP/FP/TN/FN, ruta ordinaria/especializada, trabajo
ordinario/especializado y horas senior por tipo, además de esperas de tareas
especializadas. El contraste LightGBM–LSEnsemble, con igual sensibilidad y FPR
diferente, informa especialmente sobre falsas alarmas; el MLP cambia ambos
parámetros y no identifica por sí solo un efecto causal único.

Este diseño valida un entorno sintético condicionado por SOCTRA. No acredita
tiempos humanos reales, calidad humana ni operación real de GMV-CERT.
