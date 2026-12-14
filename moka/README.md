# Moka — cafetera italiana de 3 tazas + pocillo de vidrio

Cafetera italiana octogonal clásica (tipo Moka Express, sin marca) modelada pieza por
pieza como se fabrica, y un pocillo de vidrio prensado con café. Toolchain: Sculta
(geometría, GLB) + Jolteon (path tracing CPU). Un solo origen por tema:

| Tema | Fuente única | Genera |
|---|---|---|
| Dimensiones | `params.py` | todo |
| Geometría | `gen_moka.py`, `gen_pocillo.py`, `gen_set.py` (+ `geom.py`) | `out/*.sculta` → `out/*.glb` |
| Materiales | `materials.py` (LIB + `sculta()` / `jolt()` / gate / audit GLB) | cada `mat()` de `.sculta` y `.jolt`, `KHR_materials_volume` |
| Renders | `render/make_hero.py`, `render/make_open.py` (+ `render/scene.py`, `render/prep.py`) | `render/<shot>.jolt` → `renders/<shot>.png` |
| Build | `build.sh` (`--renders` para los finales) | todo lo anterior |

## Renders finales

- `renders/hero.png` — 1600×1067, cafetera cerrada + pocillo sobre mesada de piedra, 3/4 frontal, 15°.
- `renders/open.png` — 1600×1067, misma escena con la tapa abierta (100°, pose verificada sin
  interferencias por lint) y café recién subido en el colector, vista desde más arriba (34°). El
  pocillo es utilería en este plano: queda cortado por el borde a propósito (`hero(false)`).

Ambos con `strict=true` (log en `renders/<shot>.log`). Cámara/luces: ver "Escena".

## Piezas (nombres estables en el GLB)

| Pieza | Construcción | Material(es) |
|---|---|---|
| `boiler` (caldera) | fundición de pared 2.6 mm, piso 4 mm, cuello mecanizado con rosca macho (paso 2.5), boss de la válvula | `alu_cast_satin` (exterior), `alu_cast_raw` (interior), `alu_machined` (cuello, rosca, agujero de válvula) |
| `valve_body`, `valve_pin` | válvula de seguridad: hexágono 10 mm + capuchón, roscada en el boss, perno de 0.9 mm | `nickel_plated`, `steel_stainless` |
| `funnel` (embudo) | chapa embutida 0.8 mm: pestaña, canasto perforado (hex), cono, tubo | `alu_sheet` |
| `gasket` | junta de NBR en el alojamiento del colector | `rubber_nbr` |
| `filter_plate` | placa filtro 0.4 mm perforada (463 agujeros) | `alu_sheet` |
| `collector` (colector) | fundición: pared 2.4 mm, piso, columna central con su conducto, pico en V, rosca hembra, lengüeta del mango, orejas de la bisagra, ranura, agujeros pin/tornillo | `alu_cast_satin`, `alu_cast_raw`, `alu_machined` |
| `lid` (tapa) | octogonal, domo, labio de centrado, lengüeta + nudillo de bisagra | `alu_cast_satin`, `alu_cast_raw` (cara inferior) |
| `hinge_pin` | perno pasante por orejas y nudillo | `steel_stainless` |
| `knob`, `knob_screw` | perilla octogonal de baquelita atornillada desde abajo | `phenolic_black`, `steel_stainless` |
| `handle`, `handle_screw` | mango de baquelita con agujero de dedos y sección facetada (chaflanes), diente de posición, tornillo M4 en avellanado contra la lengüeta | `phenolic_black`, `steel_stainless` |
| `coffee_upper`, `crema_upper` (solo pose `--coffee`) | café recién subido en el colector (0.15 mm separado de las paredes y de la columna) con una película de espuma de 1.2 mm encima | `coffee`, `crema_foam` |
| `cup`, `coffee`, `crema` (pocillo) | vidrio: una sola revolución de la sección completa (pie, fondo grueso, pared 2.4, labio redondeado) + asa barrida; café 0.15 mm adentro del vidrio; crema con burbujas | `glass_soda_lime`, `coffee`, `crema_foam` |

