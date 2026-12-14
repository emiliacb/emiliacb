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
| Coreografía del desarme | `explode.py` (pose de cada pieza en función del tiempo) | las poses del video y las poses Sculta que lintea `build.sh` (`gen_moka.py --explode T`) |
| Video | `render/make_video.py` | `renders/moka_desarme.mp4` |
| Build | `build.sh` (`--renders` stills, `--video` el video) | todo lo anterior |

## Renders finales

- `renders/hero.png` — 1600×1067, cafetera cerrada + pocillo sobre mesada de piedra, 3/4 frontal, 15°.
- `renders/open.png` — 1600×1067, misma escena con la tapa abierta (100°, pose verificada sin
  interferencias por lint) y café recién subido en el colector, vista desde más arriba (34°). El
  pocillo es utilería en este plano: queda cortado por el borde a propósito (`hero(false)`).

Ambos con `strict=true` (log en `renders/<shot>.log`). Cámara/luces: ver "Escena".

## Video: `renders/moka_desarme.mp4`

15 s, 24 fps (360 cuadros), 1280×720, H.264 High (`libx264 -profile:v high -crf 16 -preset
slow -tune film`, yuv420p, faststart), fundido desde negro de 0.4 s y a negro de 0.6 s (solo en
el MP4; los PNG de `out/video/final/frames_bk/` quedan sin fundido). La cafetera se desarma
sobre la misma mesada del hero, en el orden real:

| t (s) | Qué pasa (`explode.py:TRACKS`) |
|---|---|
| 0–2.0 | cafetera armada, quieta |
| 2.0–6.8 | el colector (con junta, placa, tapa, perilla y mango) da **4 vueltas** antihorarias vistas desde arriba — rosca derecha, así se desenrosca — subiendo un paso (2.5 mm) por vuelta: 10 mm, toda la rosca macho del cuello. Acelera y frena en 0.72 s; en crucero 14.7°/cuadro |
| 6.8–8.8 | con la rosca ya libre, el grupo superior sube derecho hasta 134.6 mm (corte de plano a los 7.3 s) |
| 7.4–12.0 | la válvula de seguridad da 6.1 vueltas (M6×1) saliendo 6.1 mm por el eje de su cara, hasta que la punta del vástago roscado vuelve a pasar el boss; 12.0–12.6 sigue derecha hasta 26 mm; su perno sale 12 mm (12.3–13.0) |
| 7.9–9.7 | el embudo sale de la caldera (82 mm) |
| 9.2–10.9 | junta y placa filtro bajan del asiento del colector y quedan entre embudo y colector |
| 9.9–10.9 | el perno de la bisagra sale 18 mm hacia la cámara |
| 10.2–11.0 | el tornillo del mango (M4×0.7) da 10.5 vueltas y retrocede 7.34 mm, lo que tenía enroscado en la lengüeta; recién ahí el mango sale 22 mm de la lengüeta (11.0–12.2) y el tornillo sale 48 mm del mango (11.8–12.9) |
| 10.8–12.0 | la tapa sube 28 mm |
| 11.1–11.9 | el tornillo de la perilla (M4×0.7) da 10.7 vueltas desde abajo de la tapa y baja 7.5 mm, lo enroscado en la perilla (la perilla no gira: se la sostiene); después la perilla sube 22 mm (11.9–12.9) y el tornillo sigue bajando hasta 14 mm (11.9–12.7) |
| 13.0–15.0 | vista explotada final, quieta (2 s) |

