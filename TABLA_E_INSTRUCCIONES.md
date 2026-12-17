# Pólarys — Instrucciones completas para programar

Copia y pega TODO este documento a otra IA y pídele que escriba un programa.
Con solo estas instrucciones debe poder hacerlo sin preguntar nada.

---

## Qué es

Pólarys es un lenguaje de programación compilado donde **cada comando es un número**.
No hay palabras clave. El programa se guarda en un archivo `.num` y se compila
a un ejecutable nativo.

## Reglas de sintaxis (obligatorias)

1. **Una instrucción por línea.** La línea empieza con el número del comando,
   seguido de sus operandos separados por espacios.
2. **Variables:** se escriben `v1`, `v2`, `v3`... (la letra v + un número).
   No hay que declararlas; valen 0 al inicio. Puedes usar las que necesites.
3. **Números literales:** se escriben tal cual: `5`, `-3`, `3.14`.
4. **Texto:** entre comillas dobles: `"Hola mundo"`. Dentro puedes usar
   `\n` (salto de línea), `\t`, `\"`.
5. **Comentarios:** una línea que empieza con `#` se ignora.
6. Las líneas vacías se ignoran.
7. **Todo bloque se cierra con `19`**: el `17` (si), el `20` (mientras), el
   `21` (para) y el `140` (intentar) se cierran SIEMPRE con una línea `19`.
8. El programa termina con `0` (opcional, pero recomendado).
9. Las operaciones NO se escriben como `v1 + v2`. Cada operación es una
   instrucción que guarda el resultado en una variable:
   `3 v1 v2 v3` significa "v1 = v2 + v3".

## Tabla de comandos

### Imprimir y leer
| Comando | Uso | Significado |
|---|---|---|
| 1 | `1 valor` | Imprimir valor y saltar de línea |
| 8 | `8 valor` | Imprimir valor SIN saltar de línea |
| 9 | `9 vX` | Leer un número del teclado y guardarlo en vX |
| 10 | `10 vX` | Leer una línea de texto del teclado y guardarla en vX |

### Asignar y calcular (el resultado siempre va en la primera variable)
| Comando | Uso | Significado |
|---|---|---|
| 2 | `2 vX valor` | vX = valor |
| 3 | `3 vX a b` | vX = a + b |
| 4 | `4 vX a b` | vX = a − b |
| 5 | `5 vX a b` | vX = a × b |
| 6 | `6 vX a b` | vX = a ÷ b |
| 7 | `7 vX a b` | vX = resto de a ÷ b (módulo) |
| 39 | `39 vX a` | vX = valor absoluto de a |
| 40 | `40 vX a b` | vX = a elevado a la b |
| 41 | `41 vX a` | vX = raíz cuadrada de a |
| 33 | `33 vX max` | vX = número aleatorio entre 0 y max−1 |

### Comparar (guardan 1 si es verdad, 0 si no)
| Comando | Uso | Significado |
|---|---|---|
| 11 | `11 vX a b` | vX = 1 si a es igual a b |
| 12 | `12 vX a b` | vX = 1 si a es distinto de b |
| 13 | `13 vX a b` | vX = 1 si a es menor que b |
| 14 | `14 vX a b` | vX = 1 si a es mayor que b |
| 15 | `15 vX a b` | vX = 1 si a es menor o igual que b |
| 16 | `16 vX a b` | vX = 1 si a es mayor o igual que b |

### Decisiones y ciclos
| Comando | Uso | Significado |
|---|---|---|
| 17 | `17 a comparacion b` | SI se cumple, ejecutar lo que sigue hasta el `19`. La comparación es un número del 11 al 16. Ejemplo: `17 v1 13 10` = "si v1 < 10" |
| 18 | `18` | SI NO (va dentro de un 17, antes del 19) |
| 20 | `20 a comparacion b` | MIENTRAS se cumpla, repetir hasta el `19`. Ejemplo: `20 v1 12 0` = "mientras v1 != 0" |
| 21 | `21 vX desde hasta` | PARA: vX va desde "desde" hasta "hasta", de 1 en 1, incluyendo ambos. Repetir hasta el `19` |
| 19 | `19` | Fin del bloque (cierra 17, 20 o 21) |
| 34 | `34` | Salir del ciclo ahora mismo (break) |
| 35 | `35` | Saltar a la siguiente vuelta del ciclo (continue) |

### Funciones (también numeradas)
| Comando | Uso | Significado |
|---|---|---|
| 22 | `22 numeroFuncion v1 v2...` | Empezar a definir la función con ese número. Los v1, v2... son sus parámetros |
| 23 | `23 valor` | Devolver ese valor y salir de la función |
| 24 | `24` | Fin de la definición de la función |
| 25 | `25 vX numeroFuncion argumentos...` | Llamar la función y guardar lo que devuelve en vX |

Reglas de funciones:
- Se definen FUERA del programa principal (antes o después, da igual).
- Las variables dentro de una función son suyas, no mezclan con las de fuera.
- Una función puede llamarse a sí misma (recursión).
- Ejemplo: función 1 que duplica: 
  ```
  22 1 v1
  5 v2 v1 2
  23 v2
  24
  ```
  Y se usa así: `25 v5 1 21` → v5 vale 42.

### Listas y texto
| Comando | Uso | Significado |
|---|---|---|
| 26 | `26 vX tamano` | Crear lista de ese tamaño (llena de ceros) en vX |
| 27 | `27 vX indice valor` | Guardar valor en la posición "indice" de la lista vX (la primera posición es 0) |
| 28 | `28 vX lista indice` | vX = elemento en esa posición (también sirve para sacar una letra de un texto) |
| 29 | `29 vX listaOTexto` | vX = cuántos elementos tiene la lista, o cuántas letras tiene el texto |
| 42 | `42 vX valor` | Agregar valor al final de la lista vX |
| 30 | `30 vX a b` | vX = texto a pegado con texto b (si a o b es número, se convierte a texto) |

### Lógica (guardan 1 si es verdad, 0 si no)
| Comando | Uso | Significado |
|---|---|---|
| 50 | `50 vX a b` | vX = 1 si a Y b son verdad (AND) |
| 51 | `51 vX a b` | vX = 1 si a O b es verdad (OR) |
| 52 | `52 vX a` | vX = 1 si a es falso (NOT) |
| 53 | `53 vX a b` | vX = 1 si solo uno de a, b es verdad (XOR) |
| 54 | `54 vX a b` | vX = a AND b bit a bit (ej: 12 y 10 → 8) |
| 55 | `55 vX a b` | vX = a OR b bit a bit (ej: 12 o 3 → 15) |
| 56 | `56 vX a b` | vX = a corrido b bits a la izquierda (1 << 4 = 16) |
| 57 | `57 vX a b` | vX = a corrido b bits a la derecha (64 >> 2 = 16) |

La lógica también sirve dentro de `17` y `20`: `17 v1 50 v2` significa
"si v1 Y v2". Igual con `51` (O) y `53` (XOR).

### Gráficos (dibujar y guardar imagen)
Primero se crea el lienzo con `60`, se pinta el fondo con `68`, se elige
color con `61` y se dibuja. Al final `69` guarda la imagen como archivo
`.ppm` (se abre en cualquier visor). Coordenadas: (0,0) es la esquina
superior izquierda; x crece a la derecha, y crece hacia abajo.
Colores: rojo, verde, azul, cada uno de 0 a 255.

| Comando | Uso | Significado |
|---|---|---|
| 60 | `60 ancho alto` | Crear lienzo de ese tamaño en píxeles |
| 68 | `68 r g b` | Pintar todo el fondo de ese color |
| 61 | `61 r g b` | Elegir el color para dibujar |
| 62 | `62 x y` | Dibujar un píxel |
| 63 | `63 x1 y1 x2 y2` | Dibujar una línea |
| 64 | `64 x y ancho alto` | Rectángulo solo contorno |
| 65 | `65 x y ancho alto` | Rectángulo relleno |
| 66 | `66 cx cy radio` | Círculo solo contorno |
| 67 | `67 cx cy radio` | Círculo relleno |
| 69 | `69 "archivo.ppm"` | Guardar la imagen en ese archivo |

