# Moka — cafetera italiana de 3 tazas + pocillo de vidrio

Cafetera italiana octogonal clásica (tipo Moka Express, sin marca) modelada pieza por
pieza como se fabrica, y un pocillo de vidrio prensado con café. Toolchain: Sculta
(geometría, GLB) + Jolteon (path tracing; CPU, y Metal para el video). Un solo origen por tema:

| Tema | Fuente única | Genera |
|---|---|---|
| Dimensiones | `params.py` | todo |
| Geometría | `gen_moka.py`, `gen_pocillo.py`, `gen_set.py` (+ `geom.py`) | `out/*.sculta` → `out/*.glb` |
| Materiales | `materials.py` (LIB + `sculta()` / `jolt()` / gate / audit GLB) | cada `mat()` de `.sculta` y `.jolt`, `KHR_materials_volume` |
| Renders | `render/make_hero.py`, `render/make_open.py` (+ `render/scene.py`, `render/prep.py`) | `render/<shot>.jolt` → `renders/<shot>.png` |
| Coreografía del desarme | `explode.py` (pose de cada pieza en función del tiempo) | las poses del video y las poses Sculta que lintea `build.sh` (`gen_moka.py --explode T`) |
| Video | `render/make_video.py` (planos, animatic, render final, verificación) + `render_local.sh` (lo corre en un Mac con Metal) | `renders/moka_desarme.mp4` |
| Build | `build.sh` (`--renders` stills, `--video` el video) | todo lo anterior |

## Renders finales

- `renders/hero.png` — 1600×1067, cafetera cerrada + pocillo sobre mesada de piedra, 3/4 frontal, 15°.
- `renders/open.png` — 1600×1067, misma escena con la tapa abierta (100°, pose verificada sin
  interferencias por lint) y café recién subido en el colector, vista desde más arriba (34°). El
  pocillo es utilería en este plano: queda cortado por el borde a propósito (`hero(false)`).

Ambos con `strict=true` (log en `renders/<shot>.log`). Cámara/luces: ver "Escena".

## Video: `renders/moka_desarme.mp4`

15 s, 24 fps (360 cuadros), 1280×720, H.264 High (`libx264 -crf 16`; 14 o 12 solo si el MP4
no llega a 40 dB de PSNR contra los PNG), yuv420p, BT.709 con sus etiquetas, faststart;
fundido desde negro de 0.4 s y a negro de 0.6 s (solo en el MP4), sin sonido. Ocho planos con
la cámara en movimiento y cortes en la acción. La cafetera se desarma sobre la misma mesada
del hero, en el orden real.

**Estado:** el animatic (480×270, `out/video/animatic.mp4` y `animatic_shots.png`, locales)
está aprobado. El MP4 final se renderiza con `./render_local.sh` (abajo), pensado para un Mac
con Metal. El MP4 no está en git (el `.gitignore` de la raíz del repo ignora `*.mp4`): en un
clon nuevo no existe hasta correr el script, y en la copia donde se hizo el animatic
`renders/moka_desarme.mp4` sigue siendo la versión vieja (11 s, una vuelta).

| t (s) | Qué pasa (`explode.py:TRACKS`) |
|---|---|
| 0–2.0 | cafetera armada, quieta |
| 2.0–6.8 | el colector (con junta, placa, tapa, perilla y mango) da **4 vueltas** antihorarias vistas desde arriba (rosca derecha: así se desenrosca) subiendo un paso (2.5 mm) por vuelta: 10 mm, toda la rosca del cuello. La última vuelta frena |
| 6.9–8.25 | con la rosca libre, la mitad superior sube derecho 124.6 mm y se asienta |
| 7.0–11.55 | la válvula de seguridad da 6.1 vueltas (M6×1) saliendo 6.1 mm por el eje de su cara; 11.6–11.95 sigue derecha 19.9 mm; su perno sale 12 mm (11.95–12.22) |
| 8.35–9.45 | el embudo sale de la caldera (82 mm) |
| 9.1–9.97 | junta (38.8 mm) y placa filtro (29 mm, 3 cuadros después) bajan del asiento del colector |
| 10.0–10.45 | el perno de la bisagra sale 18 mm por su eje; después la tapa sube 28 mm (10.5–10.95) |
| 10.05–10.45 | el tornillo del mango (M4×0.7) da 10.5 vueltas y retrocede 7.34 mm; sale 70 mm a través del mango (10.45–10.95) y el mango se desliza 22 mm fuera de la lengüeta (10.95–11.45) |
| 11.0–11.4 | el tornillo de la perilla (M4×0.7) da 10.7 vueltas desde abajo de la tapa y baja 7.5 mm (la perilla no gira: se la sostiene); la perilla sube 22 mm (12.12–12.6) y el tornillo baja 6.5 mm más |
| 12.6–15.0 | vista explotada final, quieta (2.4 s; la cámara termina de moverse) |

