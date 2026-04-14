# from mcp.client.stdio import StdioClient, StdioServerParameters
# # from mcp.client.fastmcp import FastMCPClient
# from mcp.client import Client
# server_params = StdioServerParameters(
#     command="python",
#     args=["mcp_server/server.py"]
# )

# def call_tool(tool_name: str, arguments: dict):
#     with StdioClient(server_params) as client:
#         result = client.call_tool(tool_name, arguments)
#         return result


import json
import sys

from mcp.client.stdio import stdio_client, StdioServerParameters


server_params = StdioServerParameters(
    command=sys.executable,
    args=["-m", "mcp_server.server"],
)


def _normalize_tool_result(result):
    if result.structuredContent is not None:
        return result.structuredContent

    for item in result.content:
        text = getattr(item, "text", None)
        if not text:
            continue

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"text": text}

    return {}


async def call_tool(tool_name: str, arguments: dict):
    async with stdio_client(server_params) as (read, write):
        from mcp.client.session import ClientSession

        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)
            return _normalize_tool_result(result)


# def call_tool(tool_name: str, arguments: dict):
#     return asyncio.run(call_tool_async(tool_name, arguments))