### IA especial (redes neuronales y datos)
| Comando | Uso | Significado |
|---|---|---|
| 70 | `70 vX a` | vX = sigmoide de a (entre 0 y 1) |
| 71 | `71 vX a` | vX = ReLU de a (a si es positivo, 0 si no) |
| 72 | `72 vX a` | vX = tanh de a (entre -1 y 1) |
| 73 | `73 vX listaA listaB` | vX = producto punto de las dos listas |
| 74 | `74 vX lista` | vX = softmax de la lista (probabilidades que suman 1) |
| 75 | `75 vX lista` | vX = posición del número mayor de la lista |
| 76 | `76 vX lista` | vX = promedio de la lista |
| 77 | `77 vX lista` | vX = desviación estándar de la lista |
| 78 | `78 vX lista` | vX = lista normalizada (promedio 0, desviación 1) |
| 79 | `79 vX lista` | vX = lista ordenada de menor a mayor |
| 80 | `80 vX lista` | vX = lista mezclada al azar |
| 81 | `81 vX pesos entradas sesgo` | vX = neurona: sigmoide(pesos·entradas + sesgo). pesos y entradas son listas |
| 82 | `82 vX matriz vector` | vX = matriz × vector (matriz = lista de listas) |
| 83 | `83 vX listaA listaB` | vX = error cuadrático medio entre las dos listas |

Con esto se puede entrenar una neurona: repetir muchas veces
calcular salida con `70` u `81`, medir el error y ajustar los pesos
un poquito cada vuelta (descenso de gradiente).

### Arreglos compactos (millones de números, poca memoria)
Una lista guarda cada número en una caja grande; un **arreglo compacto**
guarda solo los números pegados (4 bytes cada uno). Para redes grandes
(millones de pesos) usa arreglos compactos: 250 millones de pesos ocupan
~1 GB en compacto y NO caben en listas. Los números guardados son
decimales de precisión simple (float32): sobra para pesos de una red.

| Comando | Uso | Significado |
|---|---|---|
| 90 | `90 vX tamano` | Crear arreglo compacto de ese tamaño (lleno de ceros) en vX |
| 91 | `91 vX indice valor` | Guardar valor en la posición "indice" del arreglo vX (la primera posición es 0) |
| 92 | `92 vX arreglo indice` | vX = número en esa posición del arreglo compacto |
| 93 | `93 vX arreglo` | vX = cuántos números tiene el arreglo compacto |
| 94 | `94 vX minimo maximo` | Llenar TODO el arreglo vX con aleatorios entre minimo y maximo (rápido, sin ciclo) |
| 95 | `95 vX matriz filas columnas vector` | vX = matriz × vector. La matriz es un arreglo compacto plano de filas×columnas (fila por fila); el vector es arreglo compacto o lista de "columnas" números; el resultado es arreglo compacto de "filas" números |
| 96 | `96 vX arreglo` | vX = ReLU de todo el arreglo (negativos → 0). Puede ser la misma variable: `96 v1 v1` |
| 97 | `97 vX arreglo` | vX = el arreglo compacto convertido a lista (para usar `74` softmax o `75` argmax con resultados chicos) |
| 98 | `98 vX lista` | vX = la lista convertida a arreglo compacto |
| 99 | `99 vX valor` | Llenar TODO el arreglo vX con ese valor |

Reglas de arreglos compactos:
- Una matriz se guarda PLANA: una matriz de 2 filas × 3 columnas
  `[[1,2,3],[4,5,6]]` es un arreglo de 6 números `[1,2,3,4,5,6]`, y se
  multiplica con `95 vX matriz 2 3 vector`.
- Para inicializar pesos usa `94` (aleatorios), NO un ciclo con `91`
  número por número: con millones de pesos el ciclo tarda muchísimo más.
- Imprimir un arreglo compacto chico (hasta 32 números) lo muestra como
  lista; uno grande imprime `[arreglo compacto de N numeros]`.
- Si el índice se sale del arreglo, o los tamaños de `95` no cuadran,
  el programa se detiene con un error en español que dice qué pasó.
- Un forward completo de red grande: `95` (matriz×vector), `96` (ReLU),
  `95` otra vez, y al final `97` + `74` + `75` para softmax y clase.

### Texto, entrenamiento de redes y cuentas (100–109)
Para que una red entienda frases: primero se normaliza el texto con `100`
(minúsculas, sin acentos ni signos) y se buscan palabras o pedazos de
frase con `101` (bolsa de palabras). El paso de gradiente (backprop)
sobre arreglos compactos se hace con `102`–`105`, y los pesos entrenados
se guardan/cargan con `107`/`108` o se incrustan con `106`.
Y con `109` se saca una cuenta de una frase en texto libre.

| Comando | Uso | Significado |
|---|---|---|
| 100 | `100 vX texto` | vX = texto normalizado: minúsculas, sin acentos (á→a, ñ→n), sin signos, espacios simples. `"¡Órale, QUÉ onda!"` → `"orale que onda"` |
| 101 | `101 vX texto subcadena` | vX = 1 si el texto contiene la subcadena, 0 si no |
| 102 | `102 matriz filas columnas delta vector tasa` | Paso de gradiente: matriz[i][j] −= tasa × delta[i] × vector[j]. La matriz es compacta plana y se modifica en el lugar |
| 103 | `103 vX matriz filas columnas delta` | vX = matriz transpuesta × delta (propagar el error a la capa anterior) |
| 104 | `104 vX otroVector` | vX += otroVector, elemento a elemento, en el mismo arreglo (para sumar sesgos) |
| 105 | `105 sesgos delta tasa` | Paso de gradiente de sesgos: sesgos[i] −= tasa × delta[i] |
| 106 | `106 vX "1.5,-0.3,2"` | vX = arreglo compacto creado desde texto con números separados por comas (incrustar pesos entrenados sin miles de líneas `91`) |
| 107 | `107 arreglo "archivo"` | Guardar el arreglo compacto en un archivo binario |
| 108 | `108 vX "archivo"` | Cargar un arreglo compacto guardado con `107` |
| 109 | `109 vX texto` | vX = pedazos de la cuenta que haya en el texto, como lista `[1, numero, "operador", numero, ...]`, o `[0]` si no hay cuenta. Entiende `33 x 1`, `cuanto es 5 mas 3`, `100 entre 4`, `7*8`, `tres por cuatro`, decimales con `.` o `,`. NO calcula: el programa calcula con `3`/`4`/`5`/`6` |

Reglas:
- En `102`/`103`, delta debe tener "filas" números y vector, "columnas".
  Delta y vector pueden ser arreglo compacto o lista.
- Un paso de entrenamiento completo: `95` + `104` (sesgos) + `96` (ReLU)
  + `95` + `104`, luego `97` + `74` (softmax), delta = probabilidades −
  objetivo, `103` para el error de la capa oculta (con máscara ReLU:
  donde la activación fue 0, el gradiente es 0), y `102`/`105` para
  actualizar pesos y sesgos.
- Para bolsa de palabras conviene buscar con espacios alrededor en
  palabras cortas: buscar `" si "` no se dispara dentro de `"adios"`.
  Rodea la frase normalizada con un espacio al inicio y al final.
- `109` regresa los pedazos en orden: `[1, 33, "*", 1]` para
  `"cuanto es 33 x 1"`. Los operadores salen como texto `"+"`, `"-"`,
  `"*"` o `"/"` (las palabras mas/menos/por/veces/entre y la `x` entre
  números se convierten a esos símbolos). Puede haber cadena:
  `"2 + 3 x 4"` → `[1, 2, "+", 3, "*", 4]`. Sin paréntesis ni
  precedencia: si calculas de izquierda a derecha, `2 + 3 x 4` da 20.
  Números en palabra: cero a cien y mil, con "treinta y cinco".
  Revisa división entre cero antes de usar `6`.

