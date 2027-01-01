# Asistente para usuarios de bancos en Perú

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

## Cómo está hecho

Las normas están en `corpus/articulos.jsonl`, separadas en 234 artículos con el enlace al documento oficial. Lo más trabajoso fue tener el texto vigente. Los textos ordenados que publican la SBS y El Peruano no incluyen varios cambios de 2024, 2025 y 2026. Esos están copiados aparte, en `corpus/cambios.toml`, con el enlace a cada norma, para que se pueda revisar qué cambió y de dónde salió.

`buscador.py` hace dos búsquedas y las junta. Una compara palabras (BM25) y sirve para términos exactos, como "membresía". La otra compara significado (embeddings) y sirve cuando uno pregunta "me clonaron la tarjeta" y la norma dice "operaciones no reconocidas".

`agente.py` le pasa los artículos al modelo y le da dos herramientas: buscar otra vez y simular un préstamo. Al final revisa que cada cita apunte a un artículo que el modelo de verdad leyó, y borra las que no.

`cifras.py` existe por algo que pasó en las pruebas. Un modelo respondió "ahorras aproximadamente 240 soles" sin haber usado la calculadora, y el ahorro real era de más de 1,100. Ahora cada número de la respuesta tiene que estar en la pregunta, en la norma o en la calculadora. Si no está, el modelo tiene que corregirlo, y si insiste, la respuesta no se muestra.

`calculadora.py` saca los intereses mes a mes. Si no sabes tu tasa, la calcula a partir de tu cuota.

No usa LangChain ni otro framework. Son pocas piezas y así cualquiera puede leer el código completo. El modelo se cambia desde el `.env`, sin tocar el código.

Las pruebas se corren con `uv run pytest` y no gastan nada, porque usan un modelo de mentira.

## Lo que no hace

Da información general, no asesoría legal ni financiera. Si la respuesta no está en las normas, te lo dice en vez de inventarla. Tampoco te recomienda un banco, no te pide tu DNI, tus claves o tu número de tarjeta, y no guarda lo que preguntas.

Por ahora solo conoce las normas. Todavía no incluye los documentos de cada banco, como las hojas resumen.

## En qué va

Ya funciona en una computadora, con los pasos de arriba. Lo siguiente es medir qué tan bien responde, con unas 100 preguntas que tienen respuesta conocida, y después publicarlo en Azure para que lo pueda usar cualquiera.
