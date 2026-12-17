# Lenguaje Numérico (nombre provisional: NUM)

Lenguaje de programación compilado donde cada comando es un número
(1 = imprimir, 2 = asignar, 3 = sumar...), pensado para que las IAs de
la empresa de software escriban programas cortos y sin ambigüedad.

## Cómo compilar y correr

```
./compilar programa.num -o programa
./programa
```

El compilador traduce los números a C y compila con gcc: el resultado es
un ejecutable nativo de Linux (ELF x86-64, ~16 KB), no un intérprete.

Modo interactivo: `./compilar --interactivo` (o `./compilar` sin
argumentos) — escribes comandos línea por línea y se ejecutan al
momento, con variables/funciones/imports persistentes entre líneas.

## Archivos

- `compilar` — comando listo para usar.
- `compilador.py` — el compilador (Python que genera C + gcc).
- `TABLA_E_INSTRUCCIONES.md` — tabla de comandos e instrucciones
  completas y autocontenidas para pegar a otra IA.
- `ejemplos/` — 22 programas probados (hola/suma, fibonacci recursivo,
  listas/texto/teclado, primos, lógica, gráficos, perceptrón IA,
  arreglos compactos, texto/entrenamiento, cuentas en texto,
  archivos/red, entrenamiento grande con Adam, agenda con
  clases/diccionario/módulo, excepciones, gráficos superpoderes,
  IA/datos en un paso, simulación, encriptación y seguridad de
  memoria, audio básico, beat de dembow sintetizado y
  fecha/JSON/librerías; `contactos.num` es el módulo que importa el
  ejemplo 13).
- `librerias/` — librerías estándar escritas en NUM que el comando
  `150` encuentra por nombre desde cualquier carpeta:
  `matematicas.num` (9001–9006), `texto.num` (9101–9104) y
  `estadistica.num` (9201–9206).
- `escala250-compacto.num` — prueba de escala: red de ~250M parámetros
  (100 → 2,427,184 → 3) con arreglos compactos; corre en ~3 s y ~1 GB.
  La misma prueba con listas (`escala250.num`) truena por memoria.

## El lenguaje en corto

- 173 comandos numerados (0–241, con huecos para crecer).
- Variables `v1`, `v2`...; números enteros y decimales; texto; listas.
- Si / si no, mientras, para, salir/saltar ciclo.
- Funciones numeradas con parámetros, retorno y recursión.
- Leer número y texto del teclado; aleatorio; potencia; raíz.
- Lógica 50–57: AND, OR, NOT, XOR, bits y corrimientos; también dentro
  de condiciones (`17 v1 50 v2` = si v1 Y v2).
- Gráficos 60–69: lienzo, fondo, color, píxel, línea, rectángulo y
  círculo (contorno o relleno), guardar imagen `.ppm`.
- IA 70–83: sigmoide, ReLU, tanh, producto punto, softmax, argmax,
  promedio, desviación, normalizar, ordenar, mezclar, neurona (81),
  matriz×vector, error cuadrático medio. Alcanza para entrenar una
  neurona/red pequeña con descenso de gradiente escrito en NUM.
- Arreglos compactos 90–99: float32 contiguos (4 bytes por número) para
  millones de pesos — crear, poner/sacar, largo, llenar con aleatorios
  o un valor, matriz plana×vector (95), ReLU de todo el arreglo (96) y
  conversión arreglo↔lista (97/98) para reusar softmax/argmax. Probado
  con ~250M parámetros: forward completo en ~3 s con ~1 GB de RAM.

## Límites conocidos (v1)

- Gráficos solo a archivo de imagen `.ppm` (sin ventana en vivo todavía).
- Audio solo a archivo WAV (sin reproducción en vivo: esta máquina no
  tiene bocinas). Se lee WAV PCM 8/16/24/32 y float32; MP3/FLAC no se
  leen ni se escriben todavía (convertir con ffmpeg fuera del lenguaje).
- La red (113) solo descarga con GET (http/https, sin tope de tamaño):
  no sube archivos ni hace POST todavía.
- Sin mensajes de error con número de línea (sí avisa qué comando falla).
- Clases simples con herencia sencilla (un solo padre): sin métodos
  especiales más allá del constructor `"crear"`, sin atributos de clase
  compartidos. Diccionarios y objetos se comparten al asignarlos (como
  en Python), con conteo de referencias: `117` sobre una copia no
  invalida las demás.
- Excepciones sin tipos: todo error es un mensaje de texto en `141`;
  `34`/`35` no se pueden usar dentro de un bloque `140`.