### Archivos, red y entrenamiento grande (110–118)
Leer y escribir archivos de texto, descargar de internet y entrenar
redes grandes con Adam sobre arreglos compactos, sin listas de pesos.

| Comando | Uso | Significado |
|---|---|---|
| 110 | `110 vX "archivo"` | vX = contenido del archivo de texto (sin tope de tamaño: el límite es la RAM). Si no existe, el programa se detiene con error en español |
| 111 | `111 "archivo" texto` | Escribir texto en el archivo (sobrescribe si ya existe) |
| 112 | `112 vX "archivo"` | vX = 1 si el archivo existe, 0 si no |
| 113 | `113 vX "https://..."` | vX = contenido descargado de la URL (GET http o https, sigue redirecciones, sin tope de tamaño (el límite es la RAM), verifica el certificado en https). Nunca ejecuta lo descargado. Si falla (sin internet, 404, URL mala), se detiene con error en español |
| 114 | `114 matriz filas columnas delta vector tasa m v paso` | Paso **Adam** sobre la matriz compacta plana: m y v son arreglos compactos del mismo tamaño que la matriz (momentos, empiezan en ceros con `90`), paso es el número de paso empezando en 1 |
| 115 | `115 sesgos delta tasa m v paso` | Paso Adam sobre los sesgos (m y v del mismo tamaño que sesgos) |
| 116 | `116 delta activaciones` | Máscara ReLU en el lugar: donde la activación fue 0, el delta se vuelve 0 |
| 117 | `117 vX` | Liberar la memoria de vX y dejarla en 0 (útil en entrenamientos largos) |
| 118 | `118 vX arreglo desde tamano` | vX = copia de un pedazo del arreglo compacto (ej. una fila de un dataset plano) |

Reglas:
- Entrenar una capa densa completa: `95`+`104`+`96` (forward), `95`+`104`,
  `97`+`74` (softmax), delta = probabilidades − objetivo, `103` (error a la
  capa anterior) + `116` (máscara ReLU), y `114`/`115` (Adam) o
  `102`/`105` (gradiente simple). Calcula el error con `103` ANTES de
  actualizar la matriz de salida con `114`.
- Adam suele aprender más rápido que el gradiente simple (`102`): tasa
  típica 0.001–0.01. Los momentos m y v ocupan 2 arreglos extra del tamaño
  de los pesos.
- Para entrenar rápido compila con `./compilar programa.num --rapido`:
  usa todos los núcleos y optimización máxima (puede cambiar los últimos
  decimales). Sin `--rapido`, los resultados son los de siempre y las
  operaciones grandes (95/96/102/114...) igual usan varios hilos.
- `113` solo descarga (GET): no sube nada, no manda contraseñas y no
  ejecuta lo que baja. Respeta el proxy del entorno si existe
  (`http_proxy`/`https_proxy`).



### Diccionarios (120–127): datos guardados con nombre
Un diccionario guarda valores por clave de texto, como una agenda:
buscas por nombre y te da el dato. Asignar un diccionario a otra
variable comparte el mismo diccionario (como en Python).

| Comando | Uso | Significado |
|---|---|---|
| 120 | `120 vX` | Crear diccionario vacío en vX |
| 121 | `121 vX "clave" valor` | Guardar valor con esa clave (si ya existe, se reemplaza) |
| 122 | `122 vX diccionario "clave"` | vX = valor de esa clave. Si la clave no existe, ERROR (atrapable con 140) |
| 123 | `123 vX diccionario "clave"` | vX = 1 si la clave existe, 0 si no |
| 124 | `124 vX "clave"` | Borrar esa clave. Si no existe, ERROR (atrapable con 140) |
| 125 | `125 vX diccionario` | vX = cuántas claves tiene (también sirve `29`) |
| 126 | `126 vX diccionario` | vX = lista con las claves, en orden de llegada |
| 127 | `127 vX diccionario "clave" defecto` | vX = valor de la clave, o el valor por defecto si no existe (sin error) |

Imprimir un diccionario lo muestra como `{nombre: Ana, edad: 30}`.

### Clases y objetos (130–139): moldes con campos y métodos
Una clase es un molde: declara sus campos (datos) y métodos (acciones).
Los métodos son funciones normales (22–25) cuyo **primer parámetro es el
objeto**. Si la clase tiene un método llamado `"crear"`, el comando 133
lo llama al crear el objeto, pasándole los argumentos extra (constructor).

| Comando | Uso | Significado |
|---|---|---|
| 130 | `130 vX "Nombre"` | Definir la clase (o regresar la que ya existe con ese nombre, ej. la de un módulo importado, sin borrarla) |
| 131 | `131 vClase "campo"` | Agregar un campo a la clase (nace valiendo 0) |
| 132 | `132 vClase "metodo" numeroFuncion` | Agregar un método: nombre → número de función |
| 133 | `133 vX vClase [argumentos...]` | Crear un objeto de esa clase. Si hay método `"crear"`, se llama con el objeto y los argumentos |
| 134 | `134 vX objeto "campo"` | vX = valor del campo. Si el campo no existe, ERROR (atrapable con 140) |
| 135 | `135 objeto "campo" valor` | Guardar valor en el campo (si el campo es nuevo, se agrega, como en Python) |
| 136 | `136 vX objeto "metodo" [argumentos...]` | Llamar el método y guardar lo que devuelve en vX. El objeto va solo como primer parámetro |
| 137 | `137 vHija vPadre` | Herencia: la clase hija hereda campos y métodos de la padre |
| 138 | `138 vX objeto "Clase"` | vX = 1 si el objeto es de esa clase o de una hija de ella |
| 139 | `139 vX objeto` | vX = nombre de la clase del objeto (texto) |

Reglas:
- Define la clase completa (campos y métodos) antes de crear objetos.
- Un método se escribe como función común: `22 11 v1` donde v1 es el
  objeto; adentro se usa `134`/`135` para sus campos.
- Asignar un objeto a otra variable comparte el mismo objeto.
- Imprimir un objeto lo muestra como `<Contacto {nombre: Ana}>`.

### Excepciones (140–143): atrapar errores sin que el programa se caiga
El bloque `140` intenta ejecutar lo que sigue; si algo falla, salta al
`141` con el mensaje de error en la variable, y el programa sigue.
Se atrapan: división entre cero (`6`/`7`), clave que no existe (`122`),
campo o método que no existe (`134`/`136`), archivo que no existe
(`110`), descarga fallida (`113`), índices fuera de arreglo compacto,
tamaños que no cuadran, y cualquier error del runtime. Sin `140`, un
error detiene el programa con su mensaje, como siempre.

| Comando | Uso | Significado |
|---|---|---|
| 140 | `140` | Intentar: empieza el bloque que puede fallar |
| 141 | `141 vError` | Atrapar: si hubo error, vError = mensaje y se ejecuta lo que sigue hasta el `19`. Sin error, se salta |
| 142 | `142 "mensaje"` | Lanzar un error propio con ese mensaje |
| 143 | `143` | Relanzar el último error atrapado (para que lo atrape un bloque de afuera) |
| 19 | `19` | Cierra el bloque 140/141 |

Reglas:
- `34`/`35` (salir/saltar ciclo) NO se pueden usar dentro de un `140`;
  usa una variable bandera.
- Devolver con `23` dentro de un `140` sí se puede.
- Los bloques se pueden anidar: un error no atrapado adentro sube al
  `140` de afuera, y si nadie lo atrapa, el programa se detiene.

