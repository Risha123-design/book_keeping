from mcp.server.fastmcp import fastMCP

app=fastMCP("book_keeping")
@app.tool()
@app.resource()
@app.prompt()