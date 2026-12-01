# Bucle del agente: llama al modelo, ejecuta las herramientas que pide y vuelve a llamarlo
# con los resultados, hasta que responde con texto.

from llm import assistant_message, send_message
from tools import TOOL_SCHEMAS, run_tool

# Responde al último mensaje del usuario, que ya está al final de "messages".
# Cada vez que el modelo pide herramientas, se agregan a "messages" su pedido y un
# resultado por cada herramienta, en ese orden, y se vuelve a llamar al modelo con todo.
# La lista se modifica en el lugar, porque es la misma memoria que guarda main.py.
# Devuelve el mensaje final del modelo (el que ya no pide herramientas), cuántas llamadas
# hizo y la suma de los tokens enviados, o None si alguna llamada no los informó.
# Si una llamada falla, lanza la excepción y deja en "messages" lo que alcanzó a agregar:
# main.py lo quita completo.
# El bucle no tiene un tope de pasos: termina solo cuando el modelo responde sin pedir
# herramientas.
def run_turn(model, system_prompt, messages):
    calls = 0
    prompt_tokens = 0
    while True:
        message, usage, _ = send_message(model, system_prompt, messages, tools=TOOL_SCHEMAS)
        calls += 1
        # Una sola llamada sin el dato basta para que la suma deje de ser cierta.
        tokens = getattr(usage, "prompt_tokens", None)
        prompt_tokens = None if prompt_tokens is None or tokens is None else prompt_tokens + tokens

        tool_calls = getattr(message, "tool_calls", None)
        if not tool_calls:
            return message, calls, prompt_tokens

        # El modelo puede acompañar el pedido con un texto, por ejemplo "voy a leer el archivo".
        if message.content:
            print(message.content)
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