### Módulos (150): importar otro archivo .num
| Comando | Uso | Significado |
|---|---|---|
| 150 | `150 "archivo.num"` | Importar un módulo: trae sus funciones (y clases) y ejecuta su código principal una sola vez, en ese punto |

Reglas:
- La ruta se busca, en orden: junto al archivo que importa, en la
  carpeta actual, en `librerias/` junto al programa, en la carpeta
  `librerias/` del lenguaje y en las carpetas de la variable de
  entorno `NUM_LIBRERIAS` (separadas con `:`). Así las librerías
  estándar se importan por nombre, desde cualquier carpeta:
  `150 "matematicas.num"`.
- Librerías estándar que ya vienen en `librerias/`:
  - `matematicas.num`: 9001 factorial, 9002 es_primo, 9003 maximo,
    9004 minimo, 9005 mcd, 9006 fibonacci.
  - `texto.num`: 9101 invertir, 9102 repetir, 9103 contar_vocales,
    9104 empieza_con.
  - `estadistica.num`: 9201 suma, 9202 promedio, 9203 minimo,
    9204 maximo, 9205 mediana, 9206 rango (sobre listas).
  Se llaman como cualquier función: `25 vX 9001 5`. Esos números de
  función quedan ocupados al importarlas. Para agregar la tuya, deja
  tu archivo `.num` en `librerias/` (o en una carpeta de
  `NUM_LIBRERIAS`) y usa números de función altos que no choquen.
- Importar dos veces el mismo archivo NO lo ejecuta dos veces.
- Un ciclo de imports (a importa b, b importa a) es error al compilar,
  igual que importar un archivo que no existe.
- Se comparten las **funciones y clases**; las **variables** del módulo
  son suyas y no se ven desde fuera. Para usar una clase definida en un
  módulo, pídela con `130 vX "Nombre"` (regresa la misma, sin borrarla).
- Cada número de función debe ser único entre el programa y sus módulos:
  si dos archivos definen la función 5, es error al compilar.
- El `150` va fuera de las funciones.


### Gráficos superpoderes (160–167)
Escenas complejas en una sola instrucción sobre el lienzo creado con `60`
(sin tope de tamaño: el límite es la RAM). Todos necesitan lienzo: sin `60` antes, error atrapable
con `140`.

| Comando | Uso | Significado |
|---|---|---|
| 160 | `160 iteraciones paleta` | Pintar el fractal de **Mandelbrot** en todo el lienzo. Iteraciones las que quieras. Paleta: 0 fuego, 1 océano, 2 arcoíris, 3 gris. El interior sale negro |
| 161 | `161 iteraciones paleta parteReal parteImaginaria` | Pintar el fractal de **Julia** con esa constante (ej. `-0.7 0.27015`) |
| 162 | `162 x y` | **Relleno por inundación**: rellena la región del mismo color que el punto (x,y) con el color actual elegido con `61` |
| 163 | `163 x1 y1 x2 y2 r1 g1 b1 r2 g2 b2` | **Degradado lineal** en todo el lienzo: color1 en el punto (x1,y1), color2 en (x2,y2), mezcla suave entre ambos |
| 164 | `164 cx cy radio r1 g1 b1 r2 g2 b2` | **Degradado radial**: color1 en el centro (cx,cy), color2 a "radio" píxeles o más |
| 165 | `165 modo` | **Voltear** el lienzo: 0 horizontal (espejo), 1 vertical, 2 ambos |
| 166 | `166 sentido` | **Rotar 90°**: 1 horario, -1 antihorario. El lienzo cambia de tamaño (ancho↔alto) |
| 167 | `167 radio` | **Desenfoque** de caja con ese radio (el que quieras; el costo no crece con el radio) |

### IA y datos en un paso (170–175)
Sobre arreglos compactos planos (como `95`). Tamaños que no cuadran =
error atrapable con `140`.

| Comando | Uso | Significado |
|---|---|---|
| 170 | `170 vX A m k B n` | **Matmul**: vX = A(m×k) × B(k×n), resultado plano m×n. Con varios hilos |
| 171 | `171 vX datos kernel` | **Convolución 1D** válida: salida de `largo(datos)-largo(kernel)+1` números |
| 172 | `172 vX datos alto ancho kernel k` | **Convolución 2D** válida con kernel cuadrado k×k: salida plana `(alto-k+1)×(ancho-k+1)` |
| 173 | `173 vX datos alto ancho tamano modo` | **Pooling 2D** sin traslape: modo 0 máximo, 1 promedio. Salida plana `(alto/tamano)×(ancho/tamano)` |
| 174 | `174 vX prediccion objetivo` | **Cross-entropy**: −Σ objetivo·log(predicción). Predicción y objetivo: compacto o lista del mismo tamaño |
| 175 | `175 vX a b` | **MSE** entre dos vectores compactos o listas del mismo tamaño |

### Simulación y cosas locas (180–185)
| Comando | Uso | Significado |
|---|---|---|
| 180 | `180 vX dt gravedad friccion rebote ancho alto` | **Paso de partículas** en el lugar: vX guarda `[x,y,vx,vy]` por partícula. Aplica gravedad, fricción y rebote en las paredes de la caja ancho×alto. dt > 0, rebote 0 (se pega) a 1 (rebota igual) |
| 181 | `181 vX ancho alto generaciones` | **Juego de la Vida** en el lugar: cuadrícula plana ancho×alto de 0/1, avanza esas generaciones. Bordes muertos |
| 182 | `182 vX regla generaciones` | **Autómata elemental 1D** en el lugar: regla 0–255 (ej. 30, 90, 110), bordes envueltos |
| 183 | `183 vX arreglo` | **FFT**: vX = magnitudes de frecuencia, `n/2+1` números. El arreglo debe tener potencia de 2 números (2,4,8,...; el límite es la RAM) |
| 184 | `184 vX "2+3*4"` | **Evaluar expresión** con precedencia: `+ - * / % ^`, paréntesis, menos unario, funciones `sqrt raiz sin seno cos tan log exp abs`, constantes `pi` y `e`. `2+3*4` da 14 |
| 185 | `185 vX arreglo` | vX = suma de todos los números del arreglo compacto (ej. contar celdas vivas tras `181`) |

Reglas de los superpoderes:
- `180`/`181`/`182` modifican el arreglo **en el lugar**: el mismo arreglo
  entra y sale actualizado, listo para el siguiente paso o para dibujarlo.
- En `181`, una celda está viva si su número es mayor que 0.5.
- La FFT (`183`) regresa solo magnitudes (sin fase): el pico más alto
  marca la frecuencia dominante de la señal.
- `184` sí respeta precedencia y paréntesis (a diferencia de `109`, que
  solo saca los pedazos de una cuenta en texto libre).

### Encriptación y seguridad (190–199)
| Comando | Uso | Significado |
|---|---|---|
| 190 | `190 vX texto` | vX = **SHA-256** del texto, en hex (64 letras). Ej. el de `"abc"` es `ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad` |
| 191 | `191 vX "archivo"` | vX = SHA-256 del archivo, en hex (se lee por pedazos, sirve para archivos grandes) |
| 192 | `192 vX texto clave` | vX = **HMAC-SHA256** del texto con esa clave, en hex. Sirve para firmar mensajes: sin la clave no se puede falsificar |
| 193 | `193 vX bytes` | vX = **aleatorios seguros** del sistema (CSPRNG) en hex, los bytes que pidas. Para claves y tokens. NO uses `33`/`94` para secretos: esos son para simulación |
| 194 | `194 vX texto contraseña` | vX = texto **cifrado con contraseña**: AES-256-GCM autenticado, clave derivada con PBKDF2-HMAC-SHA256 (600000 vueltas), salt y nonce aleatorios seguros. Salida transportable: `NUM1:` + base64. Cada vez sale distinto aunque el texto y la contraseña sean los mismos |
| 195 | `195 vX cifrado contraseña` | vX = texto descifrado. Si la contraseña es mala o el mensaje fue alterado, da **error atrapable** con `140` ("contrasena incorrecta o mensaje alterado"), nunca basura silenciosa |
| 196 | `196 vX a b` | vX = 1 si a y b son iguales, comparando en **tiempo constante** (para comparar claves/tokens sin filtrar por tiempo) |
| 197 | `197 vX` | **Borrado seguro**: sobrescribe el contenido de vX en memoria y la deja en 0. Para contraseñas y claves ya usadas |
| 198 | `198 vX contraseña saltHex` | vX = clave de 32 bytes derivada con PBKDF2-HMAC-SHA256 (600000 vueltas), en hex. El salt va en hex (recomendado 16 bytes) (genéralo con `193 vX 16`) |
| 199 | `199 vX texto` | vX = **SHA-512** del texto, en hex (128 letras) |