- Módulos: se comparten funciones y clases, no variables; cada número
  de función debe ser único entre programa y módulos.
- Memoria con conteo de referencias: textos, listas, compactos,
  diccionarios y objetos se liberan solos al reemplazarse o salir de la
  función. Lo que no se libera: estructuras cíclicas (una lista que se
  contiene a sí misma), las definiciones de clases (viven todo el
  programa) y un poco de memoria local cuando un error salta con `140`
  desde funciones anidadas. Nada de eso crece sin límite en ciclos
  normales (verificado: 200 mil vueltas creando texto+lista+compacto,
  11 MB de RAM).
- Los arreglos compactos guardan float32 (precisión simple): perfecto para
  pesos de redes, no para cuentas que necesiten muchos decimales exactos.
- La confianza que imprime una red entrenada (softmax) no está calibrada:
  con datos separables se va a ~100% aunque la frase sea ambigua.
- Solo compila para esta computadora (Linux x86-64).

- Texto, entrenamiento y cuentas 100–109: normalizar texto (100), buscar
  subcadena (101), paso de gradiente sobre compactos (102/103/105),
  sumar sesgos (104), arreglo desde texto (106) y guardar/cargar pesos
  en archivo (107/108) y sacar los pedazos de una cuenta de una
  frase (109; el cálculo lo hace el programa con 3/4/5/6).
  Con eso se entrenó a **María** (`habla6.num` /
  `./habla6`): clasificador de intenciones con 20 clases (las 19 de v5
  más cuentas/matemáticas) que además RESUELVE cuentas de verdad:
  el comando 109 saca los pedazos de la frase ("33 x 1", "cuanto es
  33 por 1", "100 entre 4", "tres por cuatro") y la función modular
  `cuenta` (22–25) calcula con 3/4/5/6 de izquierda a derecha, con
  división entre cero respondida sin tronar. Datos: frases mexicanas
  hechas a mano con variantes + 733 frases reales de MASSIVE es-ES
  (Amazon, CC BY 4.0; ver `FUENTES.md` e `importa-massive.py`; es
  español de España traducido, no mexicano). 3,348 entrenan + 593
  validan, red 520 → 96 ReLU → 20 softmax (~52k parámetros), backprop
  modular en NUM con funciones 22–25 y compactos 90–99, label
  smoothing y parada temprana por validación (mejores pesos época 50,
  parada en la 450). Accuracy en frases no vistas: 276/334 (82.6%;
  cuentas 10/10, identidad 10/10; la prueba incluye frases de
  internet tipo comando de asistente, más duras que la prueba
  solo-mexicana de v4: 107/112, 95.5%). Dataset en
  `datos-saludos.txt` + `validacion-saludos.txt`, prueba no vista en
  `prueba-saludos.txt`, generador en `genera-habla.py`, entrenamiento
  en `entrena-habla.num` (log `entrenamiento-v6.log`), pesos en
  `pesos-habla6-*.bin`; `arma-habla6.py` incrusta los pesos en
  `habla6.num` (ahí se cambia el nombre, `NOMBRE = "Maria"`).
  Versiones anteriores: `habla5` (19 clases), `habla4` (14),
  `habla3` (9), `habla2` (8).
## Fases siguientes

1. POST en red (113 hoy solo descarga con GET).
2. Ventana gráfica en vivo (hoy los gráficos van a archivo `.ppm`;
   esta máquina no tiene pantalla, así que quedó pendiente honesto).
3. Compilador auto-hospedado: que NUM se compile a sí mismo sin
   depender de Python. Es un proyecto grande aparte, no un comando más.
4. Salida para Android: compilar a APK desde el mismo lenguaje.
5. Nombre definitivo (lo elige el dueño; "NUM" es provisional).

- Músculos (2026-12-13): velocidad, archivos/red y entrenamiento grande.
  Compilación con `-O3` y varios hilos (OpenMP) en las operaciones
  compactas grandes (94/95/96/99/102/104/114/116; el resultado de 95 no
  cambia, cada fila se calcula en orden). Bandera `--rapido`
  (`-march=native -ffast-math`): notablemente más rápido, últimos
  decimales pueden cambiar. Benchmarks en esta máquina (~1.5 CPU
  compartidos): 250M parámetros 3.97 s → 3.10 s (hilos) → 1.80 s
  (`--rapido`); 1B parámetros 17.58 s → 15.89 s → 9.83 s. Ejemplos
  01–10 con salida idéntica en modo normal y `--rapido`.
  Archivos/red 110–113: leer/escribir/existe texto y descargar URL
  http/https (OpenSSL, verifica certificado, sigue redirecciones,
  sin tope de tamaño, respeta proxy del entorno (y `no_proxy`), nunca ejecuta lo
  descargado; errores en español). Ejemplo 11 verificado descargando
  https://example.com/ (577 caracteres).
  Entrenamiento grande 114–118: Adam sobre matriz/sesgos compactos
  (114/115), máscara ReLU (116), liberar variable (117) y pedazo de
  arreglo (118, para filas de datasets planos). Ejemplo 12: red
  256→1024→8 (270k parámetros) aprende de un maestro sintético,
  19–33/200 → 90–96/200 aciertos; ~100 s normal, ~21 s `--rapido`.
  Prueba extra `entrena-2m.num`: 512→4096→10 (2.1M parámetros),
  5 vueltas × 300 ejemplos en ~14 s `--rapido`, 19 → 35/200.
  La fuga de compactos temporales se mitigó: `96 v1 v1` ya no asigna
  memoria nueva y `117` libera variables; textos/listas siguen sin
  liberarse solos.

- Lo de Python 0.9 (2026-12-13): diccionarios, clases, excepciones y
  módulos. Diccionarios 120–127 (crear, poner, obtener con error
  atrapable si la clave no existe, existe, borrar, cuántas, claves y
  obtener con valor por defecto); se comparten al asignarlos.
  Clases/objetos 130–139 (definir, campos, métodos como funciones
  22–25 con el objeto como primer parámetro, crear con constructor
  `"crear"`, leer/escribir campos, llamar métodos, herencia simple
  con 137, es-de-clase 138 y nombre de clase 139). Excepciones
  140–143 (intentar/atrapar/lanzar/relanzar, con setjmp/longjmp en el
  runtime): los errores del runtime ya no tumban el programa si hay
  un 140 que los atrape — división entre cero (6/7 ahora es error, ya
  no da infinito), clave/campo/método inexistente, archivo que no
  existe, descarga fallida, índices y tamaños de compactos. Módulos
  150: importar otro .num (funciones y clases compartidas, variables
  no; código principal una sola vez; ciclo o archivo faltante = error
  al compilar). Ejemplos 13 (agenda: módulo contactos.num + clase con
  herencia + diccionario + excepción) y 14 (excepciones) verificados;
  ejemplos 01–11 con salida idéntica a la línea base en modo normal y
  `--rapido`, ejemplo 12 entrena igual (su salida varía por azar) y
  María (habla6) recompila y responde igual.

- Superpoderes (2026-12-13): los tres bloques recomendados por Gemini.
  Gráficos 160–167: Mandelbrot (160) y Julia (161) directos al lienzo
  con paletas (0 fuego, 1 océano, 2 arcoíris, 3 gris), relleno por
  inundación (162), degradados lineal (163) y radial (164), voltear
  (165), rotar 90° (166) y desenfoque (167); lienzo sin tope de tamaño.
  IA/datos 170–175: matmul general compacto con hilos (170; 1024³ en
  ~0.22 s normal, ~0.16 s `--rapido`), convolución 1D/2D válida
  (171/172), pooling máximo/promedio (173), cross-entropy (174) y MSE
  compacto (175). Simulación 180–185: paso de partículas con gravedad/
  fricción/rebote (180), Juego de la Vida (181), autómata elemental
  (182), magnitudes FFT potencia de 2 (183), evaluador de expresiones
  con precedencia y funciones (184) y suma de arreglo (185). Errores
  atrapables con 140 (sin lienzo, tamaños que no cuadran, FFT no
  potencia de 2, expresión mala, división entre cero). Ejemplos
  15 (gráficos), 16 (IA/datos) y 17 (simulación) verificados;
  ejemplos 01–11, 13 y 14 con salida idéntica a la línea base en modo
  normal y `--rapido`, ejemplo 12 entrena igual y María (habla6)
  responde igual. Límites: convolución sin padding ni stride, pooling
  sin traslape, FFT solo magnitudes, partículas sin
  colisiones entre ellas, Vida con bordes muertos.

- Encriptación y seguridad de memoria (2026-12-13): bloque 190–199 con
  OpenSSL. SHA-256 de texto/archivo (190/191), HMAC-SHA256 (192),
  aleatorios seguros del sistema en hex (193, CSPRNG, distinto del
  33/94 de simulación), cifrado autenticado de texto con contraseña
  (194: AES-256-GCM + PBKDF2-HMAC-SHA256 de 600000 vueltas, salt y
  nonce aleatorios, formato `NUM1:`+base64) y descifrado (195:
  contraseña mala o mensaje alterado = error atrapable con 140, nunca
  basura), comparación en tiempo constante (196), borrado seguro de
  variable (197), derivación de clave PBKDF2 en hex (198) y SHA-512
  (199). Las claves derivadas se borran de memoria al terminar.
  Ejemplo 18 verificado: SHA-256 de "abc" correcto, cifrar/descifrar
  ida y vuelta, clave mala y mensaje alterado atrapados.
  Seguridad de memoria: conteo de referencias en todos los valores con
  memoria (asignar comparte; 117 ya no invalida copias; doble
  liberación inofensiva), índices fuera de rango en listas/textos/
  compactos con error claro atrapable (antes el 28 regresaba 0 en
  silencio), tamaños validados antes de pedir memoria (dimensiones de
  matrices con desbordamiento comprobado), recursión con límite de 512
  funciones en su momento (error atrapable, no segfault), corrimientos
  de bits 0–63 validados, expresiones 184 con límite de anidamiento, gráficos con coordenadas
  recortadas al lienzo (líneas/rectángulos/círculos gigantes ya no
  ciclan fuera), relleno 162 con visitados, archivos/red con lecturas
  y escrituras comprobadas, y `"-" == 0` ya no es verdadero (eso
  escondía un índice fuera de rango en la función de cuentas).
  Ejemplo 19: 10 intentos de ruptura (índices negativos/gigantes,
  liberar compartido, doble liberación, uso tras liberar, tamaño
  absurdo, lista negativa, corrimiento absurdo, recursión infinita,
  clave inexistente) todos con error claro y el programa sigue.
  AddressSanitizer+UBSan: limpios (sin errores ni fugas) en ejemplos
  18, 19, 03, 10 y María; fugas acotadas conocidas en el 13 (registro
  de clases, ~2.3 KB) y el 14 (ruta de excepción, 56 bytes).
  Compatibilidad: ejemplos 01–17 con salida idéntica a la línea base en
  modo normal y `--rapido` (el 12 varía por azar de entrenamiento; el
  10 se ajustó porque dependía de que un índice fuera de rango diera 0
  en silencio y de que `"-" == 0`), y María (habla6) recompila y
  responde igual, incluido "5 entre 0".
  Límites honestos de entonces: el cifrado es de texto (sin bytes cero;
  archivos binarios completos todavía no, solo su hash con 191) y las
  estructuras cíclicas se fugan sin caerse.

- Audio nativo (2026-12-13): bloque 200–224 para producir música sin
  salir de NUM. Un buffer es un arreglo compacto de muestras float
  entrelazadas (mono o estéreo, sample rate configurable, 44100 típico).
  Generar: silencio (200), osciladores seno/cuadrada/sierra/ruido/
  triángulo (201), nota MIDI o nombre a Hz (202, "La4"/"Do#5"),
  envolvente ADSR (203), fade (204), mezclar golpes en una pista (205),
  ganancia (206) y normalizar (207). Efectos nativos en C: filtros paso
  bajo/alto biquad (208/209), delay con retroalimentación (210), reverb
  Schroeder (211, cuarto chico honesto, no plugin caro), distorsión tanh
  (212), tremolo (213), flanger (214) y texturizador entre tremolo y
  flanger con saturación suave (215, guiño al efecto del dueño, código
  propio sin copiar Lemon). Archivos/análisis: guardar WAV PCM 16-bit
  (216), leer WAV PCM 8/16/24/32 y float32 (217, incluido el formato
  extensible de ffmpeg), info del WAV (218), pico (219), RMS (220),
  duración (221), frecuencia dominante vía FFT (222), recortar (223) y
  concatenar (224). Errores atrapables con 140: archivo que no existe,
  formato no soportado (un MP3 da error claro), corte/frecuencia sobre
  la mitad del sample rate, buffer que no cuadra con los canales.
  Ejemplo 20 verificado: La4 = 440 Hz, dominante 440.085 Hz, WAV
  guardado y releído con el mismo pico. Ejemplo 21: beat de dembow a
  90 BPM, 2 compases, 5.6 s estéreo, todo sintetizado (kick seno grave,
  caja y hats de ruido con paso alto, bajo La-Fa-Do-Sol, melodía pluck
  en La menor con delay/reverb/texturizador), normalizado a pico 0.89
  (-1.0 dB, RMS 0.207): ni silencio ni saturado. El MP3 para el
  teléfono quedó en `~/workspace/your_files/num-beat-dembow.mp3`
  (convertido con ffmpeg; NUM solo escribe WAV).
  Compatibilidad: ejemplos 01–19 con salida idéntica a la línea base en
  modo normal y `--rapido` (el 12 varía por azar de entrenamiento) y
  María (habla6) responde igual.

- Lo esencial que faltaba, ligero (2026-12-13): solo 6 comandos nuevos
  (167 → 173), por la regla del dueño de no inflar el programa.
  Fecha/hora 230–233: timestamp con decimales (230), fecha legible
  local `"AAAA-MM-DD HH:MM:SS"` (231, con o sin timestamp), dormir
  segundos (232) y reloj monótono para medir duraciones (233).
  JSON 240–241: texto JSON → diccionario/lista/valores (240; objeto →
  diccionario, arreglo → lista, true/false → 1/0, null → texto vacío;
  JSON malo = error atrapable con la posición) y valor → texto JSON
  (241; diccionario/objeto → objeto, lista/compacto → arreglo).
  Conecta con red: `113` descarga y `240` convierte (verificado
  bajando un JSON real de jsonplaceholder.typicode.com). Límites:
  claves repetidas se quedan con la
  última, true/false/null no sobreviven la ida y vuelta como palabras.
  Modo interactivo `./compilar --interactivo` (o sin argumentos):
  comandos línea por línea con variables/funciones/imports
  persistentes; por detrás recompila todo lo escrito y muestra solo la
  salida nueva. Límites honestos: los efectos se repiten en cada paso,
  `9`/`10` no leen del teclado ahí y la línea que
  falla no se guarda. Con tubería no imprime letrero ni prompt.
  Librerías compartidas: `150` ahora también busca en `librerias/`
  junto al programa, en la `librerias/` del lenguaje y en
  `NUM_LIBRERIAS`; vienen tres escritas en NUM: `matematicas.num`
  (9001 factorial, 9002 es_primo, 9003 maximo, 9004 minimo, 9005 mcd,
  9006 fibonacci), `texto.num` (9101 invertir, 9102 repetir,
  9103 contar_vocales, 9104 empieza_con) y `estadistica.num`
  (9201 suma, 9202 promedio, 9203 minimo, 9204 maximo, 9205 mediana,
  9206 rango). Ejemplo 22 verificado (fecha, dormir medido, JSON de
  archivo ida y vuelta, librerías, JSON malo atrapado).
  Pendientes honestos: ventana gráfica en vivo (sin pantalla aquí) y
  compilador auto-hospedado (proyecto grande aparte).

- Sin límites artificiales (2026-12-13): se quitaron todos los topes
  duros del lenguaje. Lienzo, listas, compactos, diccionarios, textos,
  archivos (110), descargas (113), JSON (240/241), cifrado (194/195),
  aleatorios seguros (193), FFT (183), desenfoque (167, ahora separable:
  el costo no crece con el radio), fractal (160/161), generaciones
  (181/182), dormir (232), fechas (231), nombres de clase/campo/método
  y parámetros de audio (200–224) crecen hasta lo que aguante la RAM;
  si no cabe, error atrapable con 140, nunca segfault. El programa
  corre en un hilo con pila de 1 GB: recursión, expresiones 184, JSON
  e impresión de anidados aguantan hasta 100000 niveles (ese freno
  solo detiene la recursión/anidamiento infinito antes de agotar la
  pila, con error atrapable). Modo interactivo sin límite de tiempo
  por paso. Límites físicos que quedan: la RAM de la computadora, la
  pila de 1 GB, corrimientos de bits 0–63 (hardware, enteros de 64
  bits), el formato WAV RIFF (~4 GB de audio al guardar con 216),
  tamaños que quepan en un int donde el formato lo exige (lista,
  lienzo por lado) y el freno contra ciclos infinitos de
  redirecciones HTTP (100). Verificado: lienzo 6000×4000 con
  desenfoque radio 100, recursión de 5000 niveles, FFT de 2097152,
  JSON y expresión anidados 5000 niveles, lista y compacto→lista de
  20 millones, archivo/descarga/cifrado de 70 MB, audio de 4000 s,
  clase con nombre de 505 letras, Vida con 200000 generaciones;
  ejemplos 01–22 con la misma salida (salvo azar de entrenamiento/
  cifrado, la fecha y los mensajes de error que ya no citan topes) y
  María (habla6) responde igual.
