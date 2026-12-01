# lagent-v004: herramientas y bucle

> **Arco 2: de chat a agente**, capítulo 1 de 4 · [Índice de la historia](../README.md#cómo-leer-esta-historia) · Anterior: [v003, compactación de memoria](../lagent-v003/README.md) · Siguiente: v005, guardrails (en preparación, ver la [hoja de ruta](../TODO.md#v005-guardrails))

## En una frase

Agregamos herramientas y un bucle: el modelo puede pedir que leamos un archivo o consultemos la hora, ejecutamos lo que pide, le devolvemos el resultado y repetimos hasta que responde con texto.

## El problema que resuelve

[v003](../lagent-v003/README.md) cerró el [arco de la memoria](../README.md#arco-1-memoria): el agente recuerda la conversación con un costo acotado. Pero todavía solo conversa. Si le preguntamos qué dice un archivo, no puede abrirlo, y si le preguntamos qué hora es, no tiene cómo saberlo: solo conoce lo que vio al entrenarse y lo que le escribimos.

¿Cómo le damos al modelo una forma de actuar, si lo único que sabe hacer es devolver texto? Este capítulo abre el [arco 2, de chat a agente](../README.md#arco-2-de-chat-a-agente), cuya meta es que el agente pueda actuar, con límites, con evidencia de que terminó y con una memoria que puede consultar. Aquí damos el primer paso, que el agente actúe. Los límites, la evidencia y la memoria consultable llegan en los capítulos siguientes.

## Qué hay en esta carpeta

| Archivo | Responsabilidad | Estado |
| --- | --- | --- |
| `tools.py` | Las dos herramientas, su descripción para el modelo y la función que ejecuta un pedido. | Nuevo |
| `agent.py` | El bucle del agente: llama al modelo, ejecuta las herramientas que pide y vuelve a llamarlo con los resultados. | Nuevo |
| `main.py` | El bucle del chat. Delega cada mensaje en `agent.py` y, si algo falla, quita el turno completo. | Modificado |
| `llm.py` | Envía las herramientas, devuelve el mensaje completo del modelo y lo convierte en un diccionario para guardarlo. | Modificado |
| `memory.py` | Acepta en la sesión los pedidos de herramientas y sus resultados. | Modificado |
| `compaction.py` | Escribe los pedidos de herramientas en la transcripción que se resume. | Modificado |
| `commands.py` | `/memoria` muestra los pedidos de herramientas con su nombre y argumentos. | Modificado |
| `lagent.toml` | Sin claves nuevas. La sección comentada `[agent]` queda para v005. | Modificado |
| `config.py` | Igual que en v003. | Sin cambios |
| `mem_session/` | Carpeta de las sesiones. El formato es el de v003, con dos tipos de mensaje más. | Sin cambios |

## Cómo fluye un mensaje

```mermaid
flowchart TD
    classDef nuevo fill:#d4f4dd,stroke:#2e7d32,stroke-width:2px
    classDef modificado fill:#fff4cc,stroke:#b8860b,stroke-width:2px

    usuario["Usuario<br/>escribe en la terminal"] -->|mensaje| main["main.py<br/>bucle del chat y sesión"]
    toml["lagent.toml<br/>configuración de esta versión"] -.-> config["config.py<br/>lee y valida la configuración"]
    config -.->|modelo, instrucciones y memoria| main
    main -->|¿es un comando?| commands["commands.py<br/>comandos, /clear y /memoria"]
    commands -.->|None: se envía al modelo| main
    main <-->|carga y guarda la sesión| memory["memory.py<br/>sesión con resumen, mensajes y herramientas"]
    memory <--> sesion["Archivo de sesión<br/>resumen y mensajes en mem_session/"]
    main -->|antes de enviar| compaction["compaction.py<br/>resume lo viejo sobre el umbral"]
    compaction -->|estima tokens y pide el resumen| llm["llm.py<br/>envía la conversación y las herramientas"]
    main -->|responde al mensaje| agent["agent.py<br/>bucle del agente"]
    agent -->|conversación y herramientas| llm
    llm -->|litellm.completion| modelo["Modelo<br/>vía litellm"]
    agent -->|¿pide herramientas?| tools["tools.py<br/>read_file y current_time"]
    tools -.->|resultado, y se vuelve a llamar al modelo| agent
    agent -.->|respuesta con texto| main

    class main,memory,compaction,llm,commands,toml modificado
    class agent,tools nuevo
```

En verde lo nuevo en esta versión, en amarillo lo modificado.

## Qué cambió respecto de v003

### Una herramienta es una función con una descripción

El modelo solo devuelve texto, así que la ejecución queda de nuestro lado. Le contamos qué funciones tenemos, y él decide si le sirve pedir alguna. Para eso cada herramienta tiene dos partes: la función de Python que la ejecuta y una descripción que el modelo lee, con el nombre, para qué sirve y qué argumentos recibe, escritos como un esquema JSON.

Partimos con dos herramientas inofensivas, que solo leen: una lee un archivo de texto y la otra devuelve la fecha y hora local.

`tools.py`:

```python
def read_file(path):
    with open(path, encoding="utf-8") as f:
        return f.read()
```

```python
def current_time():
    return datetime.now().astimezone().isoformat(timespec="seconds")
```

La descripción usa el formato de litellm, que es el de OpenAI. El comentario explica por qué dice cuándo conviene usarla:

`tools.py`:

```python
# Descripción de cada herramienta para el modelo, en el formato de litellm (el de OpenAI).
# El modelo solo ve esto: el nombre, para qué sirve y qué argumentos recibe, como un
# esquema JSON. Por eso la descripción dice cuándo conviene usarla.
```

`TOOL_FUNCTIONS` relaciona cada nombre que conoce el modelo con la función que lo ejecuta.

### Los errores de una herramienta son información

El modelo pide una herramienta escribiendo su nombre y sus argumentos como un texto JSON. Ese pedido puede venir mal: un archivo que no existe, un argumento con otro formato o una herramienta que no tenemos. `run_tool` atrapa esos errores y los devuelve como resultado.

`tools.py`:

```python
def run_tool(name, arguments):
    function = TOOL_FUNCTIONS.get(name)
    if function is None:
        return f"Error: no existe la herramienta {name}."
    try:
        # Una herramienta sin argumentos puede llegar con el texto vacío.
        args = json.loads(arguments or "{}")
        if not isinstance(args, dict):
            raise ValueError("los argumentos deben ser un objeto JSON")
        # Un archivo vacío daría un resultado vacío, y algunas APIs rechazan un mensaje vacío.
        return str(function(**args)) or "(sin contenido)"
    except Exception as e:
        return f"Error: {type(e).__name__}: {e}"
```

Hay dos razones, y el comentario de la función las nombra. La primera es que el modelo puede corregirse: si el archivo no existe, puede probar otra ruta o decírselo a la persona. La segunda es que la API exige un resultado por cada pedido. Un pedido sin resultado hace que la llamada siguiente se rechace.

### El bucle: pedir, ejecutar, devolver

Esta es la pieza central de la versión. Hasta v003, cada mensaje de la persona era una llamada al modelo. Ahora puede ser varias: si el modelo pide herramientas, las ejecutamos, agregamos los resultados a la conversación y lo llamamos de nuevo. El bucle termina cuando el modelo responde sin pedir nada.

`agent.py`:

```python
    while True:
        message, usage, _ = send_message(model, system_prompt, messages, tools=TOOL_SCHEMAS)
        calls += 1
        # Una sola llamada sin el dato basta para que la suma deje de ser cierta.
        tokens = getattr(usage, "prompt_tokens", None)
        prompt_tokens = None if prompt_tokens is None or tokens is None else prompt_tokens + tokens

        tool_calls = getattr(message, "tool_calls", None)
        if not tool_calls:
            return message, calls, prompt_tokens
```

Si hay pedidos, guardamos primero el mensaje del modelo que los contiene y después un resultado por cada uno. El orden importa: cada resultado lleva el id del pedido al que responde, y la API espera encontrar el pedido antes que sus resultados.

`agent.py`:

```python
        messages.append(assistant_message(message))
        # El modelo puede pedir varias herramientas a la vez. Cada pedido tiene un id, y su
        # resultado lo lleva en "tool_call_id" para que el modelo sepa a cuál responde.
        for call in tool_calls:
            print(f"[herramienta: {call.function.name}({call.function.arguments})]")
            result = run_tool(call.function.name, call.function.arguments)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": result
                }
            )
```

El bucle no tiene un tope de pasos. Si el modelo pide herramientas una y otra vez, el agente lo sigue llamando. Lo dejamos así a propósito, y es parte de la limitación que resuelve v005.

El bucle va en su propio archivo para que `main.py` siga siendo el bucle del chat: lee lo que escribe la persona, decide si es un comando y guarda la sesión. Lo que pasa entre la pregunta y la respuesta ahora vive en `agent.py`.

### `send_message` devuelve el mensaje completo

En v003, `send_message` devolvía el texto de la respuesta. Con herramientas eso ya no alcanza: cuando el modelo pide una herramienta, el pedido viene en `tool_calls` y el texto puede venir vacío. Ahora devolvemos el mensaje completo, y `send_message` acepta la lista de herramientas.

`llm.py`:

```python
# Devuelve el mensaje y no solo su texto porque, cuando el modelo pide herramientas, el
# pedido viene en "tool_calls" y el texto puede venir vacío.
```

```python
    return choice.message, usage, getattr(choice, "finish_reason", None)
```

La compactación también llama a `send_message`, así que ahora toma el texto del mensaje.

`compaction.py`:

```python
        message, _, finish_reason = send_message(model, instructions, [{"role": "user", "content": request}], max_tokens=max_tokens)
        summary = message.content
```

El mensaje que devuelve litellm es un objeto, y la sesión se guarda en JSON. `assistant_message` lo convierte en un diccionario con lo que la API necesita para reconocer el pedido cuando lo reenviamos: el texto, que puede ser `None`, y por cada herramienta su id, nombre y argumentos.

### La memoria guarda los pedidos y los resultados

Para que el modelo sepa en el mensaje siguiente qué leyó y qué obtuvo, los pedidos y los resultados quedan en la memoria como cualquier otro mensaje. Un turno ahora puede verse así:

```text
user: ¿qué dice notas.txt?
assistant: (sin texto) pide read_file({"path": "notas.txt"})
tool: (contenido del archivo)
assistant: El archivo dice...
```

Esto trae dos tipos de mensaje nuevos a la sesión, y `load_memory` los tiene que aceptar al cargarla. La validación pasa a revisar cada mensaje según su rol.

`memory.py`:

```python
def is_valid_message(m):
    if not isinstance(m, dict):
        return False
    if m.get("role") == "tool":
        return isinstance(m.get("tool_call_id"), str) and isinstance(m.get("content"), str)
    if m.get("role") == "assistant" and "tool_calls" in m:
        return isinstance(m["tool_calls"], list) and bool(m["tool_calls"]) and isinstance(m.get("content"), (str, type(None)))
    return m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)
```

El formato del archivo sigue siendo el de v003, así que v004 abre sus sesiones tal cual.

La compactación no necesita cambiar dónde corta. Ya cortaba en mensajes `user`, y un pedido y sus resultados siempre quedan dentro del mismo turno, así que un corte nunca los separa.

`memory.py`:

```python
# Devuelve las posiciones donde empieza cada turno: un turno es un mensaje "user" y lo que
# le sigue hasta el próximo "user". Cortar ahí evita dejar una respuesta sin su pregunta, y
# también un resultado de herramienta sin su pedido, porque los dos quedan dentro del turno.
```

Lo que sí cambia es cómo se escribe la transcripción que se resume. Un pedido de herramienta puede no tener texto, y lo que el agente leyó es parte de lo que hay que recordar. `format_message` escribe cada pedido con su nombre y argumentos.

`compaction.py`:

```python
def format_message(m):
    if m.get("tool_calls"):
        calls = ", ".join(f"{c['function']['name']}({c['function']['arguments']})" for c in m["tool_calls"])
        text = f"{m['content']}\n" if m["content"] else ""
        return f"assistant: {text}[pide las herramientas: {calls}]"
    return f"{m['role']}: {m['content']}"
```

`/memoria` muestra los pedidos de la misma forma, porque su texto puede venir vacío.

La compactación sigue ocurriendo una vez por mensaje de la persona, antes del bucle. Lo que el bucle agrega dentro de un mismo mensaje no se compacta hasta el mensaje siguiente.

### Un turno que falla se quita completo

En v003, si la llamada fallaba, quitábamos el mensaje de la persona con `messages.pop()`. Ahora una falla puede llegar a mitad del bucle, cuando ya agregamos pedidos y resultados. Quitar solo el último mensaje dejaría la memoria con un pedido sin su respuesta final, o con un resultado suelto.

Por eso `main.py` recuerda dónde empieza el turno y, si algo falla, borra desde ahí. La posición se toma después de compactar, porque la compactación borra mensajes del principio.

`main.py`:

```python
            # Posición del mensaje del usuario, que es el último. Se toma después de compactar,
            # porque la compactación borra mensajes del principio y corre las posiciones.
            turn_start = len(messages) - 1
```

```python
            except Exception as e:
                # El error se muestra en pantalla pero no entra a la memoria: se quita el
                # mensaje del usuario junto con los pedidos de herramientas y sus resultados,
                # para poder reintentar sin duplicarlo y sin dejar un pedido sin respuesta.
                del messages[turn_start:]
```

Con una respuesta final vacía hacemos lo mismo. El archivo de la sesión, como antes, se guarda solo con el intercambio completo.

### Cuánto cuesta cada mensaje

Cada vuelta del bucle reenvía la conversación completa, con los resultados que se van sumando. Un mensaje que usa una herramienta cuesta al menos dos llamadas, y la segunda lleva el contenido del archivo. Por eso la línea que mostramos antes de cada respuesta ahora dice cuántas llamadas hizo el agente y suma los tokens de todas.

`main.py`:

```python
            sent_info = f"llamadas al modelo: {calls}, mensajes enviados: {len(messages)}"
```

## Cómo probarlo

Usamos las mismas variables de entorno de siempre (ver [Conectarse a un proveedor](../README.md#conectarse-a-un-proveedor)). Las rutas relativas que pida el modelo se resuelven desde la carpeta donde ejecutamos el agente, así que lo lanzamos desde la raíz del repositorio:

```bash
python lagent-v004/main.py pruebas
```

Repetimos primero la prueba de v003: "Me llamo Ana" y luego "¿Cómo me llamo?". El agente responde igual que antes, con una sola llamada:

```text
[llamadas al modelo: 1, mensajes enviados: 3, tokens enviados: T]
```

Ahora le pedimos algo que v003 no podía hacer: "¿Qué hora es? Y resume en una línea el archivo TODO.md". Deberíamos ver algo con esta forma, donde el texto y los números dependen del modelo:

```text
>>> ¿Qué hora es? Y resume en una línea el archivo TODO.md
[herramienta: current_time({})]
[herramienta: read_file({"path": "TODO.md"})]
[llamadas al modelo: 2, mensajes enviados: 8, tokens enviados: T]
Son las ... El archivo TODO.md es la hoja de ruta del proyecto...
```

Si pedimos un archivo que no existe, el error vuelve al modelo como resultado, el modelo lo cuenta en su respuesta y el chat sigue. Con `/memoria` vemos los pedidos y los resultados dentro de la memoria:

```text
- user: ¿Qué hora es? Y resume en una línea el archivo TODO.md
- assistant: [pide: current_time({}), read_file({"path": "TODO.md"})]
- tool: 2026-11-30T18:43:45-03:00
- tool: # TODO: LearningAgent ...
- assistant: Son las ...
```

## Lo que todavía falta

El agente ejecuta todo lo que el modelo pide, sin ningún límite:

- **Lee cualquier archivo.** `read_file` abre cualquier ruta que pueda leer el usuario que ejecuta el agente, también fuera del proyecto. El modelo decide qué ruta pedir, y un texto que lea puede contener instrucciones que lo lleven a pedir otra.
- **Devuelve resultados de cualquier tamaño.** Un archivo grande entra completo a la conversación, se reenvía en cada vuelta del bucle y puede superar el límite de contexto antes de que la compactación alcance a actuar.
- **El bucle no tiene tope.** Si el modelo pide herramientas una y otra vez, el agente lo sigue llamando, y cada vuelta se cobra. Solo lo detiene `Ctrl+C`.

Con dos herramientas que solo leen el daño es acotado, pero cualquier herramienta que agreguemos heredará estas tres puertas abiertas. Antes de sumar herramientas que escriban o ejecuten comandos, necesitamos poner límites, y eso es lo que hace v005 (ver la [hoja de ruta](../TODO.md#v005-guardrails)).

---

> **Arco 2: de chat a agente**, capítulo 1 de 4 · [Índice de la historia](../README.md#cómo-leer-esta-historia) · Anterior: [v003, compactación de memoria](../lagent-v003/README.md) · Siguiente: v005, guardrails (en preparación, ver la [hoja de ruta](../TODO.md#v005-guardrails))