Reglas de encriptación:
- La contraseña no puede estar vacía (`194`/`195`/`198` dan error).
- El texto a cifrar no tiene tope de tamaño (el límite es la RAM). Es texto normal: no puede
  llevar bytes cero adentro (para archivos binarios usa `191` para su
  hash; cifrar archivos completos todavía no).
- Guarda el cifrado tal cual, con su `NUM1:` al inicio: `195` lo exige.
- Para guardar contraseñas de usuarios NO guardes la contraseña: guarda
  un salt de `193` y la clave derivada de `198`, y al entrar deriva otra
  vez y compara con `196`.
- Un hash (`190`/`199`) no se puede descifrar: sirve para comprobar que
  algo no cambió, no para esconderlo y recuperarlo.

### Seguridad de memoria (automática, sin comandos nuevos)
- Índices fuera de rango en listas, textos y arreglos compactos dan
  **error claro atrapable** con `140`, no se cae el programa. Ejemplo:
  `indice -1 fuera de la lista (tiene 3 elementos, indices 0 a 2)`.
- Asignar comparte el valor con conteo de referencias: liberar con `117`
  una copia NO invalida las demás; la memoria se libera cuando ya nadie
  la usa. Liberar dos veces no pasa nada. Usar una variable liberada es
  usar 0 (y si intentas indexarla, error claro).
- Sin topes artificiales de tamaño: listas, compactos, diccionarios,
  lienzo, textos, archivos, descargas, JSON y cifrado crecen hasta lo
  que aguante la RAM de la computadora; si no cabe, error atrapable con
  `140`, nunca segfault. Tamaños negativos dan error atrapable.
- Recursión: el programa corre con una pila de 1 GB, así que caben
  hasta 100000 funciones anidadas; la recursión infinita da error
  atrapable al llegar ahí, no segfault. Lo mismo con expresiones `184`
  y JSON anidados (hasta 100000 niveles, lo que aguanta la pila).
- Los valores temporales de ciclos (textos, listas, compactos) se liberan
  solos al reemplazarse: un ciclo largo no fuga memoria sin límite.
- Lo que NO protege: una estructura que se contiene a sí misma (ciclo de
  listas/diccionarios) no se libera nunca (se fuga, pero no se cae);
  imprimir una estructura cíclica se corta con `[...]` a los 100000 niveles;
  las definiciones de clases viven todo el programa; si un error salta
  con `140` desde muy adentro, las variables locales de esas funciones
  pueden fugar un poco de memoria (acotado, no crece en ciclos normales).

### Audio nativo (200–224): generar, efectos, WAV y análisis
Un **buffer de audio** es un arreglo compacto de muestras float
entrelazadas por canal: mono `[m0,m1,...]`, estéreo `[L0,R0,L1,R1,...]`.
Las muestras van de -1 a 1 (al mezclar pueden pasar un poco; `207`
normaliza y `216` recorta al guardar). El sample rate típico es 44100 y
los canales son 1 (mono) o 2 (estéreo). **No hay reproducción en vivo**:
el audio se guarda como WAV con `216` y se escucha en el teléfono o
donde quieras. Solo WAV: MP3/FLAC no se leen ni se escriben todavía
(convertir el WAV a MP3 se hace fuera, ej. con ffmpeg).

| Comando | Uso | Significado |
|---|---|---|
| 200 | `200 vX segundos sampleRate canales` | Crear buffer de silencio de esa duración |
| 201 | `201 vX tipo frecuencia segundos amplitud sampleRate canales` | Oscilador: tipo 0 seno, 1 cuadrada, 2 sierra, 3 ruido (frecuencia 0), 4 triángulo. Amplitud 0 a 2 |
| 202 | `202 vX nota` | vX = frecuencia en Hz de la nota: número MIDI (`69` = La4 = 440) o nombre (`"A4"`, `"La4"`, `"Do#5"`, `"Si3"`) |
| 203 | `203 vX buffer ataque caida sostenido liberacion sampleRate canales` | Envolvente ADSR (tiempos en segundos, sostenido 0 a 1) para que el sonido no truene |
| 204 | `204 vX buffer fadeEntrada fadeSalida sampleRate canales` | Fade de entrada y salida en segundos |
| 205 | `205 vDestino fuente ganancia inicioSegundos sampleRate canales` | Mezclar (sumar) la fuente en el destino desde ese segundo, en el lugar. Así se arma un beat golpe por golpe |
| 206 | `206 vX buffer ganancia` | vX = buffer con la ganancia aplicada |
| 207 | `207 vX buffer picoObjetivo` | Normalizar: el pico más alto queda en ese valor (ej. 0.89). Error si está en silencio |
| 208 | `208 vX buffer corteHz sampleRate canales` | Filtro paso bajo (quita agudos sobre el corte) |
| 209 | `209 vX buffer corteHz sampleRate canales` | Filtro paso alto (quita graves bajo el corte) |
| 210 | `210 vX buffer tiempoSegundos retroalimentacion mezcla sampleRate canales` | Delay/eco: tiempo en segundos, retroalimentación (1 o más se realimenta sin fin) y mezcla (0 a 1 es lo normal) |
| 211 | `211 vX buffer mezcla tamano sampleRate canales` | Reverb (Schroeder: peines + pasa-todo). Mezcla y tamaño libres (0 a 1 y ~1 es lo normal) |
| 212 | `212 vX buffer drive mezcla` | Distorsión/saturación suave (tanh). Drive y mezcla libres |
| 213 | `213 vX buffer velocidadHz profundidad mezcla sampleRate canales` | Tremolo: la amplitud sube y baja |
| 214 | `214 vX buffer velocidadHz profundidadMs mezcla sampleRate canales` | Flanger: retardo corto modulado (profundidad en ms) |
| 215 | `215 vX buffer velocidadHz profundidad mezcla sampleRate canales` | Texturizador: entre tremolo y flanger, un mismo LFO mueve amplitud y retardo corto, con saturación suave |
| 216 | `216 "archivo.wav" buffer sampleRate canales` | Guardar el buffer como WAV PCM de 16 bits |
| 217 | `217 vX "archivo.wav"` | Leer un WAV a buffer (PCM 8/16/24/32 y float32, los canales que traiga). Si no existe o no es WAV, error atrapable con `140` |
| 218 | `218 vX "archivo.wav"` | vX = lista `[sampleRate, canales, frames, segundos]` del WAV, sin cargarlo |
| 219 | `219 vX buffer` | vX = pico máximo (la muestra más alta, sin signo) |
| 220 | `220 vX buffer` | vX = RMS (volumen promedio) del buffer |
| 221 | `221 vX buffer sampleRate canales` | vX = duración en segundos |
| 222 | `222 vX buffer sampleRate canales` | vX = frecuencia dominante en Hz (vía FFT, mezcla los canales). Error si está en silencio |
| 223 | `223 vX buffer inicioSegundos duracionSegundos sampleRate canales` | Recortar un pedazo del buffer |
| 224 | `224 vX bufferA bufferB` | Concatenar dos buffers (mismo sample rate y canales, eso lo cuidas tú) |

