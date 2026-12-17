# Pólarys

Creado por NexoCodeMX.

Lenguaje de programación compilado donde cada comando es un número
(1 = imprimir, 2 = asignar, 3 = sumar...), pensado para que las IAs
escriban programas cortos y sin ambigüedad. La extensión de los
programas se mantiene `.num`.

## Cómo compilar y correr

```
./compilar programa.num -o programa
./programa
```

El compilador traduce los números a C y compila con gcc: el resultado
es un ejecutable nativo de Linux (ELF x86-64), no un intérprete.

Modo interactivo: `./compilar --interactivo` (o `./compilar` sin
argumentos) — escribes comandos línea por línea y se ejecutan al
momento, con variables/funciones/imports persistentes entre líneas.

## Archivos en este repositorio

- `compilar` — comando listo para usar.
- `compilador.py` — el compilador (Python que genera C + gcc).
- `TABLA_E_INSTRUCCIONES.md` — guía completa de Pólarys: tabla de
  comandos e instrucciones autocontenidas para pegar a otra IA.
- `ejemplos/` — programas de prueba incluidos en este repo:
  `01-hola-suma.num`, `02-fibonacci.num`, `03-listas-texto.num` y
  `22-fecha-json-librerias.num`.
- `librerias/` — librerías estándar escritas en el lenguaje que el
  comando `150` encuentra por nombre: `matematicas.num` (9001–9006),
  `texto.num` (9101–9104) y `estadistica.num` (9201–9206).

## El lenguaje en corto

- 182 comandos numerados (0–258, con huecos para crecer).
- Variables `v1`, `v2`...; números enteros y decimales; texto; listas.
- Si / si no, mientras, para, salir/saltar ciclo.
- Funciones numeradas con parámetros, retorno y recursión.
- Leer número y texto del teclado; aleatorio; potencia; raíz.
- Lógica 50–57, gráficos 60–69 (imagen `.ppm`), IA 70–83, arreglos
  compactos 90–99, texto/entrenamiento/cuentas 100–109, archivos y
  red 110–118, diccionarios/clases/excepciones/módulos 120–150,
  superpoderes 160–185, encriptación 190–199, audio 200–224,
  fecha/hora 230–233, JSON 240–241 y red-firma 250–258.
  El detalle completo está en `TABLA_E_INSTRUCCIONES.md`.

## Límites conocidos

- Gráficos solo a archivo de imagen `.ppm` (sin ventana en vivo todavía).
- Audio solo a archivo WAV (sin reproducción en vivo).
- La red (113) solo descarga con GET (http/https): no sube archivos
  ni hace POST todavía.
- Sin mensajes de error con número de línea (sí avisa qué comando falla).
- Solo compila de forma nativa para Linux x86-64 desde esta máquina.

## Siguiente paso sugerido

Pegar `TABLA_E_INSTRUCCIONES.md` a otra IA y pedirle un programa en
Pólarys; compilarlo aquí y corregir con la salida real.
