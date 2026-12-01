# Herramientas del agente: lo que el modelo puede pedir que se ejecute, y cómo se ejecuta.

import json
from datetime import datetime

# Lee un archivo de texto y devuelve su contenido.
# La ruta relativa se resuelve desde la carpeta donde se ejecuta el agente, que es donde
# está trabajando la persona. En esta versión no hay ningún límite: puede leer cualquier
# archivo que pueda leer el usuario, y lo devuelve completo.
def read_file(path):
    with open(path, encoding="utf-8") as f:
        return f.read()

# Devuelve la fecha y hora local con la zona horaria. El modelo no sabe qué hora es:
# solo conoce lo que vio al entrenarse y lo que recibe en la conversación.
def current_time():
    return datetime.now().astimezone().isoformat(timespec="seconds")

# Descripción de cada herramienta para el modelo, en el formato de litellm (el de OpenAI).
# El modelo solo ve esto: el nombre, para qué sirve y qué argumentos recibe, como un
# esquema JSON. Por eso la descripción dice cuándo conviene usarla.
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Lee un archivo de texto y devuelve su contenido completo. Úsala cuando la persona pregunte por el contenido de un archivo.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Ruta del archivo, absoluta o relativa a la carpeta donde se ejecuta el agente."
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "current_time",
            "description": "Devuelve la fecha y hora local actual, con la zona horaria. Úsala cuando la respuesta dependa de la fecha o la hora.",
            "parameters": {
                "type": "object",
                "properties": {}
            }
        }
    }
]

# Relaciona cada nombre que conoce el modelo con la función que lo ejecuta.
TOOL_FUNCTIONS = {
    "read_file": read_file,
    "current_time": current_time,
}

# Ejecuta la herramienta que pidió el modelo y devuelve el resultado como texto.
# Recibe el nombre y los argumentos tal como los escribió el modelo, un texto JSON.
# Los errores se devuelven como resultado en vez de lanzarse: un archivo que no existe o
# unos argumentos mal escritos son información para el modelo, que puede corregirse y
# volver a intentar. Además, cada pedido del modelo necesita su resultado, o la próxima
# llamada a la API se rechaza.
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
