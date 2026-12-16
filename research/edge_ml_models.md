# Modelos de aprendizaje automático que corren en local para los skills de assets 3D

Informe de investigación, 15 de diciembre de 2026.

**Alcance.** Los 11 skills de [`.claude/skills/`](../.claude/skills/) y los scripts que tienen al lado, paso por paso: fotos de referencia, modelado, materiales PBR, cámara resuelta contra una foto, iluminación de la foto, comparación foto–render (máscaras, cuadrantes, dirección de líneas, dibujo sobre las dos imágenes, profundidad, revisión adversarial), rigging, render, dirección de vídeo y verificación de renders. Las herramientas propias (Sculta, Jolteon, Hullyeah, Clipen, BoneDry) no se tocan; el informe dice dónde un modelo podría hacer o ayudar en un paso.

**"Edge"** aquí significa en local, sin API en la nube: un portátil Apple M4 Pro con 24 GB de memoria unificada (PyTorch/MPS, Core ML, MLX, llama.cpp) o CPU Linux en contenedor (PyTorch CPU, ONNX Runtime).

**Mediciones propias.** Además de la literatura, medí en este repositorio, con los pares foto–render alineados del Super Étendard (`super_etendard/out/match/aligned/`), cuatro cosas: modelos de profundidad, el denoiser OIDN frente al À-Trous de Jolteon, máscaras de foto con SAM 2.1 (objeto entero y por pieza) y matching denso foto↔render. Los scripts están en el [Anexo A](#anexo-a-scripts-de-medida). No descargué pesos de más de ~500 MB.

---

## Resumen: los 5 cambios con más ganancia por menos esfuerzo

1. **Denoiser OIDN (Intel Open Image Denoise, Apache-2.0) en lugar del À-Trous de Jolteon.** Skills [`rendering-with-jolteon`](../.claude/skills/rendering-with-jolteon/SKILL.md) y [`rendering-animations-with-jolteon`](../.claude/skills/rendering-animations-with-jolteon/SKILL.md). Hay dos maneras: un script nuevo de post-proceso (por ejemplo `rendering-with-jolteon/scripts/oidn_denoise.py`, que lea el EXR de un render hecho con `denoise="off"`), o una opción `denoise="oidn"` en Jolteon a través del crate [`oidn`](https://crates.io/crates/oidn). Lo medí en la vista *parked* contra una referencia de 2048 spp ([§2.2](#22-denoiser-oidn-frente-al-à-trous-de-jolteon)). OIDN a 16 spp da 42,0 dB de PSNR tonemapeado. El À-Trous da 36,8 dB a 16 spp y 40,5 dB a 256 spp. OIDN tarda 0,35 s por imagen en CPU. Con FLIP la ventaja es menor, pero sigue a favor de OIDN: error en el objeto de 0,0248 frente a 0,0364 del À-Trous y 0,0315 del render sin filtrar. El À-Trous queda *peor que no filtrar* con las dos métricas a 64 y 256 spp. Esfuerzo: bajo ([`pyoidn`](https://github.com/Hyiker/pyoidn) tiene ruedas para macOS arm64 y Linux). Hay que validarlo por escena (punto 5), y cambia lo que mide NOISE_OK. La propia investigación de Jolteon ya prevé un *hook* externo a OIDN (`research/03_denoising_color_postfx.md` en el repo [wrong-nebula/jolteon](https://github.com/wrong-nebula/jolteon), copia local en `/root/src/jolteon`).
2. **Quitar el modelo no comercial que `depth_estimate.py` usa por defecto.** Skill [`matching-reference-photos`](../.claude/skills/matching-reference-photos/SKILL.md), [`scripts/depth_estimate.py`](../.claude/skills/matching-reference-photos/scripts/depth_estimate.py), en la línea `MODEL = os.environ.get("DEPTH_MODEL", "depth-anything/Depth-Anything-V2-Large-hf")`. Ese modelo es [CC-BY-NC-4.0](https://huggingface.co/depth-anything/Depth-Anything-V2-Large-hf). El sustituto directo, con la misma pipeline de `transformers`, es [`depth-anything/Depth-Anything-V2-Small-hf`](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf): Apache-2.0, 24,8 M parámetros, 99 MB. Tiene un coste medido ([§2.1](#21-profundidad-monocular-error-del-estimador-sobre-4-vistas-alineadas)). En 4 vistas, Small da 4,6 % de error de profundidad y 25° de error de normales; Base (NC) da 4,1 % y 16,8°. Es decir, las normales empeoran. Por eso, en el mismo cambio hay que evaluar [`depth-anything/DA3MONO-LARGE`](https://huggingface.co/depth-anything/DA3MONO-LARGE) en el Mac, con el banco del Anexo A. Es Apache-2.0, tiene 334 M parámetros y pesa 1,34 GB. Su artículo lo pone por encima de DA-V2-L en los 5 benchmarks estándar; por ejemplo, δ1 en ETH3D es 98,8 frente a 86,5 ([Depth Anything 3, Tab. 10](https://arxiv.org/abs/2511.10647)). Esfuerzo: cambiar una línea ahora. Cargar DA3 lleva, según mi estimación, unas 30 líneas, porque no está en `transformers` 5.27.
3. **Máscara de la foto con SAM 2.1 (Apache-2.0) en vez de un umbral.** Skill `matching-reference-photos`, §4, paso 3. El skill avisa: "A threshold mask of the photo fails where light paint meets a light sky". La propuesta es un script nuevo, `scripts/photo_mask.py`, que use como prompt la caja de la silueta del render alineado, y que la comprobación de contorno y `quadrants.py`/`depth_compare.py` puedan leer. Medido ([§2.3](#23-máscaras-de-la-foto-sam-21-y-edgetam-frente-a-un-umbral)): IoU con la silueta del render de 0,745 frente a 0,224 de Otsu en *landing*, y de 0,826 frente a 0,403 en *parked*. Tarda 8–11 s por imagen con [SAM 2.1-tiny](https://huggingface.co/facebook/sam2.1-hiera-tiny) (39 M) en esta CPU cargada. Hay versión Core ML oficial ([apple/coreml-sam2.1-tiny](https://huggingface.co/apple/coreml-sam2.1-tiny)).
4. **Máscaras por pieza: SAM 2.1 con prompts sacados del Cryptomatte del render.** Mismo skill, §4e, métodos 2 ("part crops") y 3 ("quadrants"). Es un script `scripts/part_masks.py` junto a `depth_compare.py`, que reutiliza `read_exr`. Produce una tabla por pieza (IoU, y desplazamiento del centroide en % del tamaño del objeto) que dice por dónde empezar a mirar. Medido ([§2.4](#24-máscaras-por-pieza-con-prompts-del-cryptomatte)): funciona en piezas sueltas. El depósito de *parked* da IoU 0,94 y un desplazamiento de 0,18 %. En *ara* señaló el depósito: IoU 0,22 y un desplazamiento de 2,7 %, con un error de cámara de 0,53 %. Lo comprobé a ojo: el depósito y el pilón del render quedan más bajos que en la foto. Falla en superficies continuas o separadas por pintura: el ala da IoU 0,12–0,29, y la deriva 0,63–0,73 porque SAM sigue el borde del timón pintado. Esfuerzo: bajo, con el mismo modelo que el punto 3.
5. **FLIP (NVIDIA, BSD-3) para validar el denoiser y comparar versiones.** Skills [`verifying-renders-before-delivery`](../.claude/skills/verifying-renders-before-delivery/SKILL.md) (comparar con la versión anterior) y `rendering-animations-with-jolteon` (prueba de grano con dos semillas). Sería un script nuevo, `verifying-renders-before-delivery/scripts/flip_diff.py` (ese skill no tiene carpeta `scripts/` todavía), que reutilizarían la prueba de grano y la validación del punto 1. Se instala con `pip install flip-evaluator` ([PyPI](https://pypi.org/project/flip-evaluator/), con ruedas para macOS arm64) y no lleva pesos. Da un mapa de error perceptual y un número. Con él se valida el punto 1 en cada escena contra un render de referencia a muchas spp. En mi medición, FLIP corrigió a la baja la ganancia que daba el PSNR: a 256 spp, OIDN y el render sin filtrar quedan empatados (0,0115 frente a 0,0117). FLIP no es un modelo aprendido. LPIPS y DreamSim sí lo son, y responden a otra pregunta, la semejanza de contenido ([§3.6.8](#368-métricas-perceptuales)).

Lo que **no** entra en la lista, y por qué:
- El matching denso foto↔render y el flujo óptico, como vienen, fallan en nuestros pares (§2.5).
- Los VLM locales como revisor adversarial: en los benchmarks de diferencias quedan muy por debajo de un revisor fuerte (§3.6.7).
- La calibración monocular de focal: nuestras fotos son teleobjetivo, con un FOV vertical de 2–7,5°, fuera del rango de entrenamiento de 20–105° de GeoCalib y AnyCalib (§3.4).
- El image-to-3D: sirve solo para comparar, y casi todo exige CUDA o tiene licencias problemáticas (§3.2).

---

## 0. Cómo leer este informe

- **Columna "¿Edge?".** "Sí (Mac y CPU)" quiere decir que corre en PyTorch CPU, MPS, Core ML u ONNX con menos de ~8 GB, en segundos por imagen. "Sí (Mac)" quiere decir que cabe en el M4 Pro de 24 GB (MPS, MLX o Core ML), pero en la CPU Linux tarda minutos o no cabe. "Lento" quiere decir que corre en local pero tarda minutos por imagen. "No" quiere decir que exige CUDA/NVIDIA o más de 24 GB.
- **Licencias.** "Permisiva" agrupa Apache-2.0, MIT, BSD, CC-BY y CC0. "Con condiciones" quiere decir que el uso comercial está permitido con obligaciones: restricciones de uso, registro, tope de facturación, territorio o usos militares. "NC" quiere decir no comercial o solo investigación. Se da la licencia de **los pesos** cuando difiere de la del código.
- **Velocidades.** Las mías se midieron en un contenedor de 4 núcleos que compartía la CPU con otros procesos (carga media de 13 a 19). Son cotas superiores. Las de Apple silicon salen de fichas de modelo o benchmarks públicos, y se citan.
- **Benchmarks.** Cuando hay un número medido (artículo, ficha o banco propio) se da con su fuente. Lo que no está medido se marca como *sin medir*. No encontré tablas vigentes de Papers with Code para estas tareas, así que los números de NYU, KITTI, DIODE, ETH3D, Sintel e Hypersim salen de las tablas de los propios artículos, que son las que se citan.

---

## 1. Alertas de licencia (leer antes de adoptar nada)

1. **El modelo de profundidad por defecto es no comercial.** `depth_estimate.py` usa Depth-Anything-V2-Large ([CC-BY-NC-4.0](https://huggingface.co/depth-anything/Depth-Anything-V2-Large-hf)). Base también es NC ([ficha](https://huggingface.co/depth-anything/Depth-Anything-V2-Base-hf)). Solo Small es Apache-2.0 ([ficha](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf)). El código de DA-V2 es Apache-2.0 ([repo](https://github.com/DepthAnything/Depth-Anything-V2)), pero la licencia que cuenta es la de los pesos.
2. **Cláusulas militares de Meta.** Este repositorio tiene proyectos militares (`super_etendard/`, un avión de combate, y `exocet`, un misil). Tres licencias de Meta prohíben "military or warfare purposes", ITAR y armas:
   - la [SAM License](https://github.com/facebookresearch/sam3/blob/main/LICENSE), que cubre SAM 3 y [SAM 3D Objects](https://github.com/facebookresearch/sam-3d-objects/blob/main/LICENSE);
   - la [DINOv3 License](https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md), que hereda RoMa v2 porque usa DINOv3 como backbone ([RoMa v2](https://arxiv.org/abs/2511.15706));
   - la [VGGT License](https://github.com/facebookresearch/vggt/blob/main/LICENSE.txt), con su política de uso aceptable.

   **No usarlas en esos proyectos**, aunque permitan otros usos comerciales. SAM 2 y SAM 2.1 son Apache-2.0 y no tienen esa cláusula ([LICENSE](https://github.com/facebookresearch/sam2/blob/main/LICENSE)). DINOv2 también es Apache-2.0 ([LICENSE](https://github.com/facebookresearch/dinov2/blob/main/LICENSE)).

   **Corrección (15/12/2026):** estos proyectos son para un videojuego, y modelar un avión militar para un juego no es un uso militar; estas licencias no quedan excluidas por esa cláusula. La regla es solo que el valor por defecto permita el uso comercial; la cláusula se sigue anotando en el docstring de cada script para proyectos que no sean juegos.
3. **ZJU3DV "Project Registration License" (PRL v1.0).** Cubre [MatchAnything](https://github.com/zju3dv/MatchAnything/blob/main/LICENSE), [EfficientLoFTR](https://github.com/zju3dv/EfficientLoFTR/blob/main/LICENSE) e InfiniDepth. Es gratis incluso para uso comercial, pero un proyecto de empresa debe registrarse *antes* de usarlo. Las copias en HF ([zju-community/matchanything_eloftr](https://huggingface.co/zju-community/matchanything_eloftr)) están etiquetadas como Apache-2.0. Ante la duda, se registra.
4. **Etiquetas de HF que no cuadran con su origen.**
   - [Distill-Any-Depth-Large-hf](https://huggingface.co/xingyang1/Distill-Any-Depth-Large-hf) lleva la etiqueta MIT, pero el artículo dice que el alumno se inicializa con los pesos de DA-V2-Large, que son NC ([arXiv 2502.19204](https://arxiv.org/abs/2502.19204)). Tratarlo como NC. La versión Small parte de DA-V2-Small (Apache), pero se entrena con etiquetas de un profesor NC: el riesgo es bajo o moderado.
   - MoGe-1 ([Ruicheng/moge-vitl](https://huggingface.co/Ruicheng/moge-vitl)) está etiquetado MIT, pero el README actual del repo dice "Model Weights: CC BY-NC-SA 4.0" ([microsoft/MoGe](https://github.com/microsoft/MoGe)). MoGe-2 y MoGe-3 son CC BY-NC-SA.
5. **OpenRAIL++-M.** Cubre Marigold v1-1 (depth, normals, IID) y SDXL, que usa DiffusionLight. Permite el uso comercial, pero obliga a propagar las restricciones de uso del Anexo A (diagnóstico médico, decisiones legales automáticas, etc.) ([texto](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/LICENSE.md)). No tiene cláusula militar.
6. **Stability AI Community License** (SF3D, SPAR3D). Es gratis solo por debajo de 1 M USD de facturación anual, y el uso comercial exige registrarse ([LICENSE](https://github.com/Stability-AI/stable-fast-3d/blob/main/LICENSE.md)).
7. **Tencent Hunyuan3D 2.0 y 2.1.** La licencia "does not apply in the European Union, United Kingdom and South Korea" ([LICENSE](https://github.com/Tencent-Hunyuan/Hunyuan3D-2/blob/main/LICENSE)).
8. **Licencias de investigación (NC):**
   - Depth Pro y Depth Pro 2 ([apple/ml-depth-pro](https://github.com/apple/ml-depth-pro/blob/main/LICENSE));
   - UniDepth ([CC BY-NC](https://github.com/lpiccinelli-eth/UniDepth/blob/main/LICENSE));
   - DSINE ([licencia Imperial](https://github.com/baegwangbin/DSINE/blob/main/LICENSE));
   - RGB↔X ([Adobe Research](https://github.com/zheng95z/rgbx/blob/main/LICENSE));
   - PerspectiveFields ([Adobe Research](https://github.com/jinlinyi/PerspectiveFields/blob/main/LICENSE));
   - Careaga & Aksoy ([solo académico](https://github.com/compphoto/Intrinsic/blob/main/LICENSE));
   - MASt3R y DUSt3R ([CC BY-NC-SA](https://github.com/naver/mast3r/blob/main/LICENSE));
   - CoTracker ([CC BY-NC](https://github.com/facebookresearch/co-tracker/blob/main/LICENSE.md));
   - FoundationPose ([NVIDIA](https://github.com/NVlabs/FoundationPose/blob/main/LICENSE));
   - PiDiNet ([solo investigación](https://github.com/hellozhuo/pidinet/blob/master/LICENSE));
   - SSIS ([AdelaiDet, NC](https://github.com/stevewongv/SSIS/blob/main/LICENSE));
   - SuperPoint, incluidos su archivo de inferencia en LightGlue ([README de LightGlue](https://github.com/cvg/LightGlue#license)) y SuperGlue ([LICENSE](https://github.com/magicleap/SuperGluePretrainedNetwork/blob/master/LICENSE)).
9. **Bibliotecas NC aunque la métrica sea libre.** `pyiqa`/IQA-PyTorch es [PolyForm Noncommercial](https://github.com/chaofengc/IQA-PyTorch/blob/main/LICENSE). Hay que usar los paquetes originales de cada métrica.

---

## 2. Mediciones propias en este repositorio

Todas usan los cuatro pares alineados del Super Étendard (`super_etendard/out/match/aligned/{ara,parked,underside,landing}`). El error de cámara de esos pares es de 0,22–0,72 % de la longitud del avión, según `DIFFS.md`. Los renders son grises lisos, sin marcas y con luz de estudio. Las fotos tienen pintura, marcas y luz real. Los scripts están en el [Anexo A](#anexo-a-scripts-de-medida).

### 2.1 Profundidad monocular: error del estimador sobre 4 vistas alineadas

**Protocolo.** Cada modelo estima la profundidad del **render** (`*_render.png`), donde la Z verdadera se conoce por el EXR de Jolteon. Así se mide el error del estimador, no la diferencia foto–render. Se ajusta en profundidad inversa con el `fit_to` de [`depth_compare.py`](../.claude/skills/matching-reference-photos/scripts/depth_compare.py). El **error de profundidad** es la mediana de |Z ajustada − Z| dividida por el rango p1–p99 de Z del objeto, en %. El **error de normales** es la mediana del ángulo entre normales calculadas de las dos profundidades, con un *box blur* de 4 px y la máscara erosionada 6 px. La resolución es la nativa del par (800–1600 px de ancho). El protocolo no es el mismo que el de la tabla del docstring de `depth_estimate.py` (5 renders y otro encuadre), así que las cifras absolutas no se comparan con las de esa tabla; el orden entre modelos sí.

| Modelo | Licencia | ara | parked | underside | landing | **Media** | s/imagen (CPU cargada) |
|---|---|---|---|---|---|---|---|
| [DA-V2-Small-hf](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf) (24,8 M) | Apache-2.0 | 3,57 % / 20,6° | 3,20 % / 18,8° | 6,49 % / 39,2° | 5,21 % / 21,7° | **4,62 % / 25,1°** | ~12 |
| [Distill-Any-Depth-Small-hf](https://huggingface.co/xingyang1/Distill-Any-Depth-Small-hf) (24,8 M) | MIT (ver §1.4) | 4,24 / 23,9 | 3,54 / 21,7 | 5,60 / 34,5 | 4,54 / 20,6 | **4,48 % / 25,2°** | ~11 |
| [Depth Anything v1 Small](https://huggingface.co/LiheYoung/depth-anything-small-hf) | Apache-2.0 | 3,96 / 20,9 | 4,27 / 25,5 | 12,95 / 48,9 | 5,49 / 23,3 | **6,67 % / 29,6°** | ~12 |
| [DA-V2-Base-hf](https://huggingface.co/depth-anything/Depth-Anything-V2-Base-hf) (97,5 M) | **CC-BY-NC-4.0** | 2,73 / 16,0 | 3,72 / 16,3 | 4,91 / 19,0 | 5,16 / 16,0 | **4,13 % / 16,8°** | ~128 |
| DA-V2-Large-hf (335 M, valor por defecto actual) | **CC-BY-NC-4.0** | — | — | — | — | *no terminó aquí*: lo paré a los 45 min sin haber acabado la primera vista, con la CPU compartida. El docstring da 1,8 % / 11° con su protocolo | — |

**Lectura.**
- Entre los modelos permisivos pequeños no hay ganador claro. Distill-Any-Depth-Small gana en profundidad en 2 de 4 vistas y empata en normales.
- Base y Large (NC) bajan el error de normales de ~25° a ~17° o menos. En la comparación de forma (§4d) eso es lo que cuenta, porque las normales son las que muestran curvatura.
- La vista *underside* es la más difícil para todos: vista desde abajo, a contraluz.
- Sustituto comercial con calidad de Base o Large: no hay ninguno medido aquí. El candidato es DA3MONO-LARGE (Apache-2.0, 1,34 GB), demasiado grande para descargarlo en esta sesión (§3.6.4).

### 2.2 Denoiser: OIDN frente al À-Trous de Jolteon

**Protocolo.**
- **Escena.** La vista *parked* (`pm_aligned_parked`) a 400×267, con `engine="pt"`.
- **Referencia.** 2048 spp con `denoise="off"`; tardó 302 s.
- **Renders comparados.** 16, 64 y 256 spp, cada uno con `denoise="off"` y con `denoise="atrous"`. OIDN 2.5 se aplicó con [`pyoidn`](https://github.com/Hyiker/pyoidn) (`hdr=True`, `quality="high"`) sobre el RGB lineal del EXR sin filtrar.
- **Métricas.** Se calculan en la máscara del objeto (A > 0,5):
  - relMSE = media de d²/(ref² + 0,01);
  - PSNR sobre x/(1+x)^(1/2,2);
  - FLIP LDR ([NVlabs/flip](https://github.com/NVlabs/flip)) sobre esa misma curva.

| spp | Sin filtrar (PSNR / FLIP) | À-Trous de Jolteon | OIDN (solo color) | OIDN + albedo AOV | Tiempo OIDN |
|---|---|---|---|---|---|
| 16 | 34,13 dB / 0,0315 | 36,81 dB / 0,0364 | **42,02 dB / 0,0248** | 40,63 dB | 0,35 s |
| 64 | 40,94 dB / 0,0187 | 39,65 dB / 0,0328 | **45,97 dB / 0,0167** | 43,67 dB | 0,35 s |
| 256 | 46,69 dB / 0,0117 | 40,52 dB / 0,0317 | **49,42 dB / 0,0115** | 46,53 dB | 0,36 s |

relMSE, en el mismo orden (sin filtrar / À-Trous / OIDN): 0,00605 / 0,00312 / 0,00104 a 16 spp, 0,00130 / 0,00145 / 0,00042 a 64 spp y 0,00034 / 0,00103 / 0,00019 a 256 spp.

**Lectura.**
- **En PSNR**, OIDN a 16 spp supera al À-Trous a 256 spp (42,0 frente a 40,5 dB) y al render sin filtrar a 64 spp.
- **En FLIP**, que es más sensible a las manchas y a la pérdida de detalle, la ganancia es menor. OIDN reduce el error del objeto un 21 % a 16 spp y queda empatado con el render sin filtrar a 256 spp.
- **El À-Trous** queda peor que no filtrar en FLIP a todas las spp, y en PSNR a 64 y 256 spp. A la vista: puntos oscuros en el labio de la toma de aire y manchas.
- **El AOV de albedo de Jolteon empeora a OIDN.** Hipótesis: es el albedo del primer impacto, con aliasing, y en el vidrio no es lo que OIDN espera. Hay que probar con el albedo prefiltrado o sin él.
- **OIDN también toca un poco el fondo liso.** Su FLIP de fondo es 0,0056, frente a 0,0002 sin filtrar. Esto importa si se compone sobre otra imagen.
- **Límites.** Es una sola escena, una vista y una resolución, y la referencia tiene una varianza de ~1/8 de la de 256 spp.

**Contexto.**
- Jolteon ya trae en el backend Metal una reconstrucción neuronal, MetalRR: 7.080 B de pesos KPCN más SHaRC. Según su README mejora entre 4,5 y 6,5 dB sobre el render sin filtrar a 2–8 spp, a 512² ([README](https://github.com/wrong-nebula/jolteon#metalrr-ray-reconstruction-7080-b); código en `crates/jolteon-gpu/src/lib.rs`). En la CPU sigue el À-Trous, que el CLI describe como "Zero-ML À-Trous denoiser (default: atrous)".
- No pude comparar OIDN con MetalRR: no hay Mac en esta sesión.
- `pyoidn` expone `OIDN_DEVICE_TYPE_METAL`, y OIDN 2 soporta GPU de Apple silicon ([openimagedenoise.org](https://www.openimagedenoise.org/)).

### 2.3 Máscaras de la foto: SAM 2.1 y EdgeTAM frente a un umbral

**Protocolo.**
- El prompt es la caja de la silueta del render alineado, ampliada un 2 %.
- Se mide el IoU y el F1 de borde a 3 px (BF1) contra la silueta del render. Como el error de cámara es pequeño, la silueta del render sirve como verdad aproximada; parte de la diferencia restante es forma real.
- El umbral es Otsu, con la mejor polaridad dentro de la caja.

| Vista | Otsu (IoU / BF1) | [SAM 2.1-tiny](https://huggingface.co/facebook/sam2.1-hiera-tiny) | [EdgeTAM](https://huggingface.co/yonigozlan/EdgeTAM-hf) |
|---|---|---|---|
| ara (en vuelo, cielo claro) | 0,544 / 0,241 | **0,602 / 0,267** (8,3 s) | 0,343 / 0,086 (10,8 s) |
| parked (en tierra, fondo con ruido) | 0,403 / 0,194 | **0,826 / 0,360** (8,7 s) | 0,826 / 0,287 (4,1 s) |
| underside | 0,763 / 0,215 | 0,816 / 0,211 | **0,821 / 0,218** |
| landing | 0,224 / 0,167 | **0,745 / 0,221** (10,5 s) | 0,740 / 0,196 (5,4 s) |

**Lectura.**
- Revisé las máscaras sobre la foto. SAM 2.1-tiny sigue bien el avión en *ara*, *parked* y *landing*: alas, cola, depósitos, tren y gancho. Deja pequeños huecos junto a la deriva y la cabina.
- Gran parte del IoU < 1 es diferencia foto–render, no fallo de SAM.
- En *parked*, SAM incluye la zona oscura del tren.
- EdgeTAM está pensado para vídeo en el móvil y falla en *ara*.

### 2.4 Máscaras por pieza con prompts del Cryptomatte

**Protocolo.**
- Para cada pieza visible de al menos 800 px en el render, el prompt de SAM 2.1-tiny es su caja (+3 px) más un punto positivo en su interior: el máximo de la transformada de distancia.
- Las cajas de todas las piezas se pasan en una sola llamada: 9–11 s por vista.
- Se mide el IoU contra la máscara Cryptomatte de esa pieza, y el desplazamiento del centroide en % del tamaño del objeto en pantalla.

| Pieza | parked | landing | ara |
|---|---|---|---|
| tank_L (depósito) | **0,94 / 0,18 %** | 0,71 / 0,59 % | **0,22 / 2,69 %** |
| fin (deriva) | 0,73 / 1,31 % | 0,69 / 0,85 % | 0,63 / 2,44 % |
| radome | 0,60 / 1,37 % | 0,65 / 0,92 % | 0,57 / 1,17 % |
| canopy_glass | 0,48 / 3,02 % | 0,35 / 2,54 % | 0,51 / 0,88 % |
| tyre_main (rueda) | 0,67 / 0,56 % | 0,40 / 1,25 % | — |
| tailplane (estabilizador) | 0,22 / 1,16 % | 0,09 / 2,21 % | 0,15 / 1,54 % |
| wing_in (ala) | 0,12 / 1,68 % | 0,13–0,29 / 4,0–4,5 % | 0,26 / 2,78 % |

**Lectura (revisada a ojo con zooms).**
- **Sirve para piezas sueltas y con borde propio**, como depósitos, ruedas y radomo. En *ara*, el depósito y el pilón del render quedan claramente más bajos que en la foto, mientras que en *parked* el mismo depósito casa (IoU 0,94). La causa no es segura: puede ser la actitud o el roll de la cámara de *ara*, o una diferencia de configuración. Es una fila para `DIFFS.md`.
- **No sirve para superficies continuas.** SAM no separa el ala del fuselaje: su máscara del ala tiene 17.225 px frente a 2.995 del render.
- **Tampoco sirve donde la pintura parte una pieza.** En *ara* la máscara de la deriva se para en el timón azul celeste, y la del vidrio de la cabina se lleva el marco.
- **Uso correcto.** Hay que filtrar por la puntuación de SAM y por el tipo de pieza, y leer la tabla como una lista de sitios a mirar, no como veredicto.

### 2.5 Matching denso foto↔render (resultado negativo)

- **[MatchAnything-ELoFTR](https://huggingface.co/zju-community/matchanything_eloftr)** (16 M, en `transformers`): con el umbral en 0,2 da 155–445 correspondencias en el objeto, pero solo el 4–36 % queda a menos de 20 px del lugar esperado. Con 0,5 quedan entre 9 y 51 correspondencias. La pose refinada con ellas (PnP sobre la Z verdadera, lente fija) gira 7–22°, que es basura frente a una cámara que ya está al 0,2–0,7 %. Tarda 28–37 s por par en CPU.
- **[RAFT-large de torchvision](https://pytorch.org/vision/stable/models/raft.html)** (BSD-3, 20 MB): la consistencia ida/vuelta (< 1 px) se cumple solo en el 0,4–4 % de los píxeles del objeto. Tarda 60–83 s por par.
- **Causa probable: la brecha de dominio.** El render es gris liso con luz de estudio y la foto tiene pintura, marcas y otra luz. Antes de volver a probar hay que cerrar esa brecha (§3.6.3).

---

## 3. Paso por paso

Columnas de cada tabla:

- **Modelo**
- **Tamaño**: parámetros o peso en disco.
- **Velocidad**: en Apple silicon o CPU, si está publicada.
- **Benchmark (fuente)**
- **Licencia**: la de los pesos.
- **¿Edge?**
- **Qué reemplaza o añade** en ese paso.

### 3.1 Fotos de referencia

Skill [`matching-reference-photos`](../.claude/skills/matching-reference-photos/SKILL.md), §1–3:

- reunir al menos 8 fotos con la API de Wikimedia;
- escribir `FEATURES.md` con las piezas críticas;
- emparejar cada vista del barrido a 480 px con la foto más parecida.

Hoy no usa ningún modelo. Un modelo podría ayudar a quitar duplicados, a etiquetar el punto de vista, a recortar el objeto y a leer las marcas.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| [DINOv2 ViT-S/14, ViT-B/14](https://github.com/facebookresearch/dinov2) | 22 M / 87 M | *sin medir* (un ViT-S corre en CPU en < 1 s) | recuperación de instancias en el [artículo](https://arxiv.org/abs/2304.07193) | Apache-2.0 | Sí (Mac y CPU) | Embeddings para quitar fotos casi duplicadas y agrupar por punto de vista |
| [SigLIP 2](https://huggingface.co/google/siglip2-base-patch16-224) base / so400m | 375 M / 1,14 B | *sin medir* | recuperación imagen–texto en el [artículo](https://arxiv.org/abs/2502.14786) | Apache-2.0 | Sí (Mac y CPU) | Ordenar fotos por un texto, p. ej. "underside view of a Super Étendard with landing gear down" |
| [Orient Anything](https://github.com/SpatialVision/Orient-Anything) ViT-S/B/L | ViT-S a ViT-L | *sin medir* | orientación real en 8 direcciones: 63,4 / 70,2 / 72,4 % (GPT-4o: 45,8 %); avión: ~70 % ([arXiv 2412.18605](https://arxiv.org/abs/2412.18605)) | CC-BY-4.0 | Sí (Mac y CPU) | Etiqueta de acimut y elevación aproximada (sectores de 45°) para cubrir las vistas del barrido |
| [Grounding DINO](https://huggingface.co/IDEA-Research/grounding-dino-tiny) tiny / base | 172 M / 233 M | *sin medir* | COCO zero-shot en el [artículo](https://arxiv.org/abs/2303.05499) | Apache-2.0 | Sí (Mac y CPU) | Caja del objeto desde un texto: recortar y descartar fotos donde sale pequeño o tapado |
| [OWLv2](https://huggingface.co/google/owlv2-base-patch16-ensemble) base | 155 M | *sin medir* | LVIS en el [artículo](https://arxiv.org/abs/2306.09683) | Apache-2.0 | Sí (Mac y CPU) | Igual que el anterior |
| [Florence-2](https://huggingface.co/microsoft/Florence-2-base) base / large | 232 M / 777 M | *sin medir* | en el [artículo](https://arxiv.org/abs/2311.06242) | MIT | Sí (Mac y CPU) | Detección, OCR y descripción en un solo modelo |
| [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) | modelos ligeros "mobile" (ver repo) | *sin medir* | — | Apache-2.0 | Sí (Mac y CPU) | Leer matrículas, números y textos de las marcas (p. ej. "3-A-209") para las calcomanías |
| [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN), [Swin2SR](https://huggingface.co/caidas/swin2SR-classical-sr-x2-64) | 17 M / 12 M | segundos | — | BSD-3 / Apache-2.0 | Sí | **Solo para mirar**: inventan detalle, así que no sirven para medir |

**Recomendación (por orden).**
1. **DINOv2-S para quitar duplicados y agrupar.** Tiene licencia limpia, es pequeño y no cambia el método: una similitud coseno > 0,9 marca casi duplicados, y los grupos ayudan a elegir 8 vistas distintas.
2. **Orient Anything ViT-L para pre-etiquetar el acimut y la elevación** al emparejar con el barrido (§3). Es grueso, sectores de 45° con un 70 % de aciertos en aviones: sirve para ordenar las fotos, no para la cámara.
3. **OCR de las marcas** para listar las calcomanías que el render necesita. §4d ya dice que la pintura y las letras aparecen como relieve en la profundidad, y que el render necesita las mismas marcas.
4. La detección (Grounding DINO u OWLv2) solo merece la pena con fotos abarrotadas.
5. Nunca un *upscaler* para medir.

### 3.2 Modelado: image-to-3D y priors foto→forma (solo para comparar)

Skills [`modeling-with-sculta`](../.claude/skills/modeling-with-sculta/SKILL.md), [`modeling-realistic-construction`](../.claude/skills/modeling-realistic-construction/SKILL.md) y [`building-aaa-3d-assets`](../.claude/skills/building-aaa-3d-assets/SKILL.md). El modelo se escribe en código Sculta. Un modelo image-to-3D solo serviría como prior para comparar proporciones, nunca como el asset. No da medidas, su topología no es de construcción y la mayoría tiene licencias o requisitos de hardware problemáticos.

| Modelo | Tamaño | Velocidad / requisitos | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| [TRELLIS](https://github.com/microsoft/TRELLIS) | — | "Linux", NVIDIA ≥ 16 GB, CUDA | SA-3DAO F1@0,01: 0,1475 ([SAM 3D](https://arxiv.org/abs/2511.16624)) | MIT | **No** | Malla y textura desde una foto |
| [TRELLIS.2](https://github.com/microsoft/TRELLIS.2) | — | NVIDIA ≥ 24 GB (A100/H100), CUDA 12.4 | — | MIT | **No** | Lo mismo, con atributos PBR |
| [Hunyuan3D 2.0](https://github.com/Tencent-Hunyuan/Hunyuan3D-2) | — | macOS, Windows y Linux; 6 GB de VRAM para forma, 16 GB con textura | — | Tencent Community (**no aplica en UE, Reino Unido ni Corea del Sur**) | Sí (Mac), solo la forma | Prior de forma |
| [Hunyuan3D 2.1](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1) | — | 10 GB forma, 21 GB textura, 29 GB todo | SA-3DAO F1@0,01: 0,1399 | Tencent Community (igual) | Sí (Mac), solo la forma | Prior de forma con PBR |
| [SF3D](https://github.com/Stability-AI/stable-fast-3d) | 1,0 B | "CUDA or MPS"; MPS experimental; en CPU si hay < 32 GB de memoria unificada | — | Stability Community (< 1 M USD) | Lento (CPU en 24 GB) | Malla rápida con UV |
| [SPAR3D](https://github.com/Stability-AI/stable-point-aware-3d) | 2,0 B | MPS experimental (macOS 15.2+); 10,5 GB, ~7 GB en modo de poca VRAM | — | Stability Community | Sí (Mac), experimental | Malla con nube de puntos editable |
| [TripoSR](https://github.com/VAST-AI-Research/TripoSR) | — | ~6 GB de VRAM; CPU con `torchmcubes` | — | MIT | Sí (Mac y CPU), lento | El prior con licencia más limpia, y el de peor calidad |
| [TripoSG](https://github.com/VAST-AI-Research/TripoSG) | 1,44 B | GPU CUDA ≥ 8 GB | SA-3DAO F1@0,01: 0,1533 | MIT | **No** (CUDA) | — |
| [SAM 3D Objects](https://github.com/facebookresearch/sam-3d-objects) | — | GPU | SA-3DAO F1@0,01: **0,2344** ([arXiv 2511.16624](https://arxiv.org/abs/2511.16624)) | SAM License (**cláusula militar**) | No | Prohibido en `super_etendard` y `exocet` |
| [StarVector-1b](https://huggingface.co/starvector/starvector-1b-im2svg) | 1,43 B | *sin medir* | en el [artículo](https://arxiv.org/abs/2312.11556) | Apache-2.0 | Sí (Mac) | SVG de insignias y marcas a partir de un recorte, para calcomanías |
| [cad-recode](https://huggingface.co/filapro/cad-recode) | 1,54 B | — | — | **NC** | — | Código CAD desde nube de puntos (no apto) |

**Recomendación (por orden).**
1. **No adoptar ninguno como paso obligatorio.** El skill ya compara contra fotos reales con cámara resuelta, que es mejor evidencia que un prior generado.
2. Si se quiere un prior de proporciones para el barrido inicial, la opción es **Hunyuan3D 2.0 (solo forma)**, que soporta macOS. Antes hay que confirmar que el usuario no está en la UE, el Reino Unido ni Corea del Sur. Si lo está, queda **TripoSR** (MIT), que es más pobre.
3. **StarVector** solo si hace falta vectorizar insignias complejas. Un trazado clásico, como potrace, suele bastar.

### 3.3 Materiales PBR y estimación de BRDF desde fotos

Skill [`building-pbr-material-libraries`](../.claude/skills/building-pbr-material-libraries/SKILL.md). Las reglas clave son: "values come from physics, not from examples", `metallic` exactamente 0 o 1, una tabla de F0 y la rugosidad según el nombre del acabado. Desde el commit `6ee263b`, [`fit_light.py`](../.claude/skills/matching-reference-photos/scripts/fit_light.py) ya ajusta un albedo por pieza bajo la luz resuelta. Eso es, en la práctica, una estimación del color base a partir de la foto, sin ML.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| [Marigold-IID-Appearance v1-1](https://huggingface.co/prs-eth/marigold-iid-appearance-v1-1) | ~866 M (SD2) | 1–4 pasos; *sin medir en Mac* | InteriorVerse, albedo PSNR/SSIM/LPIPS 19,50 / 0,846 / 0,190 frente a 18,10 / 0,863 / 0,198 de IID-Diffusion y 13,16 / 0,774 / 0,289 de RGB↔X; material 17,63 / 0,803 / 0,286 ([arXiv 2505.09358](https://arxiv.org/abs/2505.09358), Tab. V) | OpenRAIL++ (con condiciones) | Sí (Mac) | Mapas de albedo, rugosidad y metalicidad de un recorte: comprobación cruzada de "metal o pintura" |
| [IDArb](https://github.com/lizb6626/IDArb) | UNet de SD + VAE | *sin medir* | sintético: albedo PSNR 32,79, normal cos 0,928, MSE de metalicidad 0,037 y de rugosidad 0,058, frente a 28,09 / 0,834 / 0,162 / 0,347 de RGB↔X; Stanford-ORB albedo PSNR 41,30; el artículo dice que falla en exteriores y en texto ([arXiv 2412.12083](https://arxiv.org/abs/2412.12083)) | código MIT; [pesos](https://huggingface.co/lizb6626/IDArb) **sin licencia declarada** | Sí (Mac), lento | Lo mismo, centrado en objetos y con varias vistas |
| [RGB↔X](https://github.com/zheng95z/rgbx) | SD | — | ver la fila anterior | **Adobe Research (NC)** | — | No apto |
| [Material Anything](https://github.com/3DTopia/MaterialAnything) | SD + refinador | scripts de render con varias GPU | en el [artículo](https://arxiv.org/abs/2411.15138) | MIT (código) | No práctico | Genera texturas PBR sobre una malla; choca con la regla del skill |
| Marigold V2 | — | 1,9 s y 16,9 GB a 1024² | albedo Hypersim PSNR 20,78 frente a 18,21 de Marigold-IID-Lighting ([arXiv 2609.08084](https://arxiv.org/abs/2609.08084), Tab. 11) | *no encontrada* | Sí (Mac), justo | Albedo más preciso, pero con licencia sin confirmar |

**Recomendación (por orden).**
1. **Seguir con la física.** El color base sale del ajuste por pieza de `fit_light.py`, sin ML, y el resto sale de las tablas del skill.
2. **Marigold-IID-Appearance como comprobación cruzada** en recortes de la foto, cuando una pieza no está clara: ¿metal desnudo o pintura metalizada? Se usa solo para decidir la categoría, nunca para copiar valores.
3. Descartar RGB↔X (NC) y Material Anything (texturas generadas). IDArb solo si se aclara la licencia de los pesos.

### 3.4 Cámara desde una foto y correspondencias 2D–3D

Skill `matching-reference-photos`, §4 y §4a. El proceso es:

- fijar la lente;
- resolver la cámara con puntos marcados a mano y Levenberg–Marquardt;
- comprobar con puntos reservados, espejo e inversión de profundidad (Jolteon no tiene roll);
- medir ángulos de borde con precisión subpíxel en ~20 perfiles.

Nuestras fotos son **teleobjetivo**: FOV vertical de 2,0° en *ara*, 3,9° en *underside*, 4,5° en *landing* y 7,5° en *parked*.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| [GeoCalib](https://github.com/cvg/GeoCalib) | pequeño | ~100 ms por imagen | error mediano de FOV: 3,21° en Stanford2D3D, 4,90° en TartanAir, 4,46° en MegaDepth, 3,03° en LaMAR; **entrenado con FOV vertical de 20–105°** ([arXiv 2409.06704](https://arxiv.org/abs/2409.06704)) | Apache-2.0 | Sí (Mac y CPU) | Focal, roll y pitch desde una foto |
| [AnyCalib](https://github.com/javrtg/AnyCalib) | ViT-L (DINOv2) | 25 ms en RTX 4090; 187,8 GMACs | FOV vertical: 2,55° en Stanford2D3D (GeoCalib 3,23, MoGe 4,33); **entrenado con 20–105°** ([arXiv 2503.12701](https://arxiv.org/abs/2503.12701), Tab. 2) | Apache-2.0 | Sí (Mac) | Lo mismo, y admite modelos de lente |
| MoGe-1/2 (focal desde el mapa de puntos) | ViT-L | — | FOV vertical: 1,61° en TartanAir, 2,16° en MegaDepth, 1,97° en LaMAR (Tab. 2 de AnyCalib) | MIT o CC BY-NC-SA (ambigua, §1.4) | Sí (Mac) | Focal y geometría |
| Depth Pro 2 | — | — | focal con δ25: 88,6 %, frente a 71,7 de Depth Pro, 54,2 de AnyCalib, 53,2 de DA3 y 45,5 de GeoCalib ([arXiv 2611.26603](https://arxiv.org/abs/2611.26603)) | **solo investigación** | Sí (Mac) | No apto |
| [PerspectiveFields](https://github.com/jinlinyi/PerspectiveFields) | — | — | — | **Adobe NC** | — | No apto |
| Orient Anything | ViT-L | — | ver §3.1 | CC-BY-4.0 | Sí | Orientación aproximada del objeto para inicializar el LM |
| [ALIKED](https://github.com/Shiaoming/ALIKED) + [LightGlue](https://github.com/cvg/LightGlue) | pequeño | tiempo real en GPU | MegaDepth-1500, AUC@5/10/20 de LightGlue: 61,4 / 75,0 / 84,8 (Tab. de [XFeat](https://arxiv.org/abs/2404.19174)) | BSD-3 / Apache-2.0 (no usar SuperPoint, que es NC) | Sí (Mac y CPU) | Correspondencias foto↔render para proponer puntos 2D–3D |
| [XFeat](https://github.com/verlab/accelerated_features) | ligero (CNN pequeña) | **27,1 FPS en CPU i5-1135G7** a VGA | MegaDepth-1500: 42,6 / 56,4 / 67,7 (XFeat*: 50,2 / 65,4 / 77,1, a 19,2 FPS) ([arXiv 2404.19174](https://arxiv.org/abs/2404.19174)) | Apache-2.0 | Sí (Mac y CPU) | Lo mismo, muy barato |
| [RoMa](https://github.com/Parskatt/RoMa) | DINOv2-L más decodificador (> 500 MB) | lento en CPU | MegaDepth-1500: 62,6 / 76,7 / 86,3 ([RoMa v2](https://arxiv.org/abs/2511.15706), Tab.) | MIT (DINOv2 Apache) | Sí (Mac) | Matching denso robusto |
| RoMa v2 | DINOv3 | — | 62,8 / 77,0 / 86,6 | MIT, pero el backbone tiene la **cláusula militar de DINOv3** | — | Prohibido en los proyectos militares |
| [MatchAnything-ELoFTR](https://huggingface.co/zju-community/matchanything_eloftr) | 16 M | 28–37 s por par en esta CPU; 40 ms a 640×480 en RTX 3090 ([arXiv 2501.07556](https://arxiv.org/abs/2501.07556)) | entre modalidades distintas, p. ej. mapa vectorial–visible SR@10px: 77,2 (ELoFTR) y 90,4 (RoMa) | PRL (registro) / Apache en el port de HF | Sí (Mac y CPU) | **Medido aquí: falla foto↔render (§2.5)** |
| [MegaPose](https://github.com/megapose6d/megapose6d) / [GigaPose](https://github.com/nv-nguyen/gigapose) | — | GPU | BOP (en los artículos) | Apache-2.0 / MIT | Lento | Pose 6D de un objeto conocido (CAD) en una foto: alternativa automática al LM |
| [FoundationPose](https://github.com/NVlabs/FoundationPose) | — | GPU | BOP | **NVIDIA NC** | — | No apto |

**Recomendación (por orden).**
1. **Mantener los puntos marcados a mano con LM y lente fija.** Con FOV de 2–7,5°, un error típico de 2–4° en el FOV de un calibrador monocular es un error del 30–200 % en la focal. Además, todos se entrenaron con FOV ≥ 20°. No usarlos para la focal.
2. **Si se quiere automatizar la propuesta de correspondencias**, probar ALIKED + LightGlue (licencia limpia) solo después de dos cosas: que el render lleve la luz resuelta en §4a2 y las marcas principales, y que la comparación se haga en recortes a resolución completa. El matching denso, tal como viene, falló aquí (§2.5). Las correspondencias se aceptan solo si pasan la prueba de los puntos reservados que el skill ya hace.
3. **Orient Anything** solo para una orientación inicial en fotos nuevas.
4. MegaPose o GigaPose como experimento: hacen *render-and-compare* con el CAD. Siguen sufriendo la misma brecha de dominio y no están medidos aquí.

### 3.5 Iluminación de la foto: dirección del sol o mapa de entorno

Skill `matching-reference-photos`, §4a2 (hoy skill `fitting-light-to-photos`), con [`fit_light.py`](../.claude/skills/fitting-light-to-photos/scripts/fit_light.py). Desde `6ee263b` ajusta la luz "with or without cast shadows": renderiza el modelo gris mate bajo el cielo solo y bajo soles en varias direcciones, explica la foto pieza a pieza como I = a + s·cielo + b·sol, descarta los peores píxeles (marcas, brillos, vidrio, metal) y refina. Además comprueba las máscaras de sombra contra la foto. Es análisis por síntesis con el modelo exacto, y eso es mejor que cualquier estimador monocular genérico mientras la escena sea sol más cielo.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| [DiffusionLight](https://github.com/DiffusionLight/DiffusionLight) | SDXL más LoRA | ~30 min por imagen en RTX 3090 Ti en modo completo, ~2,5 min en modo rápido | evaluación de tres esferas en Laval Indoor: 2,14 / 3,42 / 5,94, frente a 4,24 / 4,74 / 6,78 de StyleLight (menor es mejor) ([arXiv 2312.09168](https://arxiv.org/abs/2312.09168)) | MIT + SDXL OpenRAIL++ | Lento (Mac) | Mapa de entorno HDR desde una foto: interiores o museos con varias lámparas, fuera del modelo sol + cielo |
| [Marigold-IID-Lighting v1-1](https://huggingface.co/prs-eth/marigold-iid-lighting-v1-1) | ~866 M | 1–4 pasos | Hypersim: albedo 18,21 / 0,771 / 0,218 y sombreado 17,62 / 0,729 / 0,263 (PSNR/SSIM/LPIPS), frente a 19,28 / 0,819 / 0,260 y 16,82 / 0,725 / 0,308 de Careaga & Aksoy ([arXiv 2505.09358](https://arxiv.org/abs/2505.09358), Tab. VI) | OpenRAIL++ | Sí (Mac) | Separar el albedo (marcas, pintura) del sombreado antes del ajuste |
| [Careaga & Aksoy](https://github.com/compphoto/Intrinsic) | — | — | ver la fila anterior | **solo académico** | — | No apto |
| [SSIS](https://github.com/stevewongv/SSIS) (instancias de sombra) | — | GPU | en el artículo | **NC** | — | No apto |
| [SAM 2.1-tiny](https://huggingface.co/facebook/sam2.1-hiera-tiny) | 39 M | 8–11 s en esta CPU | §2.3 | Apache-2.0 | Sí (Mac y CPU) | Máscara de la foto para excluir píxeles donde foto y render no son el mismo objeto |

**Recomendación (por orden).**
1. **Seguir con `fit_light.py`**, que ya cubre las fotos sin sombras. Lo único que un modelo añade con poco esfuerzo es **la máscara SAM de la foto, intersecada con la del render** antes del ajuste. Así se quitan del ajuste el cielo y el suelo que caen dentro de la silueta del render por errores de cámara o de forma.
2. **Experimento con Marigold-IID-Lighting**: usar su imagen de sombreado como intensidad I de la foto, para que las marcas dentro de una pieza (escarapelas, letras) dejen de ser *outliers* y el R² suba. Está *sin medir*; se valida comparando el R² y la dispersión de direcciones con y sin él.
3. **DiffusionLight**, solo para fotos de interior con varias fuentes de luz, como un museo, que el modelo sol + cielo no explica. Es caro (SDXL) y no está medido en Mac.

### 3.6 Comparar foto y render

Skill `matching-reference-photos`, §4b–4e. Hay siete métodos:

1. descripción a ciegas;
2. recortes por pieza;
3. cuadrantes, con la dirección de las líneas, las líneas sin pareja, `--trace`, `--cam-err` y `--exr`;
4. mezcla y bordes;
5. dibujo con Clipen (`--pair`);
6. profundidad;
7. revisor adversarial nuevo en cada ronda.

#### 3.6.1 Máscaras y segmentación (objeto y piezas)

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué reemplaza o añade |
|---|---|---|---|---|---|---|
| [SAM 2.1](https://github.com/facebookresearch/sam2) tiny / small / b+ / large | 39 / 46 / 81 / 224 M | tiny: 8–11 s por imagen en esta CPU cargada (§2.3); [Core ML](https://huggingface.co/apple/coreml-sam2.1-tiny) para Mac | aquí: IoU 0,60–0,83 frente a 0,22–0,76 de Otsu (§2.3); por pieza en §2.4 | Apache-2.0 | Sí (Mac y CPU) | **Reemplaza la máscara por umbral** de §4 paso 3; con prompts del Cryptomatte da máscaras por pieza |
| [EdgeTAM](https://huggingface.co/facebook/EdgeTAM) | 56 MB | 16 FPS en iPhone 15 Pro Max ([arXiv 2501.07256](https://arxiv.org/abs/2501.07256)) | SA-23 con 1 clic: 55,5 frente a 61,9 de SAM 2.1; DAVIS17 J&F: 87,7; aquí falla en *ara* (IoU 0,34) | Apache-2.0 | Sí (Mac y CPU) | Para vídeo; para fotos fijas, peor que SAM 2.1 |
| [SAM 3](https://github.com/facebookresearch/sam3) | 860 M | GPU | — | SAM License (**cláusula militar**) | Sí (Mac), justo | Segmentación por concepto de texto; prohibida en proyectos militares |
| [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) / lite | 221 M / 44 M | 83 ms en A100 (SwinL) | DIS5K-TE: Fβω 0,858, M 0,035, Sα 0,901 ([arXiv 2401.03407](https://arxiv.org/abs/2401.03407)) | MIT | Sí (Mac y CPU) | Recorte del objeto sin prompt, con bordes finos (cables, antenas) |
| [BEN2](https://huggingface.co/PramaLLC/BEN2) | 95 M | *sin medir* | — | MIT | Sí | Igual que BiRefNet |
| [RMBG-2.0](https://huggingface.co/briaai/RMBG-2.0) | — | — | — | **NC** | — | No apto |
| [MobileSAM](https://github.com/ChaoningZhang/MobileSAM) / [SAM-HQ](https://github.com/SysCV/sam-hq) | pequeño / como SAM | — | en sus artículos | MIT / Apache-2.0 | Sí | Alternativas a SAM 2.1; SAM-HQ da bordes más finos |

**Recomendación (por orden).**
1. **SAM 2.1-tiny o small, con prompt de caja** desde la silueta del render, para la máscara de la foto. En el Mac conviene la versión Core ML. Es el cambio 3 del resumen.
2. **SAM 2.1 con prompts del Cryptomatte, por pieza** (cambio 4). Hay que usarlo solo en piezas con borde propio (depósitos, ruedas, pilones, radomo, puertas del tren) y leer la tabla como lista de sitios donde mirar.
3. BiRefNet-lite (MIT) como segunda opinión sin prompt, en fondos limpios (*sin medir*).
4. No usar SAM 3 en este repo por la cláusula militar.

#### 3.6.2 Líneas, bordes y pliegues débiles (cuadrantes y dirección de las líneas)

Hoy, [`quadrants.py`](../.claude/skills/matching-reference-photos/scripts/quadrants.py) usa el tensor de estructura sobre imágenes con el contraste local normalizado, con solo numpy y Pillow. Saca la dirección de las líneas, las líneas sin pareja dentro del error de cámara y `--trace`. El ángulo de borde de §4a usa unos 20 perfiles de intensidad y un ajuste robusto.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué reemplaza o añade |
|---|---|---|---|---|---|---|
| [TEED](https://github.com/xavysp/TEED) | **58 K** | 2,6 FPS en CPU i5-10210U según el artículo | UDED ODS/OIS: 0,828 / 0,842, frente a 0,815 de DexiNed y 0,742 de Canny ([arXiv 2308.06468](https://arxiv.org/abs/2308.06468)) | MIT | Sí (Mac y CPU) | Mapa de bordes aprendido para el panel de líneas sin pareja |
| [DexiNed](https://github.com/xavysp/DexiNed) | — | — | ver la fila anterior | MIT | Sí | Bordes más finos que Canny |
| [PiDiNet](https://github.com/hellozhuo/pidinet) | pequeño | — | — | **solo investigación** | — | No apto |
| [DeepLSD](https://github.com/cvg/DeepLSD) | pequeño | — | HPatches: 0,705 frente a 0,697 de LSD; RDNIM: 0,591 frente a 0,468 ([arXiv 2212.07766](https://arxiv.org/abs/2212.07766)) | MIT | Sí (Mac y CPU) | Segmentos rectos con precisión subpíxel y su ángulo: segunda opinión del ángulo de borde de §4a |
| [SOLD2](https://github.com/cvg/SOLD2), [HAWP](https://github.com/cherubicXN/hawp), [ScaleLSD](https://github.com/ant-research/scalelsd) | pequeños | — | en sus artículos | MIT | Sí | Detectores de segmentos (wireframe) |
| [M-LSD](https://github.com/navervision/mlsd) | muy pequeño | tiempo real en móvil según el artículo | — | Apache-2.0 | Sí | Igual, más ligero |
| [informative-drawings](https://github.com/carolineec/informative-drawings) | — | — | — | MIT | Sí | Dibujo de líneas desde una foto (estilo), no medida |
| [DiffusionEdge](https://github.com/GuHuangAI/DiffusionEdge) | difusión | lento | — | Apache-2.0 | Lento | Bordes nítidos; caro |

No hay benchmark de **pliegues de sombreado débiles**. Los detectores aprendidos se entrenan con contornos anotados por personas (BIPED, BSDS, UDED). Lo que el skill necesita son las bandas de brillo y los bordes de sombra dentro de la silueta, y eso no está demostrado para ningún modelo.

**Recomendación (por orden).**
1. **Mantener el tensor de estructura** de `quadrants.py` como método principal. Es determinista, local y sin pesos, y la regla del skill ("with the lighting matched (4a2), a shading line that one image has and the other lacks comes from the form") depende de líneas de sombreado que un detector de contornos puede suprimir.
2. **DeepLSD como segunda opinión del ángulo** de los bordes rectos: bordes de ataque, líneas de panel. Da segmentos con su ángulo, que se comparan con el ajuste de perfiles de §4a.
3. **Probar TEED** (58 K parámetros) como capa extra del panel de líneas sin pareja. Solo vale si, en una celda con una diferencia conocida, añade líneas que el tensor no encontró.

#### 3.6.3 Matching denso y flujo óptico entre foto y render

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| [RAFT](https://github.com/princeton-vl/RAFT) (torchvision) | 5,3 M (20 MB) | 60–83 s ida y vuelta por par en esta CPU | **aquí: < 4 % de píxeles consistentes (§2.5)** | BSD-3 | Sí (Mac y CPU) | Campo de desplazamiento render→foto |
| [SEA-RAFT](https://github.com/princeton-vl/SEA-RAFT) | pequeño | 71 ms en RTX 3090 | Spring 1px: 3,686, EPE 0,363; Sintel clean/final: 1,44 / 2,86; KITTI Fl: 4,64 ([arXiv 2405.14793](https://arxiv.org/abs/2405.14793)) | BSD-3 | Sí (Mac y CPU) | Igual, más preciso |
| [WAFT](https://github.com/princeton-vl/WAFT), [UniMatch](https://github.com/autonomousvision/unimatch), [NeuFlow v2](https://github.com/neufieldrobotics/NeuFlow_v2) | varios | NeuFlow está pensado para hardware embebido | en sus artículos | BSD-3 / MIT / Apache-2.0 | Sí | Alternativas |
| [RoMa](https://github.com/Parskatt/RoMa) | > 500 MB | lento en CPU | MegaDepth-1500 AUC@5: 62,6 | MIT | Sí (Mac) | El matcher denso más robusto con licencia limpia |
| MatchAnything-ELoFTR | 16 M | 28–37 s por par aquí | **aquí: 4–36 % de las correspondencias a < 20 px (§2.5)** | PRL / Apache | Sí | — |

**Recomendación.** Por ahora no. Antes hay que cerrar la brecha de dominio, en este orden:
1. renderizar con el sol y el cielo de `fit_light.py`;
2. poner las marcas principales como calcomanías;
3. comparar recortes por pieza a resolución completa.

Después, probar RoMa (MIT) en el Mac y aceptar el campo solo donde sea consistente en ida y vuelta. Sin esa preparación, el flujo mide la pintura y la luz, no la forma.

#### 3.6.4 Profundidad y normales (§4d)

Hoy, `depth_estimate.py` usa DA-V2-Large (NC) con la pipeline `depth-estimation` de `transformers`. `depth_compare.py` ajusta en profundidad inversa y dibuja el relieve, el mapa de normales y las curvas de isoprofundidad. El suelo de error que da el skill es de 2–5 % del rango de profundidad de la pieza.

**Profundidad**

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué reemplaza o añade |
|---|---|---|---|---|---|---|
| [DA-V2-Small](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf) | 24,8 M (99 MB; Core ML F16: 49,8 MB) | **24,6 ms en el ANE de un M3 Max y 32,8 ms en un M1 Max** ([Core ML](https://huggingface.co/apple/coreml-depth-anything-v2-small)); 60 ms en V100; ~12 s aquí | δ1: KITTI 0,936, NYU 0,973, ETH3D 0,851, DIODE 0,942; DA-2K: 95,3 % ([arXiv 2406.09414](https://arxiv.org/abs/2406.09414), Tab. 2–3); aquí: 4,62 % / 25,1° | **Apache-2.0** | Sí (Mac y CPU) | **Sustituto inmediato del valor por defecto** |
| DA-V2-Base | 97,5 M | ~128 s aquí | δ1: 0,939 / 0,976 / 0,858 / 0,950; DA-2K: 97,0 %; aquí: 4,13 % / 16,8° | **NC** | Sí | — |
| DA-V2-Large (valor por defecto) | 335 M (1,3 GB) | 213 ms en V100; "~1–4 s" en CPU según el docstring | δ1: 0,946 / 0,979 / 0,865 / 0,952; DA-2K: 97,1 %; docstring: 1,8 % / 11° | **NC** | Sí | — |
| [DA3MONO-LARGE](https://huggingface.co/depth-anything/DA3MONO-LARGE) | 334 M (1,34 GB) | DA3-Large: 78 FPS en A100 a 504×336 ([arXiv 2511.10647](https://arxiv.org/abs/2511.10647), Tab. 8) | alumno monocular, δ1: KITTI 97,1, NYU 98,0, Sintel 82,3, ETH3D **98,8**, DIODE 96,5, frente a 94,6 / 97,9 / 77,2 / 86,5 / 95,2 de DA2 (Tab. 10) | **Apache-2.0** | Sí (Mac) | **El candidato a sustituir a Large**; necesita el paquete de DA3 ([repo](https://github.com/ByteDance-Seed/Depth-Anything-3), Apache-2.0) |
| [DA3METRIC-LARGE](https://huggingface.co/depth-anything/DA3METRIC-LARGE) | ViT-L | — | métrico, δ1: ETH3D 0,917 (UniDepthV2 0,863, Depth Pro 0,386), NYU 0,963 (Tab. 11) | Apache-2.0 | Sí (Mac) | Profundidad métrica, si algún día se quiere la escala |
| [DA3-SMALL](https://huggingface.co/depth-anything/DA3-SMALL) / [DA3-BASE](https://huggingface.co/depth-anything/DA3-BASE) | 34 M (137 MB) / 135 M (542 MB) | 160 / 126 FPS en A100 (Tab. 8) | modelos multivista; no se publica su resultado monocular aparte | Apache-2.0 | Sí (Mac y CPU) | Candidatos pequeños; hay que medirlos |
| DA3-LARGE / DA3-GIANT | 0,36 B / 1,1 B | — | los mejores en pose y geometría multivista (Tab. 2–3) | **NC** | Sí (Mac) | — |
| [Distill-Any-Depth-Small](https://huggingface.co/xingyang1/Distill-Any-Depth-Small-hf) | 24,8 M | ~11 s aquí | aquí: 4,48 % / 25,2° | MIT (riesgo, §1.4) | Sí (Mac y CPU) | Empata con DA-V2-Small |
| Distill-Any-Depth-Large | 335 M | — | ETH3D, AbsRel/δ1: 0,054 / 0,981, frente a 0,131 / 0,865 de DA-V2 ([arXiv 2502.19204](https://arxiv.org/abs/2502.19204), Tab. 5) | etiqueta MIT, **origen NC** | Sí | No apto mientras no se aclare |
| MoGe-2 / [MoGe-3](https://arxiv.org/abs/2607.17967) | ViT-L ~370 M | MoGe-3 L: 121 ms en A100 FP16; **MoGe-3 no soporta macOS** (FlexGEMM/Triton) | GSO Rel: 0,94 frente a 1,44 de DA-V2 ([MoGe-2](https://arxiv.org/abs/2507.02546)); relativa Rel/δ1: MoGe-3 L 5,52 / 94,7, MoGe-2 5,98 / 94,1, DA3 7,89 / 91,4 | **CC BY-NC-SA** | MoGe-2: Sí (Mac) | — |
| [Depth Pro](https://github.com/apple/ml-depth-pro) / Depth Pro 2 | 952 M / — | — | el docstring mide Depth Pro 2 en 4,3 % / 24° en sus renders | **investigación** | Sí (Mac) | — |
| [Marigold-Depth](https://huggingface.co/prs-eth/marigold-depth-v1-1) v1-0 / v1-1 / LCM | ~866 M (SD2) | 1–4 pasos | en [arXiv 2505.09358](https://arxiv.org/abs/2505.09358) | v1-0 y LCM: Apache-2.0; v1-1: OpenRAIL++ | Sí (Mac), lento en CPU | Profundidad de difusión con detalle fino |
| [Lotus](https://github.com/EnVision-Research/Lotus) / [E2E-FT](https://huggingface.co/GonzaloMG/marigold-e2e-ft-depth) | ~866 M | un solo paso | en sus artículos | Apache-2.0 | Sí (Mac) | Igual, más rápidos que Marigold |
| [Metric3D v2](https://github.com/YvanYin/Metric3D) ViT-S/L/g | ViT-S pequeño | — | métrico, δ1 en ETH3D: 0,830 (Tab. 11 de DA3) | código BSD-2; el port [ONNX ViT-S](https://huggingface.co/onnx-community/metric3d-vit-small) dice CC0 | Sí (Mac y CPU, ONNX) | Profundidad **y normales** en una pasada |
| [UniDepth](https://github.com/lpiccinelli-eth/UniDepth) v1/v2 | — | — | — | **NC** | — | — |
| ZipDepth | **6,1 M** | **360 FPS en el ANE de un iPad Pro M4**; 40–45 FPS en CPU i7 a 384² | NYU AbsRel/δ1: 8,4 / 93,3, frente a 6,1 / 96,2 de DA-V2-S ([arXiv 2607.08771](https://arxiv.org/abs/2607.08771)) | *no encontrada* | Sí | Más rápido, peor; no hace falta aquí |

**Normales**

Error angular medio en NYU, según la Tab. 9 de [Marigold V2](https://arxiv.org/abs/2609.08084); menos es mejor. Los modelos de difusión (Marigold, E2E-FT, StableNormal) son de ~0,9 B, basados en Stable Diffusion 2; el tamaño de Lotus-2 está por confirmar.

| Modelo | Error en NYU | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|
| MoGe-2 (normales) | **14,7°** | **NC** | Sí (Mac) | — |
| [Marigold-Normals v1-1](https://huggingface.co/prs-eth/marigold-normals-v1-1) | 16,1° | OpenRAIL++ | Sí (Mac) | Normales directas de la foto para el mapa de normales de §4d |
| [DSINE](https://github.com/baegwangbin/DSINE) | 16,4° | **NC** | Sí | — |
| [E2E-FT normals](https://huggingface.co/GonzaloMG/marigold-e2e-ft-normals) | 16,5° | Apache-2.0 | Sí (Mac) | Lo mismo, en un solo paso |
| Marigold V2 | 16,6° | *no encontrada* | Sí (Mac) | — |
| [Lotus-2](https://github.com/EnVision-Research/Lotus-2) | 16,9° | Apache-2.0 | por confirmar (tamaño) | Lo mismo |
| [StableNormal](https://github.com/Stable-X/StableNormal) | 18,6° | Apache-2.0 | Sí (Mac) | Lo mismo, más suave |

**Recomendación (por orden).**
1. **Cambiar ya el valor por defecto a DA-V2-Small (Apache-2.0)** y dejar `DEPTH_MODEL` para quien tenga derecho a usar los NC. Es el cambio 2 del resumen.
2. **Medir DA3MONO-LARGE en el Mac** con el banco del Anexo A. Es Apache-2.0 y su artículo lo pone muy por encima de DA2-L (ETH3D 98,8 frente a 86,5). Si sus normales bajan a ~17° o menos, como Base, pasa a ser el valor por defecto.
3. **Normales directas con E2E-FT** (Apache-2.0, un paso; o Lotus-2 si su tamaño cabe) para el mapa de normales de §4d, en vez de derivarlas de la profundidad. El ángulo de normales del banco se mide igual, contra las normales de la Z verdadera. *Sin medir aquí*, porque los pesos pasan de 500 MB.
4. **Prueba simétrica, gratis.** Correr el mismo estimador sobre la foto y sobre el render, y comparar estimación contra estimación. Los sesgos comunes, como alas aplanadas o bordes suavizados, se cancelan. Las marcas pintadas no se cancelan, igual que hoy.
5. Core ML (ANE) solo si la velocidad llega a importar; hoy no importa.

#### 3.6.5 Descomposición intrínseca (albedo y sombreado)

El skill pide anotar cada línea distinta como diferencia de forma "unless it is paint or markings you can see as colour in the photo". Un mapa de albedo de la foto haría explícita esa decisión: una línea que está en el albedo es pintura, y una que solo está en el sombreado es forma o sombra.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| Marigold-IID-Lighting v1-1 | ~866 M | 1–4 pasos | ver §3.5 | OpenRAIL++ | Sí (Mac) | Albedo, sombreado y residuo de la foto |
| Marigold-IID-Appearance v1-1 | ~866 M | 1–4 pasos | ver §3.3 | OpenRAIL++ | Sí (Mac) | Albedo, rugosidad y metalicidad |
| IDArb | SD | — | ver §3.3; falla en exteriores y en texto | MIT (código), pesos sin licencia | Sí (Mac) | Centrado en objetos |
| RGB↔X / Careaga & Aksoy | — | — | ver §3.3 y §3.5 | **NC / académico** | — | No aptos |
| Marigold V2 | — | 1,9 s a 1024² (GPU) | albedo Hypersim PSNR 20,78 | *no encontrada* | Sí (Mac) | Hay que confirmar la licencia |

**Recomendación.** Experimento de bajo coste en el Mac:
1. correr Marigold-IID-Lighting sobre 2 fotos (*parked*, *landing*);
2. pasar `quadrants.py` sobre su albedo;
3. marcar en gris, en el panel de líneas sin pareja, las líneas que también salen en el albedo, que son pintura.

Si en las filas conocidas de `DIFFS.md` separa bien la pintura de la forma, añadir a `quadrants.py` una opción `--albedo`. Si no, no merece la pena: los datos de entrenamiento son interiores (Hypersim, InteriorVerse), no aviones al aire libre.

#### 3.6.6 Dibujar sobre las dos imágenes (Clipen)

`draw_overlay.py` dibuja anotaciones en pares foto–render (`--pair`). Lo que importa es dónde va cada trazo, y eso lo decide quien revisa.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| SAM 2.1-tiny (§3.6.1) | 39 M | 8–11 s por imagen aquí | §2.3–2.4 | Apache-2.0 | Sí (Mac y CPU) | Contornos de la foto y del render, por objeto o por pieza, como capa automática del dibujo |
| [Molmo-7B](https://huggingface.co/allenai/Molmo-7B-D-0924) | 7 B | *sin medir* | señalar puntos en el [artículo](https://arxiv.org/abs/2409.17146) | Apache-2.0 | Sí (Mac) | Señalar un punto ("la punta del ala") para colocar una etiqueta; no tiene la precisión de píxel que pide el trazo |

**Recomendación.** Ningún modelo para dibujar. Sí dar a Clipen las máscaras de §3.6.1 como capa, para que el contorno de la foto y el del render se dibujen solos.

#### 3.6.7 Revisión adversarial con un VLM local

El método 7 pide un revisor nuevo en cada ronda, con [`reviewer.md`](../.claude/skills/running-adversarial-review-rounds/reviewer.md) y solo las imágenes. La pregunta es si un VLM local puede hacer ese papel.

| Modelo | Tamaño | Velocidad en Mac | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) | 9 B | 4 bits en un Mac mini M4 de 24 GB: ~17–27 tok/s ([guía](https://computingforgeeks.com/ollama-lm-studio-mlx-mac/)); 24–49 tok/s en M4 Pro de 24 GB ([oMLX](https://omlx.ai/benchmarks/s3uxvxwy)) | RealWorldQA 80,3; MMStar 79,7; ERQA 55,5; CountBench 97,2; RefCOCO 89,7; MMMU-Pro 70,1 (ficha) | Apache-2.0 | Sí (Mac), MLX o llama.cpp | Descripción a ciegas y pre-filtro |
| Qwen3.5-4B | 4 B | más rápido | 79,5 / 78,3 / 54,0 / 96,3 / 88,1 / 66,3 (misma ficha) | Apache-2.0 | Sí (Mac y CPU) | Lo mismo, más barato |
| [Qwen3-VL-8B](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) | 8 B | similar a Qwen3.5-9B | **VDiff-Bench: 58,0 %** (Thinking) ([arXiv 2609.06245](https://arxiv.org/abs/2609.06245)); **MissingBench-Verified: 29,4 %**, o 45,6 % con un prompt cuidadoso ([arXiv 2607.18673](https://arxiv.org/abs/2607.18673)) | Apache-2.0 | Sí (Mac) | Pre-filtro |
| [InternVL3.5-8B](https://huggingface.co/OpenGVLab/InternVL3_5-8B) | 8 B | similar | VDiff-Bench: 48,9 % | Apache-2.0 | Sí (Mac) | — |
| [Gemma 4](https://gemma.ai/models/gemma-4/model-card/) 31B / 26B-A4B / 12B / E4B | 31 B / 26 B MoE / 12 B / 4 B | la MoE 26B-A4B activa 4 B por token | MMMU-Pro: 76,9 / 73,8 / 69,1 / 52,6 (ficha) | Apache-2.0 | 12B y 26B-A4B: Sí (Mac) a 4 bits; 31B: justo | El más fuerte que cabe |
| Referencias | — | — | Gemini 3.1 Pro: **89,6 %** en VDiff-Bench; personas: **98 %** en MissingBench | — | — | — |
| Otros: [MiniCPM-V-4.5](https://huggingface.co/openbmb/MiniCPM-V-4_5) (Apache), [Phi-4-multimodal](https://huggingface.co/microsoft/Phi-4-multimodal-instruct) (MIT, 5,6 B), [SmolVLM2-2.2B](https://huggingface.co/HuggingFaceTB/SmolVLM2-2.2B-Instruct) (Apache), [GLM-4.1V-9B](https://huggingface.co/THUDM/GLM-4.1V-9B-Thinking) (MIT), [Kimi-VL-A3B](https://huggingface.co/moonshotai/Kimi-VL-A3B-Instruct) (MIT), [moondream2](https://huggingface.co/vikhyatk/moondream2) (Apache) | | | | | Sí (Mac) | — |
| No aptos: Qwen2.5-VL-3B (licencia de investigación de Qwen), Llama 3.2 Vision (licencia Llama, con condiciones) | | | | | | |

Para ejecutarlos: [mlx-vlm](https://github.com/Blaizzy/mlx-vlm) (MIT) o [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT) con `mmproj`.

**Recomendación.**
1. **No sustituir al revisor nuevo.** En encontrar diferencias entre imágenes, los mejores VLM locales de ~8 B se quedan en un 49–58 %, frente al 90 % de un modelo grande en la nube, y en detectar lo que falta, en un 29–46 % frente al 98 % de las personas. El skill exige que el revisor encuentre diferencias de forma finas dentro de la silueta, justo lo que peor hacen.
2. **Usarlo como pre-filtro barato.** Qwen3.5-9B o Gemma 4 26B-A4B a 4 bits con MLX pueden escribir una segunda descripción a ciegas (método 1) de cada recorte de foto. También pueden revisar que cada hoja lleve su leyenda de colores, como exige el método 7. Lo que digan son pistas, no filas cerradas de `DIFFS.md`.

#### 3.6.8 Métricas perceptuales

| Métrica | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Uso aquí |
|---|---|---|---|---|---|---|
| [FLIP](https://github.com/NVlabs/flip) (`flip-evaluator`) | sin pesos | < 1 s a 400×267 aquí | aquí distingue lo que el PSNR no ve (§2.2) | BSD-3 | Sí (Mac y CPU) | **Render contra render**: validar el denoiser, comparar con la versión anterior, grano entre semillas |
| [LPIPS](https://github.com/richzhang/PerceptualSimilarity) | AlexNet o VGG | rápido | NIGHTS 2AFC: 70,7 % (PSNR 57,1 %, SSIM 57,3 %) ([DreamSim](https://arxiv.org/abs/2306.09344)) | BSD-2 | Sí | Diferencia de textura y ruido |
| [DISTS](https://github.com/dingkeyan93/DISTS) | VGG | rápido | NIGHTS: 86,0 % | MIT | Sí | Igual, más tolerante al ruido |
| [DreamSim](https://github.com/ssundaram21/dreamsim) | ensemble de ViT (DINO, CLIP, OpenCLIP) | segundos | **NIGHTS: 96,2 %** (DINO 90,1 %) | MIT | Sí (Mac y CPU) | Semejanza de composición y pose: ordenar las vistas del barrido frente a cada foto (§3 del skill) |
| [ColorVideoVDP](https://github.com/gfxdisp/ColorVideoVDP) | sin pesos aprendidos | — | en [arXiv 2401.11485](https://arxiv.org/abs/2401.11485) | MIT | Sí | Parpadeo y artefactos temporales en vídeo |
| `pyiqa` | — | — | — | **PolyForm NC** | — | Evitar como dependencia |

**Recomendación (por orden).**
1. **FLIP para render contra render.** Es el cambio 5 del resumen.
2. **DreamSim para pre-ordenar las vistas del barrido** frente a cada foto en §3: emparejar cada vista del barrido con la foto más parecida. *Sin medir*.
3. **ColorVideoVDP para el parpadeo** en vídeo (§3.9).
4. **Ninguna métrica para foto contra render.** La pintura y la luz dominan la diferencia, y por eso el skill la hace con líneas, profundidad y personas.

#### 3.6.9 Lo que las siluetas no ven: síntesis

El skill lo dice: "An outline match says nothing about what is inside it". Estas son, por orden de ganancia y esfuerzo, las formas de que la comparación encuentre diferencias de forma dentro de la silueta:

1. **Máscaras por pieza** (§2.4, medido). Ordenan las piezas sueltas por desplazamiento. En *ara* señalaron el depósito y el pilón, que quedan bajos.
2. **Luz de la foto en el render** (`fit_light.py`, ya en el skill). Hace comparables las líneas de sombreado, que son la mejor señal de forma dentro de la silueta.
3. **Mejores normales** (§3.6.4: DA3MONO-LARGE, o normales directas con E2E-FT). El mapa de normales muestra curvaturas y aristas que ni la silueta ni la isoprofundidad ven. Hay que medirlo con el banco.
4. **Separar albedo y sombreado** (§3.6.5). Clasifica las líneas en pintura o forma. *Sin medir*.
5. **Profundidad simétrica** (§3.6.4, punto 4). Cancela los sesgos del estimador. *Sin medir*.
6. **Flujo denso** (§3.6.3), solo después de cerrar la brecha de dominio.

### 3.7 Rigging de mecanismos (BoneDry)

Skill [`rigging-mechanisms-with-bonedry`](../.claude/skills/rigging-mechanisms-with-bonedry/SKILL.md). El inventario de movimientos tiene una columna "source" con tres valores: reference, geometry o assumed. `glb_poses.py` comprueba las poses. Los ejes, límites y recorridos salen de la referencia o de la geometría. Un modelo puede ayudar a convertir un *assumed* en *reference* midiendo el movimiento en un vídeo de referencia: el ángulo de apertura de la cabina o el recorrido del tren.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| [TAPIR / BootsTAPIR](https://github.com/google-deepmind/tapnet) | decenas de MB | *sin medir en Mac*; el repo tiene implementación en PyTorch | TAP-Vid ([TAPIR](https://arxiv.org/abs/2306.08637), [BootsTAP](https://arxiv.org/abs/2402.00847)) | Apache-2.0 | Sí (Mac y CPU) | Seguir puntos de la pieza móvil en un vídeo y sacar el eje y el ángulo |
| [CoTracker](https://github.com/facebookresearch/co-tracker) | — | — | TAP-Vid | **CC BY-NC** | — | No apto |
| [UniRig](https://github.com/VAST-AI-Research/UniRig) | — | GPU | en el [artículo](https://arxiv.org/abs/2504.12451) | MIT | Lento | Esqueleto y pesos para **personajes y animales**, no para mecanismos |
| [articulate-anything](https://github.com/vlongle/articulate-anything) | VLM | — | — | **sin licencia** | — | No apto |

**Recomendación.**
1. **BootsTAPIR (Apache-2.0)** cuando haya un vídeo de referencia del mecanismo. Se siguen 3 o más puntos de la pieza y de la estructura, se ajusta una rotación con la cámara del vídeo, y el ángulo medido entra en el inventario con "source = reference (vídeo, fotogramas X–Y)".
2. Ningún otro modelo: los ejes y los límites salen mejor de la geometría.

### 3.8 Render (Jolteon): denoising y escalado

Skill [`rendering-with-jolteon`](../.claude/skills/rendering-with-jolteon/SKILL.md). Los finales van con *strict* a 192 spp en sujetos mate y a 512–960 spp con metal pulido y vidrio. NOISE_OK pide `noise_p95` ≤ 5× `adaptive`. Por encima de 2 Mpx, Jolteon no mide el ruido.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué reemplaza o añade |
|---|---|---|---|---|---|---|
| **[OIDN](https://github.com/RenderKit/oidn) 2.5** ([pyoidn](https://github.com/Hyiker/pyoidn), crate [`oidn`](https://crates.io/crates/oidn)) | ~45–54 MB con todos los modelos (nota de Jolteon) | **0,35 s a 400×267 en esta CPU** (§2.2); 334 ms a 512² en la CPU de un Mac de la serie M y 24,5 ms en Metal, según `research/03_denoising_color_postfx.md` de Jolteon | aquí: 42,0 dB a 16 spp frente a 40,5 dB del À-Trous a 256 spp; FLIP del objeto 0,0248 frente a 0,0364 (§2.2) | Apache-2.0 | Sí (Mac y CPU; Metal en Apple silicon) | **Reemplaza al À-Trous** en CPU |
| MetalRR (incluido en Jolteon) | 7.080 B | GPU Metal | 2–8 spp a 512²: 26,5–31,9 dB sin filtrar, 33,0–36,3 dB con MetalRR ([README](https://github.com/wrong-nebula/jolteon#metalrr-ray-reconstruction-7080-b)) | del proyecto | Sí (Mac, `--features gpu`) | Ya existe en GPU; hay que compararlo con OIDN-Metal con FLIP |
| À-Trous (actual) | sin pesos | — | aquí: peor que no filtrar a ≥ 64 spp en PSNR y a todas las spp en FLIP | del proyecto | Sí | — |
| [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) / [SwinIR](https://github.com/JingyunLiang/SwinIR) / [Swin2SR](https://huggingface.co/caidas/swin2SR-classical-sr-x2-64) / [AuraSR-v2](https://huggingface.co/fal/AuraSR-v2) | 17 M / 12 M / 12 M / 618 M | segundos | en sus artículos | BSD-3 / Apache-2.0 / Apache-2.0 / Apache-2.0 | Sí | Escalado ×2–×4 de previews; **inventan detalle**, no para finales de producto ni para medir |

**Recomendación (por orden).**
1. **OIDN en CPU**: renderizar con `denoise="off"`, aplicar OIDN al RGB lineal del EXR y tonemapear después. Mientras Jolteon no tenga la opción, eso exige reproducir su AgX y su `ev` en el script. Por eso la integración limpia es `denoise="oidn"` en Jolteon, como su propia investigación propone.
2. **Validar por escena**: un render de prueba de ≤ 2 Mpx a las spp de producción con OIDN, contra uno a 4–8× más spp sin filtrar. El FLIP del objeto tiene que quedar por debajo del de ese render sin filtrar. Esto también responde a lo que deja de medir NOISE_OK: con un denoiser fuerte, `noise_p95` ya no basta como criterio.
3. **En Mac con GPU**: comparar OIDN-Metal con MetalRR en las mismas escenas con FLIP antes de elegir. No mezclar los dos dentro de una misma entrega.
4. **AOV auxiliares**: con el albedo de Jolteon tal como sale, OIDN empeora (§2.2). Hay que probar el albedo y las normales prefiltrados (`cleanAux`) antes de usarlos.
5. **Sin escalado** en finales.

### 3.9 Animación y dirección de vídeo

Skills `rendering-animations-with-jolteon` y [`directing-videos`](../.claude/skills/directing-videos/SKILL.md). Las reglas relevantes son:

- el animatic va a 480×270, `pt` y 4 spp;
- "The denoiser adds a fixed few seconds per render (3.5–6 s measured) … so N sub-renders pay it N times";
- "Below 8 spp per render the denoiser darkens dark surfaces (~10 %)";
- la prueba de grano usa dos semillas, con un umbral de < 1–2 niveles de 255;
- el *motion blur* promedia N subfotogramas en luz lineal;
- "Never mix backends".

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| OIDN | ver §3.8 | 0,35 s a 400×267 aquí | §2.2 | Apache-2.0 | Sí | Denoising **una vez por fotograma** tras promediar los subfotogramas |
| ColorVideoVDP | sin pesos aprendidos | — | [arXiv 2401.11485](https://arxiv.org/abs/2401.11485) | MIT | Sí | Métrica de parpadeo y artefactos temporales |
| [RIFE](https://github.com/hzwer/Practical-RIFE) / [FILM](https://github.com/google-research/frame-interpolation) | pocos MB / — | RIFE: tiempo real a 720p en GPU según su repo | en [arXiv 2011.06294](https://arxiv.org/abs/2011.06294) y [arXiv 2202.04901](https://arxiv.org/abs/2202.04901) | MIT / Apache-2.0 | Sí (Mac) | Interpolar fotogramas de un animatic |

**Recomendación (por orden).**
1. **En los subfotogramas de *motion blur*, `denoise="off"` en cada uno y OIDN una sola vez sobre el promedio lineal.** El coste fijo del denoiser se paga una vez por fotograma en vez de N veces. El denoiser ve además el ruido de N×spp, que es el caso en que mejor funciona (§2.2).
2. **Comprobar si OIDN quita el oscurecimiento a 4 spp.** Basta comparar la luminancia media de las superficies oscuras de 5 fotogramas del animatic a 4 spp con OIDN y a la spp final. *Sin medir*: solo probé 16 spp o más.
3. **Medir la estabilidad temporal**: OIDN filtra cada fotograma por separado. Con cámara móvil, el grano se convierte en manchas de baja frecuencia que pueden "nadar". Hay que usar la prueba de dos semillas que ya pide el skill (con FLIP o con niveles), y ColorVideoVDP en el clip de 12 fotogramas.
4. **Igual que con los backends, no mezclar denoisers** dentro de un vídeo.
5. **RIFE o FILM solo para previsualizar.** Un fotograma interpolado esconde el escalonado y el estroboscopio que el animatic tiene que enseñar, así que no sirven para juzgar el movimiento.

### 3.10 Verificación de renders antes de entregar

Skill `verifying-renders-before-delivery`: abrir el archivo, compararlo con el brief y con la versión anterior, y revisar recortes a resolución completa.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| FLIP | sin pesos | < 1 s por imagen | §2.2 | BSD-3 | Sí (Mac y CPU) | Mapa de lo que cambió frente a la versión anterior, ponderado por visibilidad; sirve para elegir qué recortes mirar |
| PaddleOCR / Florence-2 | ligeros / 232 M | *sin medir* | — | Apache-2.0 / MIT | Sí (Mac y CPU) | Leer en el render los textos de las marcas y compararlos con la referencia |
| Qwen3.5-9B / Gemma 4 (MLX) | 9 B / 12–26 B | ver §3.6.7 | ver §3.6.7 | Apache-2.0 | Sí (Mac) | Pre-filtro: fotograma negro, pieza ausente, leyenda que falta |

**Recomendación (por orden).**
1. **FLIP contra la versión anterior**: el mapa dice dónde mirar, y los recortes a resolución completa siguen siendo obligatorios.
2. **OCR de las marcas** cuando el brief tiene textos (matrículas, números).
3. El VLM solo como pre-filtro; nunca da por buena una entrega.

### 3.11 Acondicionamiento con Hullyeah (LOD, colisión, masa, bakes)

Skill [`conditioning-with-hullyeah`](../.claude/skills/conditioning-with-hullyeah/SKILL.md). Las LOD, la descomposición convexa, la masa y el centro de masas son geometría determinista, y no encontré evidencia que justifique cambiarlas por algo aprendido.

| Modelo | Tamaño | Velocidad | Benchmark (fuente) | Licencia | ¿Edge? | Qué añade |
|---|---|---|---|---|---|---|
| OIDN, filtro `RT_LIGHTMAP` ([doc](https://www.openimagedenoise.org/documentation.html)) | ver §3.8 | ver §3.8 | — | Apache-2.0 | Sí (Mac y CPU) | Limpiar bakes con ruido, si `bake_maps` hornea por trazado de rayos (*por comprobar*) |
| LOD, colisión y masa | — | — | — | — | — | Sin modelo: es geometría |

**Recomendación.** Ningún modelo. Antes de usar OIDN en los bakes, hay que comprobar cómo hornea Hullyeah: el filtro `OIDN_FILTER_TYPE_RT_LIGHTMAP`, expuesto en `pyoidn`, solo tiene sentido si el bake sale con ruido.

---

## Anexo A: scripts de medida

Se corrieron con un venv propio fuera del repositorio: Python 3.13, `torch` 2.15 (CPU), `transformers` 5.27, `pyoidn` 2.5.1, `flip-evaluator` 1.7, `scipy` y Pillow. Usan `read_exr`, `object_mask`, `fit_to`, `erode` y `box_blur` de [`depth_compare.py`](../.claude/skills/matching-reference-photos/scripts/depth_compare.py), y `estimate` de [`depth_estimate.py`](../.claude/skills/matching-reference-photos/scripts/depth_estimate.py). Las rutas son absolutas a este repositorio y a una carpeta temporal, `D`/`OUT`: hay que cambiarlas al reproducir. Los pesos salen de Hugging Face con los identificadores del texto.

**Cómo se corrió cada uno.**

- Profundidad: `DEPTH_MODEL=<id HF> python -I bench_depth.py out.json`.
- OIDN: escenas `t{16,64,256}_{off,atrous}.jolt` y `t2048_off.jolt`, copias de `pm_aligned_parked` a 400×267 con `denoise=` y `spp=` cambiados, renderizadas con `jolteon eval <escena> --no-strict --out x.png --exr x.exr`.
- SAM, por objeto y por pieza: `python -I sam_test.py` y `python -I part_masks_test.py parked landing ara`.

### `bench_depth.py`

```python
"""Score a monocular depth model against true Z on the aligned Super Etendard renders.
Run: DEPTH_MODEL=<hf id> HF_HOME=<cache> venv/bin/python -I bench_depth.py OUT.json"""
import json, os, sys, time
sys.path.insert(0, "/home/user/emiliacb/.claude/skills/matching-reference-photos/scripts")
import numpy as np
from PIL import Image
import depth_estimate as de
from depth_compare import read_exr, object_mask, erode, fit_to, box_blur

A = "/home/user/emiliacb/super_etendard/out/match/aligned"
VFOV = {"ara": 2.0, "parked": 7.5, "underside": 3.9, "landing": 4.5147}

def normals(z, f, cx, cy):
    h, w = z.shape; u, v = np.meshgrid(np.arange(w) - cx, np.arange(h) - cy)
    P = np.stack([u * z / f, v * z / f, z], -1)
    n = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0))
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-12
    return n

res = {"model": de.MODEL, "views": {}}
times = []
for name, vfov in VFOV.items():
    img = Image.open(f"{A}/{name}_render.png").convert("RGB")
    ch, hdr = read_exr(f"{A}/{name}_render.exr")
    Z = ch["Z"].astype(np.float64)
    m = object_mask(ch, hdr, ["set", "floor", "ground", "backdrop"]) & np.isfinite(Z) & (Z > 0) & (Z < 1e6)
    me = erode(m, 2)
    t0 = time.time(); inv = de.estimate(img); dt = time.time() - t0
    times.append(dt)
    zf = fit_to(inv.astype(np.float64), Z, me)
    lo, hi = np.percentile(Z[me], [1, 99])
    derr = float(np.median(np.abs(zf[me] - Z[me])) / (hi - lo) * 100)
    h, w = Z.shape; f = (h / 2) / np.tan(np.radians(vfov) / 2)
    fill = np.median(Z[me])
    zt = box_blur(np.where(m, Z, fill), 4); ze = box_blur(np.where(m, zf, fill), 4)
    nt, ne = normals(zt, f, w / 2, h / 2), normals(ze, f, w / 2, h / 2)
    me4 = erode(m, 6)
    ang = np.degrees(np.arccos(np.clip((nt * ne).sum(-1), -1, 1)))
    nerr = float(np.median(ang[me4]))
    res["views"][name] = {"depth_err_pct": round(derr, 3), "normal_err_deg": round(nerr, 2), "sec": round(dt, 2), "px": int(me.sum())}
    print(name, res["views"][name], flush=True)
v = res["views"].values()
res["mean_depth_err_pct"] = round(float(np.mean([x["depth_err_pct"] for x in v])), 3)
res["mean_normal_err_deg"] = round(float(np.mean([x["normal_err_deg"] for x in v])), 2)
res["mean_sec_after_first"] = round(float(np.mean(times[1:])), 2)
print(json.dumps(res), flush=True)
json.dump(res, open(sys.argv[1], "w"), indent=1)
```

### `eval_oidn.py`

```python
"""Compare Jolteon atrous vs Intel OIDN (pyoidn) against a 2048-spp reference, linear EXR space."""
import json, sys, time
sys.path.insert(0, "/home/user/emiliacb/.claude/skills/matching-reference-photos/scripts")
import numpy as np
from PIL import Image
from depth_compare import read_exr
import pyoidn

D = "/tmp/claude-0/s/132183326261/scratchpad/oidn"
def rgb(ch): return np.stack([ch["R"], ch["G"], ch["B"]], -1).astype(np.float32)
ref_ch, _ = read_exr(f"{D}/t2048_off.exr"); ref = rgb(ref_ch); m = ref_ch["A"] > 0.5
tm = lambda x: np.clip(x / (1 + x), 0, 1) ** (1 / 2.2)
def metrics(x):
    d = (x - ref)[m]; r = ref[m]
    relmse = float(np.mean(d ** 2 / (r ** 2 + 1e-2)))
    mse_t = float(np.mean((tm(np.clip(x, 0, None))[m] - tm(ref)[m]) ** 2))
    return {"relMSE": round(relmse, 5), "PSNR_tm_dB": round(10 * np.log10(1 / mse_t), 2)}
out = {}
for spp in (16, 64, 256):
    n_ch, _ = read_exr(f"{D}/t{spp}_off.exr"); a_ch, _ = read_exr(f"{D}/t{spp}_atrous.exr")
    noisy = rgb(n_ch); atr = rgb(a_ch)
    alb = np.clip(np.stack([n_ch["albedo.R"], n_ch["albedo.G"], n_ch["albedo.B"]], -1), 0, 1).astype(np.float32)
    res = {"noisy": metrics(noisy), "atrous": metrics(atr)}
    for name, kw in (("oidn_color", {}), ("oidn_albedo", {"albedo": alb})):
        pyoidn.denoise(noisy, hdr=True, **kw)  # warm-up
        t0 = time.time(); y = pyoidn.denoise(noisy, hdr=True, quality="high", **kw); dt = time.time() - t0
        res[name] = metrics(y); res[name]["sec"] = round(dt, 3)
        if spp == 16 and name == "oidn_albedo":
            Image.fromarray((tm(np.clip(y, 0, None)) * 255).astype(np.uint8)).save(f"{D}/oidn16_albedo.png")
    Image.fromarray((tm(np.clip(atr, 0, None)) * 255).astype(np.uint8)).save(f"{D}/atrous{spp}_tm.png")
    out[spp] = res
    print(spp, json.dumps(res), flush=True)
Image.fromarray((tm(ref) * 255).astype(np.uint8)).save(f"{D}/ref2048_tm.png")
json.dump(out, open(f"{D}/oidn_results.json", "w"), indent=1)
```

### `flip_oidn.py`

```python
"""FLIP (LDR, on the same x/(1+x)^(1/2.2) tone map as eval_oidn.py) of noisy / A-Trous / OIDN renders
against the 2048-spp reference, inside the object mask and over the whole frame."""
import json, sys
sys.path.insert(0, "/home/user/emiliacb/.claude/skills/matching-reference-photos/scripts")
import numpy as np, pyoidn, flip_evaluator as flip
from depth_compare import read_exr
D = "/tmp/claude-0/s/132183326261/scratchpad/oidn"
def rgb(p):
    ch, _ = read_exr(p); return np.stack([ch["R"], ch["G"], ch["B"]], -1).astype(np.float32), ch["A"]
def tm(x): x = np.maximum(x, 0); return np.clip((x / (1 + x)) ** (1 / 2.2), 0, 1).astype(np.float32)
ref, A = rgb(f"{D}/t2048_off.exr"); m = A > 0.5; R = tm(ref); out = {}
for spp in (16, 64, 256):
    noisy, _ = rgb(f"{D}/t{spp}_off.exr"); atr, _ = rgb(f"{D}/t{spp}_atrous.exr")
    den = pyoidn.denoise(noisy, hdr=True, quality="high") if hasattr(pyoidn, "denoise") else None
    r = {}
    for k, img in (("noisy", noisy), ("atrous", atr), ("oidn", den)):
        emap, mean, _ = flip.evaluate(R, tm(img), "LDR", applyMagma=False)
        r[k] = {"FLIP_mean_frame": round(float(mean), 4), "FLIP_mean_object": round(float(emap[..., 0][m].mean() if emap.ndim == 3 else emap[m].mean()), 4)}
    out[spp] = r; print(spp, r, flush=True)
json.dump(out, open(f"{D}/flip_results.json", "w"), indent=1)
```

### `sam_test.py`

```python
"""Photo masks on the aligned pairs: SAM 2.1-tiny and EdgeTAM (box prompt from the render's silhouette)
versus an Otsu threshold, scored against the render silhouette (camera error is 0.2-0.7 % of length)."""
import json, sys, time
sys.path.insert(0, "/home/user/emiliacb/.claude/skills/matching-reference-photos/scripts")
import numpy as np, torch
from PIL import Image
from scipy import ndimage as ndi
from depth_compare import read_exr, object_mask
from transformers import AutoProcessor, Sam2Model, EdgeTamModel
A = "/home/user/emiliacb/super_etendard/out/match/aligned"; OUT = "/tmp/claude-0/s/132183326261/scratchpad/match_test"
torch.set_num_threads(2)
models = {"sam2.1-hiera-tiny": ("facebook/sam2.1-hiera-tiny", Sam2Model), "EdgeTAM": ("yonigozlan/EdgeTAM-hf", EdgeTamModel)}
loaded = {k: (AutoProcessor.from_pretrained(m), cls.from_pretrained(m).eval()) for k, (m, cls) in models.items()}
def iou(a, b): return float((a & b).sum() / max((a | b).sum(), 1))
def bf1(a, b, tol=3):
    ea = a & ~ndi.binary_erosion(a); eb = b & ~ndi.binary_erosion(b)
    da = ndi.distance_transform_edt(~ea); db = ndi.distance_transform_edt(~eb)
    p = float((db[ea] <= tol).mean()) if ea.any() else 0; r = float((da[eb] <= tol).mean()) if eb.any() else 0
    return 2 * p * r / max(p + r, 1e-9)
def otsu(g):
    h, _ = np.histogram(g, 256, (0, 256)); p = h / h.sum(); w = np.cumsum(p); mu = np.cumsum(p * np.arange(256))
    s = (mu[-1] * w - mu) ** 2 / np.maximum(w * (1 - w), 1e-12); return int(np.argmax(s))
res = {}
for name in ("ara", "parked", "underside", "landing"):
    photo = Image.open(f"{A}/{name}_photo.png").convert("RGB")
    ch, hdr = read_exr(f"{A}/{name}_render.exr"); Z = ch["Z"]
    gt = object_mask(ch, hdr, ["set", "floor", "ground", "backdrop"]) & np.isfinite(Z) & (Z > 0) & (Z < 1e6)
    ys, xs = np.where(gt); H, W = gt.shape; pad = 0.02 * max(H, W)
    box = [max(xs.min() - pad, 0), max(ys.min() - pad, 0), min(xs.max() + pad, W - 1), min(ys.max() + pad, H - 1)]
    r = {}
    g = np.asarray(photo.convert("L")); t = otsu(g)
    inbox = np.zeros_like(gt); inbox[int(box[1]):int(box[3]) + 1, int(box[0]):int(box[2]) + 1] = True
    cands = [(g < t) & inbox, (g >= t) & inbox]
    best = max(cands, key=lambda c: iou(c, gt)); r["otsu_best_polarity"] = {"IoU": round(iou(best, gt), 3), "BF1@3px": round(bf1(best, gt), 3)}
    for k, (proc, model) in loaded.items():
        t0 = time.time()
        inp = proc(images=photo, input_boxes=[[box]], return_tensors="pt")
        with torch.no_grad(): out = model(**inp, multimask_output=True)
        masks = proc.post_process_masks(out.pred_masks.cpu(), inp["original_sizes"])[0][0].numpy() > 0
        sc = out.iou_scores[0, 0].numpy(); mk = masks[int(np.argmax(sc))]; dt = time.time() - t0
        r[k] = {"IoU": round(iou(mk, gt), 3), "BF1@3px": round(bf1(mk, gt), 3), "sec": round(dt, 2)}
        Image.fromarray((np.stack([mk, gt, gt], -1) * 255).astype(np.uint8)).save(f"{OUT}/{name}_{k}_mask_vs_render.png")
    res[name] = r; print(name, r, flush=True)
json.dump(res, open(f"{OUT}/sam_test.json", "w"), indent=1)
```

### `part_masks_test.py`

```python
"""Per-part photo masks: SAM 2.1-tiny prompted by each part's box + one interior point taken from the
aligned render's Cryptomatte, scored against the render's own part mask (IoU, centroid offset)."""
import json, sys, time
sys.path.insert(0, "/home/user/emiliacb/.claude/skills/matching-reference-photos/scripts")
import numpy as np, torch
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from depth_compare import read_exr
from transformers import AutoProcessor, Sam2Model
A = "/home/user/emiliacb/super_etendard/out/match/aligned"; OUT = "/tmp/claude-0/s/132183326261/scratchpad/parts_test"
torch.set_num_threads(2)
proc = AutoProcessor.from_pretrained("facebook/sam2.1-hiera-tiny"); model = Sam2Model.from_pretrained("facebook/sam2.1-hiera-tiny").eval()
WANT = ["fin", "tank_L", "radome", "canopy_glass", "tailplane_L", "tailplane_R", "tyre_main_L", "tyre_main_R", "wing_in_R", "wing_in_L"]
def iou(a, b): return float((a & b).sum() / max((a | b).sum(), 1))
res = {}
for name in sys.argv[1:]:
    photo = Image.open(f"{A}/{name}_photo.png").convert("RGB")
    ch, hdr = read_exr(f"{A}/{name}_render.exr")
    man = json.loads(hdr[[k for k in hdr if k.endswith("/manifest")][0]][1].decode())
    idf = ch["CryptoObject00.R"]; cov = ch["CryptoObject00.G"]
    obj = cov > 0.5; ys, xs = np.where(obj); ext = float(max(np.ptp(xs), np.ptp(ys)))
    parts, boxes, pts = [], [], []
    for p in WANT:
        if p not in man: continue
        m = (idf == np.uint32(int(man[p], 16)).view(np.float32)) & (cov > 0.5)
        if m.sum() < 800: continue
        yy, xx = np.where(m); dt = ndi.distance_transform_edt(m); iy, ix = np.unravel_index(np.argmax(dt), dt.shape)
        parts.append((p, m)); boxes.append([float(xx.min() - 3), float(yy.min() - 3), float(xx.max() + 3), float(yy.max() + 3)]); pts.append([[float(ix), float(iy)]])
    t0 = time.time()
    inp = proc(images=photo, input_boxes=[boxes], input_points=[pts], input_labels=[[[1] for _ in pts]], return_tensors="pt")
    with torch.no_grad(): out = model(**inp, multimask_output=True)
    masks = proc.post_process_masks(out.pred_masks.cpu(), inp["original_sizes"])[0].numpy() > 0
    sc = out.iou_scores[0].numpy(); dt_s = time.time() - t0
    r = {"sec_all_parts": round(dt_s, 1), "object_extent_px": ext, "parts": {}}
    sheet = photo.copy(); dr = ImageDraw.Draw(sheet)
    for k, (p, m) in enumerate(parts):
        mk = masks[k][int(np.argmax(sc[k]))]
        cy0, cx0 = ndi.center_of_mass(m); cy1, cx1 = ndi.center_of_mass(mk) if mk.any() else (np.nan, np.nan)
        off = float(np.hypot(cx1 - cx0, cy1 - cy0))
        r["parts"][p] = {"render_px": int(m.sum()), "sam_px": int(mk.sum()), "IoU": round(iou(mk, m), 3), "centroid_offset_px": round(off, 1), "offset_pct_of_extent": round(100 * off / ext, 2), "sam_score": round(float(sc[k].max()), 3)}
        for msk, col in ((m, (0, 255, 255)), (mk, (255, 40, 40))):
            e = msk & ~ndi.binary_erosion(msk); yy, xx = np.where(e)
            for x, y in zip(xx[::2], yy[::2]): dr.point((int(x), int(y)), fill=col)
    sheet.save(f"{OUT}/{name}_parts_sheet.png")
    res[name] = r; print(name, json.dumps(r), flush=True)
json.dump(res, open(f"{OUT}/parts_test.json", "w"), indent=1)
```

### Matching denso (sin código aquí)

- `match_pnp.py`: correspondencias de MatchAnything-ELoFTR (`AutoModelForKeypointMatching`) entre la foto y el render alineado. Se elevan a 3D con la Z verdadera y se refina la pose (6 GdL, lente fija) con `scipy.optimize.least_squares` y pérdida robusta.
- `flow_test.py`: RAFT-large de torchvision, render→foto e ida y vuelta, con el mismo refinamiento de pose.

Los resultados están en la §2.5.

## Anexo B: fuentes principales

Cada afirmación lleva su enlace en el texto. Esta lista reúne las fuentes de los benchmarks.

- **Profundidad y normales**
  - Depth Anything V2 ([arXiv 2406.09414](https://arxiv.org/abs/2406.09414))
  - Depth Anything 3 ([arXiv 2511.10647](https://arxiv.org/abs/2511.10647); [repo](https://github.com/ByteDance-Seed/Depth-Anything-3))
  - Distill-Any-Depth ([arXiv 2502.19204](https://arxiv.org/abs/2502.19204))
  - Marigold, versión TPAMI ([arXiv 2505.09358](https://arxiv.org/abs/2505.09358))
  - Marigold V2 ([arXiv 2609.08084](https://arxiv.org/abs/2609.08084))
  - MoGe-2 ([arXiv 2507.02546](https://arxiv.org/abs/2507.02546))
  - MoGe-3 ([arXiv 2607.17967](https://arxiv.org/abs/2607.17967))
  - Depth Pro 2 ([arXiv 2611.26603](https://arxiv.org/abs/2611.26603))
  - ZipDepth ([arXiv 2607.08771](https://arxiv.org/abs/2607.08771))
  - Ficha Core ML de DA-V2-Small ([HF](https://huggingface.co/apple/coreml-depth-anything-v2-small))
- **Intrínsecas y materiales**
  - IDArb ([arXiv 2412.12083](https://arxiv.org/abs/2412.12083))
  - Material Anything ([arXiv 2411.15138](https://arxiv.org/abs/2411.15138))
- **Iluminación**
  - DiffusionLight ([arXiv 2312.09168](https://arxiv.org/abs/2312.09168))
- **Cámara y matching**
  - GeoCalib ([arXiv 2409.06704](https://arxiv.org/abs/2409.06704))
  - AnyCalib ([arXiv 2503.12701](https://arxiv.org/abs/2503.12701))
  - Orient Anything ([arXiv 2412.18605](https://arxiv.org/abs/2412.18605))
  - XFeat ([arXiv 2404.19174](https://arxiv.org/abs/2404.19174))
  - RoMa v2 ([arXiv 2511.15706](https://arxiv.org/abs/2511.15706))
  - MatchAnything ([arXiv 2501.07556](https://arxiv.org/abs/2501.07556))
  - SEA-RAFT ([arXiv 2405.14793](https://arxiv.org/abs/2405.14793))
- **Segmentación y líneas**
  - EdgeTAM ([arXiv 2501.07256](https://arxiv.org/abs/2501.07256))
  - BiRefNet ([arXiv 2401.03407](https://arxiv.org/abs/2401.03407))
  - TEED ([arXiv 2308.06468](https://arxiv.org/abs/2308.06468))
  - DeepLSD ([arXiv 2212.07766](https://arxiv.org/abs/2212.07766))
- **Image-to-3D**
  - SAM 3D, con su benchmark SA-3DAO ([arXiv 2511.16624](https://arxiv.org/abs/2511.16624))
  - READMEs de [TRELLIS](https://github.com/microsoft/TRELLIS), [TRELLIS.2](https://github.com/microsoft/TRELLIS.2), [Hunyuan3D 2.0](https://github.com/Tencent-Hunyuan/Hunyuan3D-2), [Hunyuan3D 2.1](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1), [SF3D](https://github.com/Stability-AI/stable-fast-3d), [SPAR3D](https://github.com/Stability-AI/stable-point-aware-3d), [TripoSR](https://github.com/VAST-AI-Research/TripoSR) y [TripoSG](https://github.com/VAST-AI-Research/TripoSG), para los requisitos de hardware
- **VLM**
  - VDiff-Bench ([arXiv 2609.06245](https://arxiv.org/abs/2609.06245))
  - MissingBench-Verified ([arXiv 2607.18673](https://arxiv.org/abs/2607.18673))
  - Ficha de [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B)
  - Ficha de [Gemma 4](https://gemma.ai/models/gemma-4/model-card/)
  - Velocidades en Mac: [computingforgeeks](https://computingforgeeks.com/ollama-lm-studio-mlx-mac/) y [oMLX](https://omlx.ai/benchmarks/s3uxvxwy)
- **Métricas**
  - DreamSim, con el benchmark NIGHTS ([arXiv 2306.09344](https://arxiv.org/abs/2306.09344))
  - FLIP ([NVlabs/flip](https://github.com/NVlabs/flip))
  - ColorVideoVDP ([arXiv 2401.11485](https://arxiv.org/abs/2401.11485))
- **Denoising**
  - OIDN ([openimagedenoise.org](https://www.openimagedenoise.org/))
  - README de Jolteon, sección MetalRR ([wrong-nebula/jolteon](https://github.com/wrong-nebula/jolteon))
- **Licencias**
  - Los archivos `LICENSE` enlazados en la §1, y las fichas de Hugging Face de cada modelo, para la licencia de los pesos.

---

## Aplicado (15 de diciembre de 2026)

Los 5 cambios del resumen están en los skills, un commit por cambio:

1. **OIDN**: [`rendering-with-jolteon/scripts/oidn_denoise.py`](../.claude/skills/rendering-with-jolteon/scripts/oidn_denoise.py) denoisa el EXR de un render con `denoise="off"` y reproduce la exposición, el AgX y el dither de Jolteon (diferencia media con su PNG: 0,01 niveles de 255). Medido de nuevo en *parked* sobre los PNG finales, FLIP del objeto frente a 2048 spp: 16 spp 0,044 sin filtrar / 0,051 À-Trous / 0,035 OIDN; 64 spp 0,027 / 0,046 / 0,024; 256 spp 0,018 / 0,044 / 0,017. El albedo de Jolteon empeora en todas; el EXR solo trae `normal.Z`. El fondo sin objeto se deja sin filtrar (OIDN multiplicaba su FLIP por 4–5). Subfotogramas 4 × 4 spp: promediar y denoisar una vez 0,039, OIDN en cada uno 0,045, À-Trous en cada uno 0,055.
2. **Profundidad**: el valor por defecto de `depth_estimate.py` es ahora DA3MONO-LARGE (Apache-2.0): 4,12 % / 13,3° en las 4 vistas, frente a 4,62 % / 25,1° de DA-V2-Small y 4,13 % / 16,8° de DA-V2-Base (NC). DA-V2-Large queda tras `--non-commercial`.
3. **Máscara de la foto**: `matching-reference-photos/scripts/photo_mask.py` (SAM 2.1-tiny, umbral como respaldo); `quadrants.py` y `depth_compare.py` la leen con `--photo-mask`.
4. **Máscaras por pieza**: `matching-reference-photos/scripts/part_masks.py`, paso nuevo en el método 2 de §4e.
5. **FLIP**: `verifying-renders-before-delivery/scripts/flip_diff.py`, usado en la validación del denoiser, en la comparación con la versión anterior y en la prueba de grano (16 spp, dos semillas: 8,1 niveles sin filtrar, 3,3 À-Trous, 2,1 OIDN).

## Nano Banana 3 por ComfyUI: profundidad y normales (15 de diciembre de 2026)

Modelo remoto y de pago (Google Nano Banana 3, nodo de partner `GeminiNanoBanana3` de ComfyUI, con ComfyUI sin interfaz y la clave en `extra_data`). No es un modelo *edge*: va aquí porque se midió con el mismo banco que §2.1 (los 4 renders alineados, la misma Z verdadera del EXR, `fit_to`, el mismo error de profundidad y de normales). La entrada es cada `*_render.png` en RGB, rellenada por copia de bordes hasta un múltiplo de 32. Se pide la salida con ese mismo tamaño exacto (`custom`) y luego se recorta el relleno.

| | ara | parked | underside | landing | **Media** |
|---|---|---|---|---|---|
| DA3MONO-LARGE (valor por defecto) | 2,84 % / 12,1° | 4,75 / 12,4 | 3,82 / 15,5 | 5,08 / 13,2 | **4,12 % / 13,3°** |
| NB3, profundidad (1.ª pasada) | 1,40 / 6,3 | 0,84 / 6,3 | 2,47 / 9,1 | 1,48 / 6,8 | **1,55 % / 7,1°** |
| NB3, profundidad (2.ª pasada) | 1,72 / 6,1 | 0,94 / 5,7 | 1,39 / 8,3 | 1,60 / 7,1 | **1,41 % / 6,8°** |
| NB3, mapa de normales directo | 10,6° | 19,7° | 21,8° | 7,6° | **14,9°** |
| Deriva de NB3 en profundidad (IoU de la silueta / borde medio / p95) | 0,979 / 0,4 px / 1 px | 0,989 / 0,4 / 1 | 0,990 / 0,5 / 1 | 0,990 / 0,5 / 1 | desplazamiento óptimo (0, 0) en las 8 |

- **Prompt.** Se probaron tres redacciones en *ara*: «depth map, mismo encuadre» (1,40 % / 6,3°), «Z-depth pass de un render» (1,94 / 7,4) y «como Depth Anything, disparidad» (1,49 / 6,7). Se quedó la primera. El gris se lee como profundidad inversa; ajustarlo en profundidad lineal da peor resultado en 3 de 4 vistas.
- **Normales directas.** Peores que las derivadas de su propia profundidad, y el signo del rojo cambia entre vistas: rojo = +x en *ara* y *underside*, −x en *parked* y *landing*. El verde (= arriba) y el azul (= hacia la cámara) se mantienen. La convención se infirió probando las 16 combinaciones de signo y orden de ejes contra la verdad; solo una queda por debajo de 30°. Se comprobó sin verdad con la silueta (junto al borde, la normal apunta hacia fuera en la imagen), que elige la misma combinación en las 4 vistas.
- **Fotos (sin Z verdadera).** Profundidad de las fotos *ara* y *parked*: en *ara* la silueta coincide con la máscara SAM de la foto (IoU 0,976, borde medio 0,5 px). En *parked* también estima el suelo, así que no hay silueta que comparar. En `depth_compare.py`, sobre el tanque de *ara*, el suelo de error baja de 0,17 a 0,12 m (mediana), pero la salida es gris de 8 bits: una pieza que ocupa pocos niveles sale escalonada, y la franja pintada del tanque aparece como relieve.
- **Arcilla mate** (foto sin pintura ni marcas, misma geometría). Quita bien marcas y pintura. Deriva frente a la máscara SAM de la foto: *ara* IoU 0,968, borde medio 0,7 px, p95 2 px; *parked* IoU 0,979, borde medio 2,2 px, p95 15 px. El p95 viene de la cabina: el vidrio pasa a arcilla, el arco cambia y aparece una antena. No se probó con `fit_light.py`.
- **Tiempo y coste.** 12–24 s por llamada (33 s una vez), una llamada por imagen. ~0,08 USD por llamada según el *price badge* del nodo. En total se hicieron 27 llamadas.
- **Términos.** Comfy (ToS del 13 de mayo de 2026): los *inputs* y *outputs* son del cliente y Comfy no entrena con ellos; la tabla de proveedores marca a Google con licencia comercial confirmada en Cloud y en local. Google Cloud Service Specific Terms §20(a): el *Generated Output* es *Customer Data* y Google no reclama su propiedad. Ninguna cláusula prohíbe el uso comercial en un juego. La restricción §20(d) (servicios dirigidos a menores de 18) se refiere a usar el servicio dentro de ese tipo de servicio, no a herramientas de producción.
- **Aplicado.** Es una opción de `depth_estimate.py` (`--backend nano-banana-3` o `DEPTH_MODEL=nano-banana-3`, que `depth_compare.py` hereda), no el valor por defecto: cada llamada se paga, necesita ComfyUI y una clave, la imagen sale de la máquina, el resultado no es determinista (dos pasadas difieren entre 0,1 y 1,1 puntos) y en fotos no se puede puntuar. No se añadió ningún script de normales, porque sus normales directas pierden.
