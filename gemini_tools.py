
from google.genai import types


def convert_mcp_tools_to_gemini(mcp_tools):

    declarations = []

    for tool in mcp_tools:

        schema = tool.inputSchema

        declaration = types.FunctionDeclaration(
            name=tool.name,
            description=tool.description,
            parameters_json_schema=schema,
            behavior=types.Behavior.BLOCKING
        )

        declarations.append(declaration)

    return [
        types.Tool(function_declarations=declarations)
    ]