Masas estimadas (volumen Sculta × densidad): aluminio ≈ 455 g, baquelita ≈ 19 g, acero/latón ≈ 9 g,
junta ≈ 4 g → cafetera ≈ 0.49 kg vacía. Pocillo ≈ 100 g de vidrio, 80 ml de café.

Holguras reales: 0.2 mm por defecto entre piezas, 0.6 mm de junta visible en la cintura,
roscas macho/hembra con la misma fase de hélice y 0.2 mm de juego, tapa 0.2 mm sobre el borde.

## Dimensiones

Fuentes: fichas de venta de la moka octogonal de 3 tazas (JB Hi-Fi, Maxicoffee, Mydeal)
coinciden en **~160 mm de alto y ~90 mm de base**. No hubo acceso a fotos/planos (las
descargas de imágenes fueron rechazadas), así que **todo lo demás es asumido** a partir de la
construcción estándar de este tipo de cafetera. Valores en `params.py` (mm):

| Cota | Valor | Fuente |
|---|---|---|
| Alto total (a la perilla) | 157.4 | ficha ~160 |
| Base (entre caras) | 90.0 | ficha ~90 |
| Cintura (entre caras) | 68.8 | asumido |
| Borde superior del colector (entre caras) | 85.2 | asumido |
| Alto caldera / borde colector | 66.0 / 138.0 | asumido |
| Pico: avance sobre la cara / sobre el borde | 12.9 / 7.0 | asumido |
| Mango: alto × profundidad × ancho | 49.7 × 32.4 × 12.0 | asumido |
| Paredes: caldera / colector / tapa | 2.6 / 2.4 / 1.8 | asumido |
| Rosca: paso / profundidad / largo | 2.5 / 1.2 / 10 | asumido |
| Válvula: hexágono / altura del eje | 10 / 40 | asumido |
| Pocillo: Ø base / Ø boca / alto / pared / fondo | 48 / 66 / 62 / 2.4 / 8 | asumido |
| Nivel de café en el pocillo | 46 (≈80 ml) | asumido |

## Materiales (`materials.py`)

Metales con F0 lineal medido dentro de rango (aluminio 0.912, inox 0.58, níquel 0.66/0.61/0.53),
`metallic` exactamente 0 o 1, dieléctricos con albedo sRGB 0.03–0.90. El gate
(`python3 materials.py`) y la auditoría de GLB (`audit_glb`) fallan el build si algo se sale.
Lo que glTF no lleva (smudge, scratches, bevel de render, stipple de fundición, shaders de
piedra/crema) vive en `pt=` de cada entrada y solo lo emite `jolt()`.

- Vidrio y café son sólidos cerrados transmisivos. Sculta no exporta `KHR_materials_volume`:
  `materials.inject_extensions()` lo agrega al GLB después del export (vidrio: atenuación
  (0.72, 0.88, 0.82) a 0.10 m; café: (0.42, 0.16, 0.05) a 3 mm) y el render lo toma con `from=`.
- `alu_cast_satin` es el exterior pulido (rugosidad 0.12, huellas suaves); `alu_cast_raw` el
  interior en bruto (0.55, stipple de fundición); `alu_machined` las superficies torneadas.

## Escena

- `gen_set.py`: losa de piedra pulida mate (top en z=0) de 3 m de fondo — desde la cámara del
  hero su borde trasero queda fuera de cuadro y el fondo es la propia mesada que se apaga — y
  barrido de papel detrás. Los shots giran el set para enfrentarlo a la cámara.
