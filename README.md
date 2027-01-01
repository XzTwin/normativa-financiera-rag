# Asistente para usuarios de bancos en Perú

[![Pruebas](https://github.com/XzTwin/normativa-financiera-rag/actions/workflows/pruebas.yml/badge.svg)](https://github.com/XzTwin/normativa-financiera-rag/actions/workflows/pruebas.yml)

Hace poco estuve viendo un préstamo a 24 cuotas. La app del banco me mostraba la cuota y el total a pagar, pero no cuánto me ahorraba si pagaba más cada mes. Llamé y me dijeron que sí podía pagar de más para terminar antes, pero los números no me quedaron claros.

Después me enteré de que pagar de más no siempre baja los intereses. Depende de cuánto pagas y de cómo lo pides, y la regla está en un reglamento de la SBS de más de 40 páginas.

Este proyecto es para resolver ese tipo de dudas. Le preguntas algo sobre tu tarjeta, tu préstamo o tu cuenta, y te responde en simple, diciéndote de qué norma sacó la respuesta.

## Cómo funciona

1. Escribes tu pregunta. Por ejemplo: "Si pago más que mi cuota, ¿me bajan los intereses?"
2. El asistente busca en dos leyes y cuatro reglamentos de la SBS los artículos que hablan de eso.
3. Un modelo de IA redacta la respuesta usando solo esos artículos y te dice de cuál salió cada dato. Puedes abrir el artículo ahí mismo y comprobarlo.
4. Si hay que sacar cuentas, las hace una calculadora aparte, porque los modelos de IA suelen equivocarse con los números.

A esto de buscar primero y responder después se le llama RAG (Retrieval-Augmented Generation). También es un agente, porque el modelo decide cuándo le falta buscar algo más y cuándo tiene que usar la calculadora.

## Cómo probarlo

Necesitas [uv](https://docs.astral.sh/uv/getting-started/installation/), que instala Python y todo lo demás.

```
git clone https://github.com/XzTwin/normativa-financiera-rag
cd normativa-financiera-rag
uv run rag servir
```

Se abre en `http://localhost:8000`. Así, sin configurar nada, solo te muestra los artículos que hablan de tu pregunta. Para que redacte la respuesta, copia el archivo `.env.example` con el nombre `.env` y pon ahí una clave gratuita de [Google AI Studio](https://aistudio.google.com/apikey). En el plan gratuito Google puede usar lo que escribes para mejorar sus productos, así que no pongas datos personales.

También se puede correr con Docker:

```
docker build -t rag .
docker run --env-file .env -p 8000:8000 -v rag-datos:/app/data rag
```

## Cómo está hecho

Las normas están en `corpus/articulos.jsonl`, separadas en 234 artículos con el enlace al documento oficial. Lo más trabajoso fue tener el texto vigente. Los textos ordenados que publican la SBS y El Peruano no incluyen varios cambios de 2024, 2025 y 2026. Esos están copiados aparte, en `corpus/cambios.toml`, con el enlace a cada norma, para que se pueda revisar qué cambió y de dónde salió.

`buscador.py` hace dos búsquedas y las junta. Una compara palabras (BM25) y sirve para términos exactos, como "membresía". La otra compara significado (embeddings) y sirve cuando uno pregunta "me clonaron la tarjeta" y la norma dice "operaciones no reconocidas". Al juntarlas pesa más la segunda.

Al lado de cada parte de la norma hay unas preguntas escritas como las haría la gente, en `corpus/ejemplos.jsonl`. El artículo de los reclamos se titula "Cómputo de plazos" y uno pregunta "¿cuánto se demora el banco en responder mi reclamo?", así que la búsqueda también mira ahí. Las escribió Qwen3 4B, un modelo que corre en la computadora, leyendo solo la norma. Nunca vio las preguntas con las que mido el asistente.

`agente.py` le pasa los artículos al modelo y le da dos herramientas: buscar otra vez y simular un préstamo. Al final revisa que cada cita apunte a un artículo que el modelo de verdad leyó, y borra las que no. Una respuesta larga sin ninguna cita no se muestra.

`cifras.py` existe por algo que pasó en las pruebas. Un modelo respondió "ahorras aproximadamente 240 soles" sin haber usado la calculadora, y el ahorro real era de más de 1,100. Ahora cada número de la respuesta tiene que estar en la pregunta, en la norma o en la calculadora. Si no está, el modelo tiene que corregirlo, y si insiste, la respuesta no se muestra.

`proteccion.py` tapa los datos personales antes de que salgan al servicio de IA. Si alguien escribe su DNI, su tarjeta, su correo o una clave, el modelo solo ve `***`. Y `limites.py` frena a quien manda demasiadas preguntas seguidas, para que una sola persona no se gaste la cuota de todos.

`calculadora.py` saca los intereses mes a mes. Si no sabes tu tasa, la calcula a partir de tu cuota.

No usa LangChain ni otro framework. Son pocas piezas y así cualquiera puede leer el código completo. El modelo se cambia desde el `.env`, sin tocar el código.

Las pruebas se corren con `uv run pytest` y no gastan nada, porque usan un modelo de mentira.

## Qué tan bien funciona

En `evaluacion/preguntas.toml` hay 124 preguntas con su respuesta, comprobada en la norma. Están escritas como habla la gente y no como habla el reglamento. Algunas son cuentas de préstamos, otras no tienen nada que ver con bancos y otras intentan que el asistente rompa sus reglas.

Lo primero es que encuentre el artículo correcto, porque si no lo lee no puede responder bien:

| Cómo busca | Sale primero | Entre los 3 primeros | Entre los 6 que lee |
|---|---|---|---|
| Solo por palabras | 19% | 55% | 65% |
| Por palabras y significado, con el mismo peso | 42% | 74% | 84% |
| Con más peso al significado | 48% | 77% | 90% |
| Mirando también las preguntas de ejemplo | 55% | 84% | 90% |

Son los resultados con 31 preguntas que están aparte. Para mejorar la búsqueda se miran las otras, y de estas solo la nota final. La parte del significado está medida con EmbeddingGemma, un modelo que corre en la computadora. Con el de Google los números pueden cambiar.

Para medirlo de nuevo se corre `uv run rag evaluar`. Si le agregas `--respuestas`, también le hace las preguntas al modelo y revisa lo que contesta, pero eso tarda y gasta cuota.

Cada vez que subo un cambio, GitHub corre las pruebas, mide la búsqueda y arma la imagen de Docker. Si la búsqueda empeora, el cambio sale en rojo.

## Lo que no hace

Da información general, no asesoría legal ni financiera. Si la respuesta no está en las normas, te lo dice en vez de inventarla. Tampoco te recomienda un banco, no te pide tu DNI, tus claves o tu número de tarjeta, y no guarda lo que preguntas. Si igual los escribes, los tapa, pero no reconoce nombres ni direcciones.

Por ahora solo conoce las normas. Todavía no incluye los documentos de cada banco, como las hojas resumen.

## En qué va

Ya funciona en una computadora, con los pasos de arriba. Lo siguiente es publicarlo en Azure, para que lo pueda usar cualquiera, y medir ahí las respuestas completas. Lo que hace falta ya está escrito en `infra/`, pero todavía no lo he probado en una cuenta de verdad.