Reglas de audio:
- Los efectos (203/204/206–215) regresan un buffer nuevo: puede ser la
  misma variable (`208 v1 v1 1200 44100 2`). Solo `205` modifica el
  destino en el lugar.
- El buffer debe cuadrar con los canales: estéreo tiene el doble de
  muestras que frames. Si no cuadra, error atrapable.
- Sin topes artificiales de audio: sample rate, canales, duración y
  parámetros de efectos libres; el límite es la RAM. Ojo físico: una
  frecuencia o corte sobre la mitad del sample rate suena aliasado
  (ya no da error, es tu decisión), y guardar WAV tiene el límite del
  formato RIFF (~4 GB de audio).
- Un beat se arma así: pista de silencio con `200`, instrumentos con
  `201`+`203` (kick = seno grave con caída, caja/hats = ruido con `209`),
  cada golpe se suma con `205` en su segundo, y al final `207` + `216`.
  A 90 BPM el paso de semicorchea dura 60/90/4 = 0.1666667 s.
- La reverb es sencilla (Schroeder clásico): suena a cuarto chico, no a
  catedral de plugin caro. El ruido del oscilador es repetible (misma
  semilla cada corrida), útil para que el beat salga igual siempre.

### Fecha y hora (230–233)
| Comando | Uso | Significado |
|---|---|---|
| 230 | `230 vX` | vX = hora actual en segundos desde 1970, con decimales (timestamp) |
| 231 | `231 vX` o `231 vX timestamp` | vX = fecha legible `"AAAA-MM-DD HH:MM:SS"` en la hora local de la computadora; sin timestamp, la de ahora. La fecha que pidas |
| 232 | `232 segundos` | Dormir/esperar esos segundos (puede ser decimal, ej. `0.5`; sin máximo) |
| 233 | `233 vX` | vX = reloj monótono en segundos, solo para medir: resta dos lecturas y sabes cuánto tardó algo |

### JSON (240–241): datos de internet y archivos
| Comando | Uso | Significado |
|---|---|---|
| 240 | `240 vX textoJSON` | Convertir texto JSON a valores Pólarys: objeto → diccionario (120–127), arreglo → lista, texto → texto, número → número, `true`/`false` → 1/0, `null` → texto vacío `""`. Si el JSON está mal, error atrapable con `140` que dice la posición |
| 241 | `241 vX valor` | Convertir un valor Pólarys a texto JSON: diccionario → objeto, lista y arreglo compacto → arreglo, objeto → objeto con sus campos. Una clase da error atrapable |

Reglas de JSON:
- El camino típico: `113 v1 "https://..."` descarga, `240 v2 v1`
  convierte y `122` saca los datos por nombre. También sirve con
  archivos: `110` lee el `.json` y `240` lo convierte.
- Al leer, las claves repetidas se quedan con el último valor.
  `true`/`false` se vuelven 1/0 y `null` texto vacío: al escribir de
  vuelta con `241` salen como `1`/`0`/`""`, no como las palabras.
- Sin tope de tamaño ni de niveles práctico (hasta 100000 niveles anidados, lo que aguanta la pila).
  Números infinitos o NaN no caben en JSON: `241` da error atrapable.

### Firma de llave publica y red P2P (250-258)
Libreria nativa `red-firma` (detalle en
`librerias-nativas/red-firma/README.md`): lo que faltaba para una
criptomoneda de verdad. Con la firma, quien verifica NO necesita el
secreto (a diferencia del HMAC 192): la llave privada firma y la
publica verifica, como en Bitcoin (que usa ECDSA; Ed25519 es la
firma moderna equivalente). Y con la red, un programa puede escuchar
conexiones y hablar con pares, no solo descargar (113).

| Comando | Uso | Significado |
|---|---|---|
| 250 | `250 vX` | Generar par de llaves Ed25519: vX = `[privadaHex, publicaHex]`, 64 letras hex cada una |
| 251 | `251 vX privadaHex texto` | Firmar el texto con la llave privada: vX = firma en hex (128 letras) |
| 252 | `252 vX publicaHex texto firmaHex` | vX = 1 si la firma es valida para ese texto y esa llave, 0 si no |
| 253 | `253 vX puerto` | Escuchar conexiones TCP en ese puerto (1-65535): vX = servidor |
| 254 | `254 vX servidor segundos` | Aceptar una conexion: vX = conexion, o 0 si se acabo el tiempo |
| 255 | `255 vX "host" puerto segundos` | Conectar a un par: vX = conexion; si no se pudo, error atrapable |
| 256 | `256 vX conexion texto` | Enviar un mensaje completo: vX = bytes enviados |
| 257 | `257 vX conexion segundos` | Recibir un mensaje completo: vX = texto, o `""` si se acabo el tiempo |
| 258 | `258 vX conexionOservidor` | Cerrar la conexion o el servidor: vX = 1 |

Reglas:
- La llave privada es el secreto: quien la tenga firma como tu. No
  la guardes en archivos compartidos ni la mandes por la red;
  borrala de memoria con `197` al terminar. La publica se puede
  repartir a todos: con ella solo se verifica.
- Llave o firma con formato malo (no hex o tamano incorrecto) da
  error atrapable con `140`. Firma alterada, texto alterado o llave
  equivocada regresa 0 en `252`, sin error.