- Pose de reposo desde la malla (`place(z=0)` = punto más bajo sobre la mesada).
- Luces (relativas a la cámara, `render/make_hero.py:CFG`): cada cara visible del octógono
  refleja una luz elegida a propósito (key en la cara de la válvula, tiras de recorte en las
  caras que se alejan, panel trasero para la tapa y la crema, tarjeta de rebote sobre la mesa
  para las caras del colector que miran hacia abajo), pool cálido al fondo, env casi apagado.
  En el plano abierto (`render/make_open.py`) `fill_r` y `top` bajan 1 stop y `rim_r` 1.6
  stops: con la tapa abierta su cara inferior espeja `rim_r` y se volvía un plato blanco
  (diagnóstico: bajar cada luz 3 stops por separado; solo `rim_r` movía la tapa, 190 → 135 de
  255; bajar la rugosidad 0.55 → 0.28 casi no la cambiaba).
- `render/prep.py` deriva un GLB de render por asset: separa cada pieza multi-material en
  objetos `<pieza>__<material>` (Jolteon `mat()` reemplaza todos los materiales de un objeto)
  y prefija los materiales con el asset (`moka.coffee` ≠ `pocillo.coffee`) para que `from=`
  no sea ambiguo. La geometría y el buffer binario quedan idénticos.
- `hero(false)` solo en piezas que la cámara no puede ver (internas, el set, y el café, porque
  los rayos de visibilidad de strict atraviesan sólidos transmisivos) y en el pocillo del plano
  abierto, que está cortado por el cuadro a propósito.
- `dark_field=true`: el cuadro es low-key (fondo oscuro, café negro); strict juzga exposición
  sobre el primer plano y ruido contra un piso de señal en vez del error relativo de píxeles
  casi negros.

## Reconstruir

```bash
./build.sh            # modelos + gates (strict, lint, extensiones glTF, auditoría) ~1 min
./build.sh --renders  # + los dos finales (CPU, ~10-20 min cada uno en 4 núcleos)
# lookdev rápido, nunca para entregar:
python3 render/make_hero.py --res 720x480 --spp 32 --no-strict --tag ld
```

## Verificación

- `sculta eval --strict`: todas las piezas `WT=ok` (cafetera cerrada, abierta, pocillo, set).
- `sculta lint`: sin intersecciones ni contactos rasantes. Hallazgos permitidos (y solo
  esos, `build.sh` falla con cualquier otro): `THIN_WALL filter_plate` — la placa filtro real
  es chapa de 0.4 mm — y `THIN_WALL backdrop` — el papel de estudio del set tiene 1 mm.
- GLB: cada primitiva tiene un material de la librería y `metallic` ∈ {0, 1}; conjunto de
  materiales por pieza verificado (`gen_moka.PART_MATERIALS`).
- Renders: strict PASS, y cada final mirado entero y en recortes (metal, vidrio, juntas,
  válvula, pico, bisagra, mango).

## Limitaciones

- Sin referencias visuales: proporciones de pico, mango, perilla y tapa son de memoria del
  objeto; dos cotas tienen fuente (alto y base).
- Caras del octógono perfectamente planas: el aluminio real tiene ondulación de pulido que
  rompe los reflejos; acá solo la simulan las huellas (`smudge`).
- Rosca/junta/placa/embudo son reales pero nunca se ven en estos dos planos.
- CPU sin GPU: 192 spp + denoiser À-Trous; a 100 % quedan restos de grano en la piedra lejana
  y en las caras de la perilla/mango de baquelita.
- El flanco del pico se ve naranja en el hero: es el reflejo de la crema del pocillo (verificado
  renderizando sin el pocillo), físicamente correcto pero puede leerse como cobre.
- En el plano abierto las paredes interiores del colector y la columna (aluminio en bruto,
  rugosidad 0.55) quedan muy claras: las ilumina el key de frente y se leen más porcelana que
  fundición. La cara inferior de la tapa tenía el mismo problema por `rim_r`; con `rim_r` 1.6
  stops más bajo en ese plano ya se lee como aluminio satinado, aunque todavía clara.
- La espuma del colector (`crema_upper`) tiene un moteado procedural algo grueso: de cerca
  recuerda a corcho más que a crema.
- Sin vapor, sin gotas, sin manchas de café dentro del colector (cafetera nueva).
- `out/` y `renders/*.log` son intermedios (ver `.gitignore`); nada fue commiteado.