- **Roscas** (lo que corrige esta versión; la anterior giraba el colector una vuelta y lo
  levantaba, con una rosca de 4). Cada unión roscada gira hasta que su rosca queda libre —
  hasta que la punta de la rosca macho pasa el extremo exterior de la hembra — subiendo un
  avance por vuelta todo el tiempo, y recién después sigue en línea recta:

  | Unión | Avance | Enganchada | Recorrido hasta liberar | Vueltas | Paso |
  |---|---|---|---|---|---|
  | colector ↔ cuello de la caldera | 2.5 mm, 1 entrada | 10.0 mm | 10.0 mm | 4 | `params.py`, rosca modelada |
  | válvula ↔ boss + pared | 1.0 mm | 4.57 mm | 6.1 mm (el vástago sobresale 1.5 mm adentro) | 6.1 | asumido M6×1 (el del hexágono de 10 mm) |
  | tornillo del mango ↔ lengüeta | 0.7 mm | 7.34 mm | 7.34 mm | 10.5 | asumido M4×0.7 |
  | tornillo de la perilla ↔ perilla | 0.7 mm | 7.5 mm | 7.5 mm | 10.7 | asumido M4×0.7 |

  Los recorridos salen de las mismas cotas que usa `gen_moka.py` (`explode.py`, sección
  threads), y `explode.py` los afirma al importarse: ángulo total / 360 = recorrido / avance;
  subida = vueltas × avance en 101 instantes de cada hélice; la recta empieza cuando termina
  la hélice; quietos inicial y final ≥ 2 s. `python3 explode.py` y `make_video.py --threads`
  imprimen ángulo y altura en el primer y el último cuadro de cada hélice. Probado sobre el
  modelo con lint: subir derecho desde 4 vueltas (10 mm) queda limpio a +0.3/+1/+2.5 mm; desde
  3.75 vueltas + 0.4 mm la rosca todavía intersecta; girar al revés intersecta enseguida. Las
  roscas de la válvula y de los tornillos no están modeladas (pasos asumidos en `params.py`);
  los tornillos son cilindros lisos: su giro está en las poses pero no se ve.
- **Velocidad de giro**: el octógono se repite cada 45° y el hexágono de la válvula cada 60°;
  pasado medio período por cuadro un giro se lee al revés (rueda de carreta). Por eso las 4
  vueltas duran 4.8 s (≤ 14.7°/cuadro, 1/3 del período, con rampas suaves en vez del ease que
  pica a 1.5× la media) y la válvula va a ≤ 23.4°/cuadro (0.39).
- **Dos planos fijos con corte en la subida** (7.3 s, medio segundo después de que la rosca
  quedó libre). A: 3/4 cercano (az 18°, el 12°, 0.95 m, fov vertical 15°) para el desenroscado.
  B: abierto (az 30°, el 10°, 1.55 m, fov 15°) para el desarme completo; la altura del target
  (166 mm) centra la pila explotada final. `make_video.py --framing` verifica en los 360 cuadros
  que todas las piezas (cajas de `out/moka.eval.txt` transformadas con las mismas operaciones)
  queden dentro del cuadro con 4.5 % de borde.
- **Por qué cámara fija**: a 24 spp por cuadro la piedra conserva ~10 % de grano después del
  denoiser. Con cámara fija y las mismas semillas en cada cuadro, un píxel estático se renderiza
  idéntico de cuadro a cuadro: el grano queda congelado como textura de la piedra. Una cámara en
  movimiento lo haría deslizar o hervir. Por la misma razón no hay zoom digital: re-muestrear un
  recorte que se mueve haría titilar un grano del tamaño de un píxel, y placas de 1440×810 para
  recortar costaban 27 % más.
- **Ventana de acción**: por plano, el recuadro donde algo se mueve (unión de las cajas en
  pantalla de las piezas que se mueven en todos los cuadros del plano, +96 px para sombras y
  rebotes): A (306, 0)–(974, 543), B (327, 0)–(861, 720), ~40 % del cuadro. Afuera, el cuadro es
  una placa fija del plano, renderizada una vez en su pose quieta (armada para A, explotada para
  B); adentro se renderiza cada cuadro con la misma cámara descentrada (como la pasada de
  baquelita) y entra sobre la placa con una rampa de 8 px que empieza 40 px adentro de su borde.
  Medido en los cuadros de la versión anterior: fuera de esas cajas ningún píxel cambió más que
  el titileo aislado del grano (1–2 niveles). Medido en el cuadro 138: la ventana contra el
  cuadro entero con las mismas semillas tiene otro ruido pero sesgo ≤ 0.14/255 (lineal) aun
  pegado a su borde, y fuera de la ventana la placa fija difiere del cuadro entero solo en ese
  titileo (media 0.7 niveles). Cuesta ~40 % de un cuadro entero y deja el grano de afuera
  exactamente congelado.