- **Roscas** (lo que pidió la revisión: la versión vieja giraba el colector una vuelta y lo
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
  imprimen ángulo y altura en el primer y el último cuadro de cada hélice (y el informe final
  del video los repite). Probado sobre el modelo con lint: subir derecho desde 4 vueltas
  (10 mm) queda limpio a +0.3/+1/+2.5 mm; desde 3.75 vueltas + 0.4 mm la rosca todavía
  intersecta; girar al revés intersecta enseguida. Las roscas de la válvula y de los tornillos
  no están modeladas (pasos asumidos en `params.py`); los tornillos son cilindros lisos: su
  giro está en las poses pero no se ve.
- **Velocidad de giro**: el octógono se repite cada 45° y el hexágono de la válvula cada 60°;
  pasado medio período por cuadro un giro se lee al revés (rueda de carreta). Pico del
  colector 15.3°/cuadro (0.34 del período), de la válvula 24.2°/cuadro (0.40).

### Planos (`make_video.py:SHOTS`; `--threads` imprime la tabla)

| Plano | t (s) | Lente | Movimiento de cámara | Qué pasa | Por qué |
|---|---|---|---|---|---|
| S1 | 0–2.2 | 50 mm | dolly in + arco | la cafetera armada; el colector arranca a los 2.0 s | apertura: ángulo bajo de héroe; el arco da paralaje sobre la piedra |
| S2 | 2.2–4.0 | 85 mm | órbita contra el giro | la mitad superior gira, el mango barre | la cámara va en sentido horario y el colector antihorario: se leen el giro y su sentido |
| S3 | 4.0–6.95 | 135 mm f/11 | macro: arco + grúa con la falda | la rosca sale de debajo de la falda vuelta a vuelta; la última frena; la falda se separa | el punto de la revisión: las 4 vueltas de una rosca de 2.5 mm, donde pasan |
| S4 | 6.95–8.25 | 35 mm | follow cam: grúa con la subida | la mitad superior sube 125 mm y se asienta | la cámara la acompaña: queda en su lugar del cuadro y la caldera se va abajo |
| S5 | 8.25–9.95 | 24 mm | sonda gran angular desde la válvula, grúa + paneo hacia arriba | la válvula gira en primer plano; sale el embudo; caen junta y placa | la válvula chica grande adelante y después lo que sale del medio, con perspectiva fuerte |
| S6 | 9.95–11.3 | 85 mm f/8 | arco + grúa sobre la mitad superior | perno de bisagra y tapa; tornillo del mango y mango | perno de 2 mm y tornillo de 7 mm necesitan plano cerrado; el arco muestra que salen por su eje |
| S7 | 11.3–12.2 | 135 mm f/11 | macro push-in, el foco sigue a la válvula | la última vuelta frena, la válvula sale hacia el lente y su perno sale de ella | la válvula mide 10 mm: macro |
| S8 | 12.2–15.0 | 50 mm | pull back + órbita + grúa hacia abajo | sale la perilla; la cafetera explotada entera, quieta 2.4 s | cierre: se aleja para mostrar dónde quedó cada pieza, fuera de los ejes de la válvula (−Y) y del mango (−X) para que ambos desplazamientos se vean |

- Cortes en la acción entre planos; fundidos solo al principio y al final. Lentes en
  equivalente full-frame (36 mm); Jolteon recibe `lens=` 1.5× (su sensor) y `fstop` 1.5×.
  `make_video.py --framing` verifica en los 360 cuadros que las piezas de cada plano (`keep`:
  todas en los abiertos, la que importa en los cerrados) queden dentro del cuadro con 4.5 % de
  borde: 0 cuadros fuera.
- **Destello en S3, corregido en el animatic**: con la cámara a 3–5° de altura las caras del
  colector que gira espejaban alternadamente el set oscuro y los brillos del key y el rim: la
  luminancia media del colector oscilaba 57 % por período de cara (8 Hz). Subiendo la cámara a
  11–14° espejan la mesada iluminada: 14 %. Medido como pide directing-videos (brillo medio
  del sujeto por cuadro), por plano: S1 4 %, S2 9 %, S3 14 %, S4 11 % (es la caldera que sale
  del cuadro), S5 4 %, S6 5 %, S7 11 % (la válvula que salta al foco), S8 5 %.
- **Set y luz**: `gen_set.py --deep` (mesada de 6 × 6 m, papel a 6 m) para que los planos
  abiertos no vean el borde de la losa; el grano fino de la piedra se prefiltra a su media (a
  1–1.5 m queda muy por debajo de un píxel). Las luces son las del hero, fijas en el mundo (no
  siguen a la cámara), apuntadas a 0.11 m (entre el centro de la cafetera armada y el de la
  explotada); el key con `feather=1`, más `kick_r`, un panel que solo tiene el video para que la
  tapa y las caras a −50° no queden negras desde las cámaras del lado del mango (S6, S8) ni la
  cara de la válvula en el plano bajo (S1). El pocillo no aparece.

### Render final: cámara en movimiento

Con la cámara quieta y las mismas semillas el grano se congela (un píxel quieto sale idéntico
en cada cuadro); con la cámara en movimiento no se puede, así que hacen falta más muestras:

- Cada cuadro es el promedio en luz lineal de N renders de cuadro entero repartidos en un
  obturador de 180°. N es **fijo en todo el plano**: el recorrido en pantalla más largo dentro
  del obturador en el cuadro más rápido del plano ÷ 4 px (regla de la skill), con tope 16. Un
  cambio de N dentro del plano rebaraja el grano por un cuadro; con N por cuadro, S2 lo
  cambiaba 22 veces en 43 cuadros.
- Cada sub-render lleva máx(S / N, 8) spp (con menos de 8 el reductor de ruido oscurece las
  superficies oscuras ~10 %), S = las muestras por cuadro del plano según la opción. La
  sub-render k usa la semilla 42 + k en todos los cuadros: el patrón de grano queda pegado a la
  pantalla y cambia poco entre cuadros (correlación 0.89–0.99 medida).
- Prueba de grano (12 cuadros seguidos de cada plano a 1280×720 con semilla fija, en CPU,
  cambio del residuo pasa-altos entre cuadros en zonas lisas, niveles de 255; criterio de la
  skill < 1–2): a 128 spp S1 ~0.9, S2 1.1, S4 0.9, S8 0.5; S5 1.3 y S6 1.5 a 128, por eso van a
  256 en A. S3 tiene el fondo de mesada desenfocado y claro, el más granulado (amplitud ~4
  niveles a 128 spp) pero también pegado a la pantalla (cambio ~0.6 por cuadro en el fondo).
  S7 no se midió aparte (macro como S3).

| Opción | S1 | S2 | S3 | S4 | S5 | S6 | S7 | S8 | Renders 1280×720 | CPU acá (4 núcleos Xeon 2.3 GHz, 2 procesos) |
|---|---|---|---|---|---|---|---|---|---|---|
| **A** (por defecto) | 128 | 128 | 128 | 128 | 256 | 256 | 128 | 128 | 2600 | ~11 h |
| B (menos grano) | 256 | 192 | 256 | 256 | 256 | 512 | 128 | 256 | 2600 | ~16.5 h |
| C (más barata) | 128 | 128 | 128 | 128 | 128 | 128 | 128 | 128 | 2600 | ~10 h |
| E = A+E (también B+E, C+E) | A con 32 sub-renders en S3 | | | | | | | | 3736 | ~15.5 h |

  N por plano (opción A): S1 2, S2 10, S3 16, S4 4, S5 6, S6 7, S7 6, S8 3
  (`make_video.py --plan`). E sube S3 a 32: en su cuadro más rápido lo que más se
  mueve recorre 194 px por obturador, así que con 16 muestras quedan pasos de ~12 px ahí (se
  ven como copias suaves, sobre todo en el mango); con 32, ~6 px. E duplica el costo de S3.
- Los tiempos de CPU son estimaciones a partir del cuadro del medio de cada plano renderizado
  acá a 16 y 64 spp (costo fijo + costo por spp), no de un render completo; cada render de
  1280×720 tiene ~5 s fijos (reductor de ruido y oráculos) aunque sea de 1 spp.
- **Metal (no medido)**: no tengo un Mac. Estimo **1–4 h para la opción A en un M4 Pro**: en el
  benchmark de Jolteon (M1) el path tracer en Metal es 1–4× más rápido que en la CPU del mismo
  M1, la GPU de un M4 Pro tiene más núcleos y trazado de rayos por hardware, y su CPU sola ya
  es varias veces la de este contenedor. El script mide el tiempo real: la línea de progreso
  da el tiempo restante desde el primer cuadro, y `--grain-test` da el total medido por plano.
- **CPU y Metal no se mezclan**: según el README de Jolteon, en Metal el ruido lo reconstruye
  MetalRR (una red neuronal), no el À-Trous de la CPU, y el muestreo es otro; su benchmark
  (Vulkan contra CPU) documenta imágenes distintas entre backends a igual spp. Así que la
  salida de Metal puede diferir algo de la de CPU (el animatic y la prueba de grano de arriba
  son de CPU): otro grano, sombras y reflejos apenas distintos. La clave de cada cuadro
  incluye el backend: si se cambia de backend, se rehacen todos los cuadros en vez de mezclar.
- **Reanudable**: un cuadro está hecho cuando su PNG existe y su `.key` coincide con el hash de
  las escenas que lo componen (+ backend); sus sub-renders quedan en `out/video/final/subs/`
  hasta que el cuadro se escribe, así que un corte a mitad de un cuadro de 16 sub-renders
  retoma en la que iba. PNG a nombre temporal + rename. `--stride k:n` reparte los cuadros
  entre procesos (cada uno con sus `.jolt` y temporales, ignorados por git).
- **Strict por cuadro**: cada sub-render corre `--no-strict` y se parsea su lista de checks
  (`out/video/final/log.w*.csv`, con dispositivo y tiempo). Fallan por diseño `NOISE_OK` (no
  se alcanza a estos spp, el ruido no se exige), `VIS_OK` y `CLIP` en los planos cerrados
  (piezas fuera de cuadro o cortadas por el borde a propósito) y `CAM_CLEAR` en S5 y S7 (la
  cámara a 4.7–4.9 cm de la mesada, sin tocarla); cualquier otro aparece en el informe.
- **Costo de la cámara**: la versión con dos planos fijos se estimaba en ~4 h de CPU acá
  (grano congelado a 24 spp por cuadro); los ocho planos en movimiento cuestan ~11 h (opción A),
  2.75×, por las muestras que pide la cámara en movimiento. El animatic: 0.9 h de CPU sumando
  procesos (~30 min con dos).

### Cómo renderizarlo (Mac con Metal)

Hace falta: Python 3 con numpy y Pillow, ffmpeg de Homebrew y Jolteon compilado con GPU.

```bash
cd ~/src/jolteon && cargo build --release --features gpu --bin jolteon   # una vez
cd <repo>/moka
python3 -m venv .venv && .venv/bin/pip install numpy pillow   # una vez, si faltan
brew install ffmpeg                                           # si falta
./render_local.sh --test --backend cpu   # opcional, ~1 min: el camino entero en 3 cuadros chicos
./render_local.sh --grain-test           # opcional: 12 cuadros por plano en Metal + grano y tiempo
./render_local.sh                        # el video: Metal, opción A
```

- `render_local.sh` busca Jolteon en `$JOLTEON`, en el `PATH` y en
  `~/src/jolteon/target/release/jolteon`, y usa el primero que renderiza de verdad una escena
  chica con el backend pedido; si ninguno sirve dice cómo compilarlo. Usa `.venv/` si existe.
- `--backend gpu` (por defecto; Metal en Mac) o `--backend cpu`; procesos en paralelo: 1 en
  GPU, 2 en CPU (`--jobs N` para cambiarlo; si la GPU no se llena en el Monitor de Actividad,
  `--jobs 2`). `--option B`, `C`, `E`, `B+E`, `C+E`. `--plan` muestra los renders por plano.
- Se puede cortar con Ctrl-C (o cerrar la terminal) cuando sea: el mismo comando retoma.
  Mientras renderiza, `caffeinate` evita que el Mac se duerma (con la tapa cerrada y sin
  corriente igual se duerme). Imprime el avance y el tiempo restante cada minuto; el detalle
  por cuadro queda en `out/video/final/logs/worker*.log`.
- `--grain-test` renderiza los cuadros finales de verdad (cuentan para el video) y escribe
  `out/video/final_grain_test.txt`: el grano por plano en Metal y el tiempo medido. Si algún
  plano pasa de 2 niveles por cuadro, `--option B` (se rehacen solo los planos que cambian).
- Al terminar codifica `renders/moka_desarme.mp4` y corre las verificaciones de la skill
  (`--verify-only` las repite sin renderizar): la mecánica en números, el archivo con ffprobe
  (duración, fps, resolución, color, sin sonido, decodificado entero), PSNR del MP4 contra los
  PNG tal como se codificaron (≥ 40 dB), hoja de contactos del MP4, cuadros sacados del MP4 a
  cada lado de cada corte, en el movimiento más rápido y en la pose final (enteros y el
  centro al 2×), la estabilidad del grano por plano y los checks de strict y el dispositivo de
  cada cuadro. Informe en `out/video/final_verify.txt`; imágenes en `out/video/final/check/`,
  `out/video/final_sheet.png`, `final_shots.png` y `final_mp4_sheet.png` (todo local e ignorado
  por git, el MP4 también). Las verificaciones no reemplazan mirar el video.
- Sale con error (sin codificar) si falta algún cuadro, y el informe dice `FALLA` si el archivo
  no tiene lo esperado o el PSNR no llega; el grano alto queda como `AVISO`.
- Lo que el script necesita de git: `render_local.sh`, `render/make_video.py`,
  `render/make_hero.py`, `render/scene.py`, `render/prep.py`, `materials.py`, `explode.py`,
  `params.py`, `geom.py`, `out/moka.glb`, `out/set_deep.glb` y `out/moka.eval.txt` (las cajas
  de las piezas: el encuadre y el desenfoque las leen; no hace falta Sculta; `./build.sh` lo
  regenera y solo cambia el tiempo de su primera línea, que no se usa). Sin HDR (el
  entorno `studio_soft` viene con Jolteon) ni `.jolt` de plantilla: las escenas se generan en
  `render/video_*.w<k>.jolt` y `out/render/*.glb`.
- **Versiones anteriores**: `out/video/final_1turn/` y `animatic_1turn/` (una vuelta),
  `animatic_2planos/` y `final_oldcam/` (dos planos fijos, 109 cuadros sin terminar),
  `animatic_zoom/`: locales, se pueden borrar.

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
./build.sh --video    # + el video con ./render_local.sh (Metal; sin GPU: ./build.sh --video --backend cpu)
./render_local.sh     # solo el video, sin Sculta (ver "Cómo renderizarlo"); se puede cortar y retomar
python3 explode.py                         # roscas: vueltas = recorrido hasta liberar / avance
python3 render/make_video.py --threads     # lo mismo en los cuadros del video + plan del render final
python3 render/make_video.py --plan --option B   # sub-renders y spp por plano de una opción
# lookdev rápido, nunca para entregar:
python3 render/make_hero.py --res 720x480 --spp 32 --no-strict --tag ld
python3 render/make_video.py --still 6.5 --res 640x360 --spp 16 --tag ld   # un instante
python3 render/make_video.py --still 10 --res 640x360 --spp 16 --tag x --light rim_r=-20
python3 render/make_video.py --framing    # solo el chequeo de encuadre, sin render
python3 render/make_video.py --animatic   # 480x270, 4 spp por muestra -> out/video/animatic.mp4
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
- Video, esta versión: la mecánica la afirma `explode.py` al importarse y la repite el informe
  (4 / 6.1 / 10.5 / 10.7 vueltas = recorrido / avance, orden, apoyo, quietos ≥ 2 s); encuadre
  de los 360 cuadros dentro del 4.5 % (0 fuera); destellos por plano ≤ 14 % (ver Planos); el
  animatic aprobado, decodificado entero (360 cuadros, 15.000 s) y mirado (hoja por plano y
  cuadros sueltos). El render final no se hizo acá: lo verifica `render_local.sh` al terminar
  (sección "Cómo renderizarlo"). Su camino se probó acá en CPU:
  `./render_local.sh --test --backend cpu` (3 cuadros a 320×180: dos seguidos de S3 y uno de
  S8), cortado con Ctrl-C al grupo de procesos a mitad de f0130 (no quedó ningún proceso; los 8
  sub-renders hechos de 13 se conservaron y al retomar se usaron), y terminado: MP4 de 3
  cuadros, ffprobe OK, PSNR 40.9 dB a crf 14 (a crf 16 daba 39.96 con cuadros de 8 spp: por
  eso el encoder baja el crf si hace falta), grano entre los dos cuadros de S3 1.2 niveles,
  cuadros sacados del MP4 mirados; y `--test --grain-test` (104 cuadros chicos + informe por
  plano con el tiempo medido). La misma prueba corrió también en una copia limpia sacada de git
  (`git archive HEAD moka`, sin `out/video/` ni nada ignorado): 54 s, `RESULTADO: OK`, así que
  lo que el script necesita está versionado. Metal no se pudo probar (este contenedor no tiene
  GPU): el script falla con el comando de compilación si el Jolteon encontrado no renderiza en
  GPU.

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
- Video: con la cámara en movimiento el grano no se puede congelar. Con las semillas fijas
  queda pegado a la pantalla (correlación 0.89–0.99 entre cuadros) y se lee como una textura
  fina quieta mientras la imagen se mueve debajo; lo más granulado es el fondo de mesada
  desenfocado y claro de S3 (~4 niveles de amplitud a 128 spp). El ruido no se exige
  (`NOISE_OK`). En Metal el grano puede ser otro (otro reductor de ruido) y no está medido:
  `./render_local.sh --grain-test` lo mide antes del resto.
- Video: el motion blur es de muestras discretas, N fijo por plano con pasos ≤ 4 px, salvo en
  S3: con tope 16 quedan pasos de hasta ~12 px en el instante más rápido del giro (opción E:
  ~6 px). Los reflejos y sombras de lo que se mueve también salen en N pasos (son blandos).
- Video: el mango y la perilla de baquelita ya no tienen la pasada aparte a 192 spp de la
  versión de cámara fija (sus ventanas suponían la cámara quieta); a 128 spp por cuadro pueden
  verse algo más granulados que en el hero. Sin medir en finales.
- Video: las piezas chicas siguen siendo chicas en los planos abiertos, pero cada una tiene su
  plano cerrado (S3 la rosca, S5 y S7 la válvula, S6 perno y tornillo del mango). Los tornillos
  son cilindros lisos: su giro está en las poses pero no se ve. Las piezas se mueven en línea
  recta con rampas suaves, sin manos ni física; arriba del horizonte de la mesada el fondo es
  negro. Sin sonido.
- Video: los pasos de la válvula (M6×1) y de los tornillos (M4×0.7) son asumidos, sin
  referencia; la rosca de la válvula no está modelada (vástago liso), así que su recorrido
  hasta liberar sale de la geometría del vástago, no de una rosca que lint pueda probar.
- `out/` es intermedio, se regenera con `./build.sh` (lo pesado está en `.gitignore`).
