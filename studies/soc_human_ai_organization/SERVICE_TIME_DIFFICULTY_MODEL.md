# Dificultad individual y tiempo de servicio en SOCTRA-HLS

## Propósito y alcance

El esfuerzo de una alerta puede depender tanto de su clase y del nivel de
atención como del profesional que la procesa y de la dificultad particular de
esa alerta. Esta extensión incorpora dificultad al tiempo ejecutado sin
revelarla al mecanismo de asignación. Reutiliza la dificultad sintética que ya
generaba el simulador y mantiene separadas la duración del trabajo y la calidad
modelada de la resolución.

El modelo histórico de los estudios publicados utiliza tiempos fijos por clase
y nivel, con heterogeneidad profesional cuando se suministran mapas
individuales. En esos resultados, la dificultad afecta a la probabilidad
modelada de resolución correcta, pero no al tiempo de servicio. La extensión
descrita aquí es optativa: `difficulty_service_beta=0.0` es el valor
predeterminado y reproduce la ruta histórica.

## Modelo matemático

Para alerta `a`, analista `i`, nivel `l_i` y clase `k_a`, el tiempo previsto es

\[
\widehat{s}_{ia}=s_{\mathrm{base}}(l_i,k_a)\,u_{i,k_a},
\]

y el tiempo efectivo de servicio es

\[
s_{ia}=\widehat{s}_{ia}\,f(q_a),\qquad
f(q_a)=1+\beta(q_a-\tfrac12).
\]

Los tiempos se expresan en las unidades de simulación (en los estudios SOC,
horas). `s_base` es el tiempo nominal definido por clase, nivel y escenario;
`u` es el factor individual de duración (menor que uno significa mayor
rapidez); `q_a` es una realización de dificultad de la alerta, en `[0,1]`; y
`beta` (`difficulty_service_beta`) regula cuánto modifica la dificultad el
esfuerzo. El servicio individual ya disponible se representa mediante el
servicio por analista y clase; por ello `s_base * u` debe quedar codificado en
esos valores nominales, sin introducir otra variable de eficiencia redundante.

Se exige `0 <= beta < 2`. Como `q` pertenece a `[0,1]`, esta condición mantiene
`f(q)` estrictamente positivo (su ínfimo es positivo para `beta < 2`). Con
`beta=0`, `f(q)=1` para cualquier alerta.

Para `beta>0`, la configuración exige `difficulty_beta=(2,2)`. El parámetro de
forma existente permanece configurable para los escenarios históricos con
`beta=0`; usar otra distribución al activar el ajuste rompería la centración en
0.5 y, por tanto, la propiedad de media unitaria que se pretende conservar.

## Distribución de dificultad y normalización

El generador existente obtiene dificultad mediante `Beta(2,2)`, usando la
configuración ya presente `difficulty_beta`. Se conserva esa distribución,
que es simétrica en torno a 0.5 y concentra más masa en valores intermedios
que en los extremos. Se trata de una hipótesis sintética conveniente para
representar heterogeneidad acotada, no de una distribución ajustada o validada
con datos observacionales de SOC.

Para `q ~ Beta(2,2)`, `E[q]=2/(2+2)=1/2`. Por linealidad de la esperanza:

\[
\mathrm{E}[f(q)]
=1+\beta(\mathrm{E}[q]-\tfrac12)=1.
\]

Por tanto, bajo esa distribución y parámetros fijos, el tiempo efectivo medio
condicional a analista, nivel y clase coincide con el tiempo previsto:
`E[s_ia | i, k_a] = ŝ_ia`. Esto conserva la media nominal en expectativa, no en
cada traza finita ni para cada subconjunto de alertas que una política atienda.
La variabilidad de las realizaciones puede cambiar colas, plazos y asignaciones
posteriores.

## Información disponible para las políticas

Las políticas reciben la alerta pública, su clase y deadline, las competencias
y el servicio previsto por analista y clase. No reciben `q_a` ni
`realized_scale_by_alert`. El factor realizado se construye en la capa
ambiental a partir de la dificultad generada y se usa únicamente al programar
la finalización del trabajo. Así se conserva el patrón de separación previsto
frente a realizado del simulador: los valores nominales alimentan dispatch y
la realización ambiental afecta a ejecución.

La dificultad ya existía en `SimulatedAlert`; su sorteo ocurre en el mismo
punto del generador y no se añaden sorteos aleatorios. La escala por ID permite
que la misma alerta use el mismo factor en L1 y, si se escala, en L2. Se
conservan su identificador y el deadline absoluto original.

## Relación con la calidad

El modelo previo calcula la probabilidad de resolución correcta como
`competence * (1 - 0.35 * q)`, limitada al intervalo `[0,1]`. La extensión no
reemplaza ni modifica esa relación: dificultad afecta ahora también al esfuerzo
de servicio, mientras competencia y dificultad siguen determinando la calidad
modelada. Son magnitudes distintas. Una duración mayor no implica por sí misma
una resolución más correcta ni una competencia menor.

## Interpretación experimental

Al variar `beta`, cambia la dispersión de duraciones entre alertas según su
dificultad. La duración nominal por profesional/clase conserva su esperanza
bajo `Beta(2,2)`. Permanecen constantes las llegadas, clases, dificultad
generada, recomendaciones, política, servicios nominales y demás parámetros si
se comparan escenarios con semillas emparejadas.

Aunque la media del factor sea uno, una `beta` distinta de cero puede afectar
el rendimiento organizativo: cambia finalizaciones concretas, disponibilidad
futura de analistas, espera, congestión y cumplimiento de deadlines. El sentido
y magnitud netos de esos efectos dependen de la carga, los plazos, la mezcla de
clases, la heterogeneidad y la política. Requieren experimentación; este cambio
de código no constituye evidencia de mejora ni de deterioro.

## Límites de las afirmaciones

- `Beta(2,2)`, la forma lineal de `f`, `beta` y la relación de calidad son
  supuestos sintéticos, no parámetros empíricamente calibrados.
- `E[f(q)]=1` es una propiedad matemática del modelo cuando `q~Beta(2,2)`; no
  afirma que el tiempo medio real de un SOC permanezca constante.
- La igualdad se refiere a la distribución de alertas generadas. El subconjunto
  asignado a un analista puede tener una distribución de dificultad distinta.
- No se ha ejecutado una campaña con `beta>0`; no hay resultados para atribuir
  efectos de rendimiento a esta extensión.
- Los resultados publicados corresponden al modelo histórico de servicio sin
  ajuste por dificultad. No deben reinterpretarse como resultados de esta
  extensión.

## Referencia de implementación

`ScenarioConfig.difficulty_service_beta` configura el parámetro. El factor
ambiental por alerta se calcula en `src/hls/ia_l1_l2_simulation.py`; el motor
`src/hls/rq1_allocation.py` mantiene las duraciones nominales en los argumentos
de despacho y aplica `realized_scale_by_alert` solo al tiempo de finalización.
`simulate_l1_l2` propaga el mismo factor a ambas etapas y conserva el deadline
original. Con el valor predeterminado cero no se construye una escala y se
mantiene la ruta histórica.
