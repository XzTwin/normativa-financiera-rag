# Asistente para usuarios de bancos en Perú

Hace poco estuve viendo un préstamo a 24 cuotas. La app del banco me mostraba la cuota y el total a pagar, pero no cuánto me ahorraba si pagaba más cada mes. Llamé y me dijeron que sí podía pagar de más para terminar antes, pero los números no me quedaron claros.

Después me enteré de que pagar de más no siempre baja los intereses. Depende de cuánto pagas y de cómo lo pides, y la regla está en un reglamento de la SBS de más de 40 páginas.

Este proyecto es para resolver ese tipo de dudas. Le preguntas algo sobre tu tarjeta, tu préstamo o tu cuenta, y te responde en simple, diciéndote de qué norma sacó la respuesta.

## Cómo va a funcionar

1. Escribes tu pregunta. Por ejemplo: "Si pago más que mi cuota, ¿me bajan los intereses?"
2. El asistente busca en las leyes, los reglamentos de la SBS y los documentos de los bancos las partes que hablan de eso.
3. Un modelo de IA redacta la respuesta usando solo esas partes y te dice de qué artículo salió.
4. Si hay que sacar cuentas, las hace una calculadora aparte, porque los modelos de IA suelen equivocarse con los números.

A esto de buscar primero y responder después se le llama RAG (Retrieval-Augmented Generation).

## Lo que no va a hacer

Si la respuesta no está en los documentos, te lo dice en vez de inventarla. Tampoco te recomienda un banco ni te pide tu DNI, tus claves o tu número de tarjeta.

## En qué va

Recién estoy empezando. Lo estoy haciendo en Python, y lo primero que voy a programar es la calculadora de préstamos. Para la parte de IA voy a usar Azure OpenAI y Azure AI Search.