- **Motion blur**: Jolteon no lo tiene. Cada cuadro es el promedio en luz lineal de 3 renders a
  8 spp en 1/6, 1/2 y 5/6 de un obturador de 180° (semillas 42–44, las mismas en todos los
  cuadros). Medido antes: 3×8 spp da el mismo ruido que 1×24 spp; 6×4 spp no baja el ruido,
  oscurece ~10 % la mesada (el denoiser a 4 spp pierde energía) y cuesta 26 % más. En el giro
  el mango barre hasta 33 px por obturador y 3 muestras se ven como 3 copias: esos cuadros (100,
  f57–f156) llevan N = recorrido / 3 px sub-renders (hasta 12, siempre a 8 spp) en una ventana
  alrededor de las piezas que se mueven (+48 px), cada uno con una máscara emisiva de esas
  piezas, y su promedio reemplaza al cuadro solo donde las piezas pasan (unión de las máscaras,
  +1 px). La versión anterior lo componía en la caja entera de las piezas: ahí el grano estático
  cambiaba cada vez que cambiaba N (en el mapa de cambios entre sus cuadros se ve un rectángulo
  alrededor del colector). Verificado en el cuadro 138 contra 12 sub-renders de cuadro entero:
  diferencia media 1.8 niveles donde hay movimiento, sesgo +0.02, el mango sin las 3 copias; los
  píxeles fuera de la máscara son los de la placa bit a bit. Las escenas idénticas se renderizan
  una vez (caché por hash del texto, `out/video/final/plates/`, `mw/`, `bk/`).
- **Pasada de baquelita**: el mango y la perilla (fenólico negro semibrillante) reciben casi
  toda su luz reflejando el aluminio pulido de al lado, caminos brillo→brillo que el path
  tracer encuentra pocas veces: a 24 spp quedaban sal y pimienta (correlación del grano entre
  dos semillas 0.13: ruido de muestreo, no textura; subir la rugosidad no cambió nada). Cada
  cuadro re-renderiza solo dos ventanas alrededor de esas piezas a 192 spp en total (repartidos
  en los mismos instantes del obturador que el cuadro) más una máscara emisiva de sus píxeles
  exactos (oclusión incluida), y las compone sobre el cuadro con esa máscara; el resto del
  cuadro conserva su grano congelado. La ventana es la misma cámara descentrada: `shift` en
  anchos/altos de ventana y fov vertical escalado al alto de la ventana — dado como `lens=`
  porque `camera(fov=)` se recorta a ≥ 5° (verificado contra la máscara del cuadro entero:
  99.7–99.9 % de píxeles iguales). Cuadros sin pasada en `out/video/final/frames/`, con
  pasada en `frames_bk/` (de donde sale el MP4); ventanas en caché en `out/video/final/bk/`.
- **Strict por cuadro**: cada sub-render corre `--no-strict` y se parsea su lista de checks;
  cualquier falla que no sea `NOISE_OK` queda en `out/video/final/frames*.csv` (columna
  `checks_failed`; uno por proceso). `NOISE_OK` falla por diseño a 8 spp por sub-render. Las
  placas fijas de cada plano son cuadro entero y se juzgan completas (prefijo `rest:`); en las
  ventanas `VIS_OK` y `CLIP` no aplican (las piezas fuera de la ventana "no se ven") y se
  descartan.
- **Reanudable y en paralelo**: cada cuadro guarda al lado un `.key` con el hash de todas las
  escenas que lo componen, y un cuadro cuyo `.key` no coincide se vuelve a hacer: con la regla
  "saltear si el PNG existe", un cambio de coreografía habría dejado cuadros viejos mezclados.
  PNG escritos a nombre temporal + rename. `--stride k:n` reparte los cuadros entre procesos
  (cada uno con sus `.jolt` y temporales); el MP4 se codifica cuando todos los cuadros están al
  día.
- **Una pieza = un objeto del GLB armado**: las poses son operaciones `move`/`rot` por pieza en
  espacio de modelo (antes del giro y del `place` del asset), las mismas que `gen_moka.py
  --explode T` aplica en Sculta para lintear. Rotaciones de un solo eje por operación (sin
  ambigüedad de orden de Euler); la válvula gira sobre su propio eje inclinado (descompuesto).
