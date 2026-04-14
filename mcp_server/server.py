from mcp_server.app import mcp
import mcp_server.tools.asr
import mcp_server.tools.intent
import mcp_server.tools.confirm

def main():
    mcp.run(transport="stdio")

if __name__ == "__main__":
    main()
