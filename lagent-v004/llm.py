# Comunicación con el modelo de lenguaje.

import os

import litellm  # Se usa para interactuar con muchos modelos de lenguaje de manera sencilla.

# Configuración: la clave de API y la URL base se leen de variables de entorno
# para no dejar datos sensibles escritos en el código.
API_KEY = os.environ.get("API_KEY")
BASE_URL = os.environ.get("BASE_URL")

# Función para enviar la conversación al modelo de lenguaje y obtener una respuesta.
# Recibe el modelo, el prompt de sistema (instrucciones para el modelo), el historial de
# mensajes y, si hace falta, un tope de tokens para la respuesta y las herramientas que
# el modelo puede pedir.
# Devuelve el mensaje completo del modelo, el uso de tokens (que puede ser None) y el motivo
# por el que terminó ("length" significa que se cortó al llegar al tope. También puede ser None).
# Devuelve el mensaje y no solo su texto porque, cuando el modelo pide herramientas, el
# pedido viene en "tool_calls" y el texto puede venir vacío.
# Si algo falla (red, clave inválida, etc.) lanza la excepción: quien la llama decide
# qué hacer, así un error nunca se confunde con una respuesta del modelo.
def send_message(model, system_prompt, messages, max_tokens=None, tools=None):
    response = litellm.completion(
        model=model,
        # La conversación es una lista de mensajes, cada uno con un rol:
        # "system" para las instrucciones, "user" para lo que escribe la persona,
        # "assistant" para lo que respondió el modelo y "tool" para el resultado de una
        # herramienta. El prompt de sistema va siempre primero y no se guarda en el historial.
        messages=[
            {
                "role": "system",
                "content": system_prompt
            }
            ] + messages,
        max_tokens=max_tokens,
        tools=tools,
        api_key=API_KEY,
        api_base=BASE_URL,
    )
    # "usage" informa los tokens enviados y puede venir vacío según el proveedor o el proxy.
    usage = getattr(response, "usage", None)
    # La respuesta trae una lista de opciones ("choices") y se toma la primera.
    choice = response.choices[0]  # type: ignore
    return choice.message, usage, getattr(choice, "finish_reason", None)

# Convierte el mensaje del modelo que pide herramientas en un diccionario simple, para
# guardarlo en la memoria y en el archivo de la sesión.
# Se copian solo los campos que la API necesita para reconocer el pedido cuando se
# reenvía: el texto (que puede ser None) y, por cada herramienta, su id, nombre y argumentos.
def assistant_message(message):
    return {
        "role": "assistant",
        "content": message.content,
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.function.name,
                    "arguments": call.function.arguments
                }
            }
            for call in message.tool_calls
        ]
    }

# Estima los tokens que ocuparía una conversación, sin llamar al modelo.
# Es una estimación local: sirve también con proveedores que no informan el uso de tokens,
# pero difiere de lo que cobra el proveedor.
def count_tokens(model, system_prompt, messages):
    return litellm.token_counter(
        model=model,
        messages=[
            {
                "role": "system",
                "content": system_prompt
            }
            ] + messages,
    )