- **Set y luz**: `gen_set.py --deep` (mesada de 6 × 6 m, papel a 6 m) para que el plano abierto no
  vea el borde de la losa; el grano fino de la piedra se prefiltra a su media en este plano (a
  1–1.5 m queda muy por debajo de un píxel). Las luces son las del hero, fijas en el mundo a la
  orientación del hero (no siguen a la cámara), apuntadas 3 cm más arriba (0.11 m, entre el centro
  de la cafetera armada y el de la explotada); el key con `feather=1`. El pocillo no aparece: el
  video es el desarme y la pila explotada ocupa su lugar. El plano B apaga `rim_l`: desde ese
  ángulo ya no refleja en ninguna cara visible
  (la cafetera cambia < 3 % sin ella) y el plano de su panel cruzaba la mesada visible justo al pie
  de la luz, dibujando una cuña de luz con borde duro a la izquierda (diagnóstico: apagar cada luz
  por separado; solo `rim_l` la borraba; cambiar `spread`, `feather` o alejarla no).
- **Costo**: COSTO_PENDIENTE
- **Versión anterior** (una vuelta): sus cuadros, placas, hoja de contactos y MP4 quedaron en
  `out/video/final_1turn/` y `out/video/animatic_1turn/` para comparar; se pueden borrar.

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
| Paso de rosca: válvula / tornillos de mango y perilla (no modeladas; solo mueven el desarme) | 1.0 (M6) / 0.7 (M4) | asumido |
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
./build.sh            # modelos + gates (strict, lint, extensiones glTF, auditoría,
                      # 19 poses del desarme) ~3 min