- Los mensajes de red van enmarcados (tamano + texto): `257` regresa
  mensajes completos, no pedazos. Maximo 64 MB por mensaje y el
  mensaje no puede estar vacio (asi `""` en `257` es "se acabo el
  tiempo" sin ambiguedad). Si el par cierra a la mitad, error
  atrapable.
- La red NO va cifrada: la firma prueba quien mando el mensaje,
  pero cualquiera en la red puede leerlo. Escuchar (253) abre el
  puerto en todas las interfaces.
- Ejemplo completo: `ejemplos/23-minicripto.num` (blockchain con
  llaves por usuario y propagacion de un bloque entre dos nodos) y
  `ejemplos/24-firma-llave-publica.num`.
- Honesto: dos nodos en red local no son la red mundial de Bitcoin;
  falta descubrimiento de pares en internet, NAT y consenso entre
  miles de nodos.

### Fin
| Comando | Uso | Significado |
|---|---|---|
| 0 | `0` | Terminar el programa |

## Ejemplo completo 1: suma del 1 al 10

```
1 "Hola desde Pólarys"
2 v1 0
21 v2 1 10
3 v1 v1 v2
19
8 "La suma del 1 al 10 es: "
1 v1
0
```

Salida:
```
Hola desde Pólarys
La suma del 1 al 10 es: 55
```

## Ejemplo completo 2: función recursiva (fibonacci)

```
22 1 v1
17 v1 13 2
23 v1
19
4 v2 v1 1
25 v3 1 v2
4 v2 v1 2
25 v4 1 v2
3 v5 v3 v4
23 v5
24
21 v1 0 10
25 v2 1 v1
8 v2
8 " "
19
1 ""
0
```

Salida:
```
0 1 1 2 3 5 8 13 21 34 55 
```

## Ejemplo completo 3: lista, texto y teclado

```
1 "Escribe tu nombre:"
10 v1
30 v2 "Hola, " v1
1 v2
26 v3 0
42 v3 8
42 v3 10
42 v3 6
1 v3
29 v4 v3
8 "Cantidad de notas: "
1 v4
0
```

## Ejemplo completo 4: lógica

```
2 v1 1
2 v2 0
50 v3 v1 v2
51 v4 v1 v2
52 v5 v2
8 "AND: "
1 v3
8 "OR: "
1 v4
8 "NOT v2: "
1 v5
17 v1 51 v2
1 "Al menos uno es verdad"
19
0
```

Salida:
```
AND: 0
OR: 1
NOT v2: 1
Al menos uno es verdad
```

## Ejemplo completo 5: gráficos (una casa)

```
60 400 300
68 135 206 235
61 255 215 0
67 340 55 32
61 60 180 75
65 0 240 400 60
61 245 240 220
65 120 150 160 100
61 200 60 50
65 110 126 180 24
61 120 72 30
65 185 195 34 55
69 "casa.ppm"
1 "Imagen guardada: casa.ppm"
0
```

Salida: crea el archivo `casa.ppm` (400×300) con cielo, sol, pasto y casa,
e imprime `Imagen guardada: casa.ppm`.

## Ejemplo completo 6: IA (neurona y softmax)

```
26 v1 0
42 v1 0.5
42 v1 -0.3
26 v2 0
42 v2 1
42 v2 1
81 v3 v1 v2 0.1
8 "Salida de la neurona: "
1 v3
26 v4 0
42 v4 2
42 v4 1
42 v4 0.1
74 v5 v4
8 "Softmax: "
1 v5
75 v6 v5
8 "Gana la posicion: "
1 v6
0
```

Salida:
```
Salida de la neurona: 0.574443
Softmax: [0.659001, 0.242433, 0.0985659]
Gana la posicion: 0
```

## Ejemplo completo 7: arreglo compacto y matriz × vector

```
90 v1 6
91 v1 0 1
91 v1 1 2
91 v1 2 3
91 v1 3 4
91 v1 4 5
91 v1 5 6
90 v2 3
91 v2 0 1
91 v2 1 1
91 v2 2 0
95 v3 v1 2 3 v2
8 "Matriz x vector: "
1 v3
96 v3 v3
97 v4 v3
74 v5 v4
8 "Softmax: "
1 v5
0
```

Salida:
```
Matriz x vector: [3, 9]
Softmax: [0.00247262, 0.997527]
```

(La matriz es [[1,2,3],[4,5,6]] guardada plana, el vector es [1,1,0].)

## Ejemplo completo 8: texto normalizado y búsqueda

```
100 v1 "¡Órale, QUÉ onda, wey!"
1 v1
101 v2 v1 "que onda"
8 "Contiene que onda: "
1 v2
106 v3 "1.5,-0.3,2"
8 "Arreglo desde texto: "
1 v3
0
```

Salida:
```
orale que onda wey
Contiene que onda: 1
Arreglo desde texto: [1.5, -0.3, 2]
```


## Ejemplo completo 9: agenda con módulo, clase, diccionario y excepciones

Archivo `contactos.num` (el módulo; define la clase Contacto):
```
22 10 v1 v2 v3
135 v1 "nombre" v2
135 v1 "telefono" v3
23 v1
24
22 11 v1
134 v2 v1 "nombre"
134 v3 v1 "telefono"
30 v4 v2 " - "
30 v4 v4 v3
23 v4
24
130 v1 "Contacto"
131 v1 "nombre"
131 v1 "telefono"
132 v1 "crear" 10
132 v1 "ficha" 11
0
```

Archivo principal:
```
150 "contactos.num"
130 v1 "Contacto"
130 v2 "ContactoVip"
137 v2 v1
131 v2 "nivel"
133 v3 v2 "Ana" "555-1234"
135 v3 "nivel" "oro"
120 v5
121 v5 "Ana" v3
122 v6 v5 "Ana"
136 v7 v6 "ficha"
1 v7
140
122 v6 v5 "Pedro"
141 v8
8 "Atrapado: "
1 v8
19
0
```

Salida:
```
Ana - 555-1234
Atrapado: la clave "Pedro" no existe en el diccionario (comando 122)
```

## Ejemplo completo 10: excepciones

```
140
6 v1 10 0
141 v2
8 "Atrapado: "
1 v2
19
140
142 "el numero es demasiado grande"
141 v2
8 "Atrapado: "
1 v2
19
1 "El programa sigue vivo"
0
```

Salida:
```
Atrapado: division entre cero (comando 6)
Atrapado: el numero es demasiado grande
El programa sigue vivo
```


## Ejemplo completo 11: superpoderes (fractal, matmul, vida, FFT)

```
60 640 480
160 200 0
69 "mandelbrot.ppm"
1 "Fractal guardado: mandelbrot.ppm"
106 v1 "1,2,3,4,5,6"
106 v2 "7,8,9,10,11,12"
170 v3 v1 2 3 v2 2
8 "Matmul 2x3 por 3x2: "
1 v3
106 v4 "0,1,0,0,1,0,0,1,0"
181 v4 3 3 1
8 "Vida tras 1 generacion: "
1 v4
106 v5 "1,0,-1,0,1,0,-1,0"
183 v6 v5
8 "Magnitudes FFT: "
1 v6
184 v7 "2+3*4"
8 "2+3*4 = "
1 v7
0
```

Salida:
```
Fractal guardado: mandelbrot.ppm
Matmul 2x3 por 3x2: [58, 64, 139, 154]
Vida tras 1 generacion: [0, 0, 0, 1, 1, 1, 0, 0, 0]
Magnitudes FFT: [0, 0, 4, 0, 0]
2+3*4 = 14
```

## Ejemplo completo 12: encriptación (hash, cifrar, clave mala)

```
190 v1 "abc"
1 v1
194 v2 "El dinero esta en la caja fuerte" "clave-secreta-123"
1 v2
195 v3 v2 "clave-secreta-123"
1 v3
140
195 v4 v2 "clave-mala"
1 "ESTO NO DEBE SALIR"
141 v5
30 v6 "Con clave mala: " v5
1 v6
19
193 v7 16
1 v7
0
```

Salida (el cifrado y el token cambian cada vez, eso es lo correcto):

```
ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad
NUM1:XQbgGn/v934VKp0Ug9bRctW+JDIlS4Cp+E0UZOgHW/GccjBdrIvDc/UHGXsXOLo1t9l2mKwx0T/3869zbB+3tgSACT4r08pHzYLb5Q==
El dinero esta en la caja fuerte
Con clave mala: contrasena incorrecta o mensaje alterado (comando 195)
<32 letras hex, distintas cada vez>
```

## Ejemplo completo 13: audio (tono, efectos y WAV)

```
202 v1 "La4"
201 v2 0 v1 1 0.5 44100 2
203 v2 v2 0.01 0.1 0.8 0.2 44100 2
222 v3 v2 44100 2
8 "Frecuencia dominante: "
1 v3
201 v4 2 220 1.5 0.4 44100 2
208 v4 v4 1200 44100 2
210 v4 v4 0.25 0.35 0.3 44100 2
211 v4 v4 0.25 1 44100 2
207 v4 v4 0.89
216 "tono-efecto.wav" v4 44100 2
218 v5 "tono-efecto.wav"
8 "Info del WAV: "
1 v5
0
```

Salida:
```
Frecuencia dominante: 440.085
Info del WAV: [44100, 2, 66150, 1.5]
```

Y crea `tono-efecto.wav` (sierra con filtro, delay y reverb). El ejemplo
21 de la carpeta `ejemplos/` arma un beat de dembow completo a 90 BPM
con kick, caja, hats, bajo y melodía, todo sintetizado.

## Ejemplo completo 14: fecha, JSON y librerías estándar

```
150 "matematicas.num"
150 "estadistica.num"
150 "texto.num"
231 v1
8 "Fecha y hora: "
1 v1
233 v2
232 0.1
233 v3
4 v4 v3 v2
16 v5 v4 0.1
8 "Dormi al menos 0.1 s: "
1 v5
111 "datos.json" "{\"ciudad\":\"Atlacomulco\",\"temperatura\":18.5,\"dias\":[20,22,19],\"lluvia\":false}"
110 v6 "datos.json"
240 v7 v6
122 v8 v7 "ciudad"
8 "Ciudad: "
1 v8
122 v10 v7 "dias"
25 v11 9202 v10
8 "Promedio de dias: "
1 v11
25 v13 9001 5
8 "Factorial de 5: "
1 v13
25 v15 9101 "hola"
8 "hola al reves: "
1 v15
241 v16 v7
8 "JSON de vuelta: "
1 v16
140
240 v17 "esto no es json"
141 v18
8 "JSON malo atrapado: "
1 v18
19
0
```

Salida (la fecha es la de cuando corre):
```
Fecha y hora: 2026-12-13 18:32:33
Dormi al menos 0.1 s: 1
Ciudad: Atlacomulco
Promedio de dias: 20.3333
Factorial de 5: 120
hola al reves: aloh
JSON de vuelta: {"ciudad":"Atlacomulco","temperatura":18.5,"dias":[20,22,19],"lluvia":0}
JSON malo atrapado: JSON invalido cerca de la posicion 1: valor no reconocido (debe ser objeto, arreglo, texto, numero, true, false o null) (comando 240)
```

El ejemplo 22 de la carpeta `ejemplos/` es este mismo con dos datos
más. Y el JSON también puede venir de internet: `113` descarga el
texto y `240` lo convierte igual.

## Errores comunes que debes evitar

- ❌ Escribir palabras: nada de `print`, `if`, `for`. Solo números de comando.
- ❌ Olvidar el `19` que cierra cada `17`, `20`, `21` y `140`.
- ❌ Usar `34`/`35` dentro de un bloque `140`: usa una variable bandera.
- ❌ Definir la misma función (mismo número) en el programa y en un módulo.
- ❌ Esperar ver las variables de un módulo importado: solo se comparten
  funciones y clases. La clase se pide con `130 vX "Nombre"`.
- ❌ Poner la comparación mal en el 17/20: es `17 v1 13 10`, NO `17 13 v1 10`.
- ❌ Usar variables con nombre (`suma`, `total`): solo `v1`, `v2`, `v3`...
- ❌ Escribir operaciones juntas: NO existe `v1 = v2 + 3`. Es `3 v1 v2 3`.
- ❌ Definir una función dentro de otra función.
- ❌ Texto sin comillas o con comillas simples.
- ❌ Dibujar sin crear el lienzo con `60` primero, o guardar sin `69`.
- ❌ Colores fuera de 0 a 255.
- ❌ Usar `81` con pesos y entradas de distinto tamaño.
- ❌ Guardar millones de pesos en listas (`26`/`42`): no caben en memoria.
  Para eso están los arreglos compactos (`90`–`99`).
- ❌ Llenar un arreglo compacto grande con un ciclo de `91`: usa `94`
  (aleatorios) o `99` (un solo valor) y se llena de una vez.
- ❌ En `95`, olvidar que la matriz va plana: el arreglo debe tener
  exactamente filas×columnas números y el vector, "columnas" números.
- ❌ En `102`, confundir delta y vector: delta tiene "filas" números
  (uno por neurona de salida) y vector tiene "columnas" (la entrada).
- ❌ Incrustar miles de pesos con líneas `91`: la compilación se vuelve
  lentísima. Usa `106` con los números separados por comas, o `107`/`108`.
- ❌ En `114`, olvidar crear los momentos m y v con `90` del mismo
  tamaño que la matriz, o no subir el contador de paso en cada ejemplo.
- ❌ Actualizar la matriz de salida con `114` antes de propagar el error
  con `103`: primero el error hacia atrás, luego actualizar.
- ❌ Usar `160`–`167` sin crear el lienzo con `60` primero.
- ❌ En `170`, que A no tenga m×k números o B no tenga k×n.
- ❌ En `183`, un arreglo que no sea potencia de 2 (3, 5, 100...).
- ❌ En `180`, un arreglo cuyo largo no sea múltiplo de 4.
- ❌ Usar `33`/`94` para claves o tokens: son aleatorios de simulación,
  predecibles. Para secretos es `193`.
- ❌ Guardar contraseñas tal cual: guarda salt (`193`) + clave derivada
  (`198`) y compara con `196`.
- ❌ Quitarle el `NUM1:` al cifrado o cambiarle letras: `195` dará error.
- ❌ Esperar que un índice fuera de rango dé 0 en silencio: ahora es
  error atrapable con `140`. Revisa el largo con `29`/`93` antes.
- ❌ Esperar escuchar el audio en vivo: no hay bocinas; guarda el WAV
  con `216` y escúchalo en el teléfono.
- ❌ Leer un MP3 con `217`: solo WAV (PCM 8/16/24/32 y float32).
- ❌ Mezclar buffers de distinto sample rate o canales con `205`/`224`:
  deben coincidir, el lenguaje no convierte solo.
- ❌ Olvidar la envolvente (`203`) o el fade (`204`): el oscilador crudo
  truena al empezar y al cortar.
- ❌ Esperar que `240` conserve `true`/`false`/`null` como palabras:
  se vuelven 1/0/texto vacío, y `241` los escribe así.
- ❌ Redefinir las funciones 9001–9206 si importaste las librerías
  estándar: ya están ocupadas.
- ❌ Mandar la llave privada por la red o guardarla en la cadena:
  la privada nunca sale de tu maquina; lo que viaja es la firma y
  la llave publica.
- ❌ Esperar que `257` regrese pedazos de mensaje: regresa mensajes
  completos tal como se enviaron con `256`, o `""` si se acabo el
  tiempo.
- ❌ Usar `233` como fecha: es un reloj para medir duraciones, su
  valor solo no significa nada. La fecha es `230`/`231`.
- ✔️ Cada línea: comando, espacio, operandos. Nada más.

## Cómo se compila (para el humano)

```
./compilar programa.num -o programa
./programa

Con `--rapido` (`./compilar programa.num -o programa --rapido`) el
programa usa optimización máxima de la computadora: corre notablemente
más rápido en redes grandes, a cambio de que los últimos decimales
pueden cambiar. Para programas normales no hace falta.

Modo interactivo: `./compilar --interactivo` (o `./compilar` sin
argumentos) abre una sesión donde escribes comandos línea por línea y
se ejecutan al momento; las variables, funciones e imports persisten
entre líneas, los bloques se escriben completos (cierran con `19`/`24`)
y `salir` termina. Por detrás recompila todo lo escrito en cada paso,
así que los efectos (archivos, descargas, dormir) se repiten, leer del
teclado con `9`/`10` no funciona ahí. Sin límite de tiempo por paso.
```

## Empaquetar para otros sistemas (Android, iOS, Windows, macOS)

Además de compilar para esta máquina, un programa Pólarys se empaqueta
directo a ejecutables de otros sistemas con la herramienta externa
`./empaquetar` (no son comandos nuevos del lenguaje):

```
./empaquetar programa.num --destino linux        # ELF x86-64
./empaquetar programa.num --destino linux-arm64  # ELF ARM64
./empaquetar programa.num --destino windows      # .exe x86-64
./empaquetar programa.num --destino android      # binario nativo arm64
./empaquetar programa.num --destino apk          # app Android (APK debug)
./empaquetar programa.num --destino macos        # carpeta lista para Mac
./empaquetar programa.num --destino ios          # proyecto listo para Xcode
./empaquetar programa.num --destino todos
```

La salida va a `dist/` (o a la ruta de `-o`). Linux, Linux ARM64,
Windows, Android y el APK se compilan de verdad desde Linux. macOS e
iOS no se pueden compilar ni firmar desde Linux (Apple exige su SDK y
Xcode en una Mac): el destino genera la carpeta/proyecto completo con
el código C del programa y un `LEEME.txt` con los pasos exactos en la
Mac. Fuera de Linux el binario va sin OpenSSL y sin red: los comandos
de cifrado (190–196, 198, 199), firma y red P2P (250–258) y descargar
(113) dan un error claro al
correr; todo lo demás corre igual. La app Android/iOS corre el
programa y muestra en pantalla lo que imprime (leer del teclado con
9/10 recibe texto vacío en la app). Detalle: `empaquetado/README.md`.