./build.sh --renders  # + los dos finales (CPU, ~10-20 min cada uno en 4 núcleos)
./build.sh --video    # + el video (horas en 4 núcleos; se puede cortar y retomar)
python3 explode.py                         # roscas: vueltas = recorrido hasta liberar / avance
python3 render/make_video.py --threads     # lo mismo en los cuadros del video + muestras de blur
python3 render/make_video.py --stride 0:2 & python3 render/make_video.py --stride 1:2  # 2 procesos
# lookdev rápido, nunca para entregar:
python3 render/make_hero.py --res 720x480 --spp 32 --no-strict --tag ld
python3 render/make_video.py --still 6.5 --res 640x360 --spp 16 --tag ld   # un instante
python3 render/make_video.py --still 10 --res 640x360 --spp 16 --tag x --light rim_r=-20
python3 render/make_video.py --framing    # solo el chequeo de encuadre, sin render
python3 render/make_video.py --bakelite   # solo la pasada de baquelita sobre lo ya renderizado
python3 render/make_video.py --animatic   # 480x270, 4 spp, sin blur -> out/video/animatic.mp4
python3 render/make_video.py --qa --res 640x360 --spp 256   # strict completo, 1 por segundo
```

## Verificación

- `sculta eval --strict`: todas las piezas `WT=ok` (cafetera cerrada, abierta, pocillo, set).
- `sculta lint`: sin intersecciones ni contactos rasantes. Hallazgos permitidos (y solo
  esos, `build.sh` falla con cualquier otro): `THIN_WALL filter_plate` — la placa filtro real
  es chapa de 0.4 mm — y `THIN_WALL backdrop` — el papel de estudio del set tiene 1 mm. En
  `set_deep` además `THIN_WALL` y `EXTREME_ASPECT` de la mesada: una losa de 6 × 6 m y 30 mm
  dispara las heurísticas de proporción.
- Desarme: `build.sh` lintea la cafetera en 19 instantes de `explode.py:LINT_TIMES` (armada;
  el giro a 90, 540, 990, 1350 y 1440°; la subida a +0.3 y +2 mm de la rosca libre; la válvula
  a media vuelta; cada fase; final): limpia salvo `THIN_WALL filter_plate`. Un barrido aparte
  (el giro cada 90°, 16 poses, y cada 3 cuadros desde la subida hasta el final, 50 poses) dio 63
  limpias y 3 `GRAZING_GAP` justo al empezar una separación: caldera↔válvula a 7.5 y 7.625 s
  (0.002 y 0.03 mm) y tornillo de la perilla↔tapa a 11.125 s (0.02 mm). Es la luz real de una
  pieza que empieza a alejarse mientras es menor que la ventana rasante de Sculta (5e-4 × la
  diagonal del par, ~0.1 mm); por eso `LINT_TIMES` toma la válvula a media vuelta (0.5 mm) y no
  en su arranque. Ninguna intersección en ninguna pose. El giro solo se lintea en múltiplos de
  90°: con 28 segmentos por vuelta la flecha de la cuerda en r = 31 mm (~0.195 mm) iguala el
  juego de diseño de 0.2 mm y las mallas solo vuelven a coincidir cada 90°; a mitad de camino
  lint reporta `PART_INTERSECTION`/`GRAZING_GAP` caldera↔colector por el facetado.
- GLB: cada primitiva tiene un material de la librería y `metallic` ∈ {0, 1}; conjunto de
  materiales por pieza verificado (`gen_moka.PART_MATERIALS`).
- Renders: strict PASS, y cada final mirado entero y en recortes (metal, vidrio, juntas,
  válvula, pico, bisagra, mango).
- Video: ningún sub-render falla un check de strict salvo `NOISE_OK` (`frames.csv`); los 264
  PNG se leen; el MP4 decodificado contra los PNG da PSNR medio 42.3 dB (mínimo 40.3 dB, sin
  contar los fundidos); los cuadros quietos del principio (f0–f21) y del final (f214–f263) son
  idénticos bit a bit; el corte cae entre f81 y f82; en una zona quieta de la mesada el cambio
  mediano entre cuadros es 0.02 niveles de 255. La pasada de baquelita cambia 0.5 % de los
  píxeles de cada cuadro (máximo 1.8 %), sus ventanas coinciden con el cuadro al píxel (la
  correlación de bordes es máxima sin desplazamiento) y con la baquelita quieta (f118–f147)
  no cambia entre cuadros (0.00–0.04 niveles). Mirados: hoja de contactos, cuadros sacados del
  MP4 (fundidos, giro, corte, desarme, final) y recortes al 200 % del mango y la perilla.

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
- Video: el grano de la mesada (~10 % en primer plano, más en la mesada lejana y oscura) se
  ve, aunque quieto; fuera de la ventana de acción está congelado exacto, adentro titila un
  poco cerca de las piezas que se mueven (sombras, rebotes). El motion blur sigue siendo de
  muestras discretas (cada ≤ 3 px en el giro, 3 muestras en el resto, donde el recorrido es
  ≤ 9 px); los reflejos y sombras de las piezas que se mueven sobre las que no (el mango en el
  aluminio de la caldera, las sombras en la mesada) quedan fuera de la máscara y conservan 3
  pasos (son blandos, no se notan). Las 4 vueltas a ~1 vuelta/s seguidas, sin re-agarrar, son
  más continuas que las de una mano. En el plano abierto las piezas chicas son chicas
  (hexágono de la válvula ≈ 17 px, tornillos ≈ 12 px, perno de bisagra ≈ 4 px): el giro de la
  válvula se ve pero chico, el de los tornillos no se ve (cilindros lisos), y ninguna tiene el
  plano propio que la skill pide para piezas de menos de ~20 px. Las piezas se mueven en línea
  recta con rampas suaves, sin manos ni física; arriba del horizonte de la mesada el fondo es
  negro. Sin sonido.
- Video: los pasos de la válvula (M6×1) y de los tornillos (M4×0.7) son asumidos, sin
  referencia; la rosca de la válvula no está modelada (vástago liso), así que su recorrido
  hasta liberar sale de la geometría del vástago, no de una rosca que lint pueda probar.
- Video: la baquelita sale de la pasada a 192 spp (ver arriba) y se ve como en el hero; la cara
  interior del mango, que refleja el aluminio de frente, conserva un brillo granulado (también
  en el hero). Los reflejos del mango y la perilla en el aluminio vienen del cuadro a 24 spp.
- `out/` es intermedio, se regenera con `./build.sh` (lo pesado está en `.gitignore`).
