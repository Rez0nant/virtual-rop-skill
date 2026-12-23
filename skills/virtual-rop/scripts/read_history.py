"""List authorized group sessions or read one via the remote stdio MCP server."""
import argparse
import asyncio
import json
import os

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list", action="store_true", help="List available group sessions")
    mode.add_argument("--session", type=int, help="Read a listed session ID")
    args = parser.parse_args()
    target = os.environ.get("VIRTUAL_ROP_SSH_TARGET", "").strip()
    remote = os.environ.get("VIRTUAL_ROP_REMOTE_COMMAND", "").strip()
    if not target or target.startswith("-") or not remote:
        parser.error("Set VIRTUAL_ROP_SSH_TARGET and VIRTUAL_ROP_REMOTE_COMMAND; see repository README")
    params = StdioServerParameters(command="ssh", args=["-o", "BatchMode=yes", "-o", "ConnectTimeout=10", target, remote], env=dict(os.environ))
    pages = []
    seen = set()
    cursor = {}
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            if args.list:
                sessions = []
                offset = 0
                while True:
                    response = await session.call_tool("list_group_sessions", {"offset": offset})
                    if response.isError:
                        raise RuntimeError("MCP group list request failed")
                    page = response.structuredContent or json.loads(response.content[0].text)
                    sessions.extend(page["sessions"])
                    next_offset = page.get("nextOffset")
                    if next_offset is None:
                        break
                    if not isinstance(next_offset, int) or next_offset <= offset:
                        raise RuntimeError("Invalid session pagination")
                    offset = next_offset
                for item in sessions:
                    item["chatName"] = None
                    try:
                        detail = await session.call_tool("get_group_history", {"session_id": item["id"]})
                        if detail.isError:
                            continue
                        page = detail.structuredContent or json.loads(detail.content[0].text)
                        chat_id = str(item["chatId"])
                        if str(page.get("sessionId")) != str(item["id"]) or str(page.get("chatId")) != chat_id:
                            continue
                        chat = page.get("chat", {}).get(chat_id, {})
                        name = chat.get("name")
                        if str(chat.get("id")) == chat_id and isinstance(name, str) and name.strip():
                            item["chatName"] = name.strip()
                    except (AttributeError, KeyError, TypeError, ValueError, IndexError):
                        continue
                print(json.dumps({"sessions": sessions}, ensure_ascii=True))
                return
            while True:
                response = await session.call_tool("get_group_history", {"session_id": args.session, **cursor})
                if response.isError:
                    raise RuntimeError("MCP history request failed")
                page = response.structuredContent or json.loads(response.content[0].text)
                if str(page.get("sessionId")) != str(args.session) or not page.get("chatId"):
                    raise RuntimeError("Unexpected session or chat")
                if pages and str(page.get("chatId")) != str(pages[0].get("chatId")):
                    raise RuntimeError("Chat changed across pages")
                pages.append(page)
                if not page.get("hasNextPage"):
                    break
                next_id, next_date = page.get("nextId"), page.get("nextDate")
                key = (next_id, next_date)
                if not next_id or not next_date or key in seen:
                    raise RuntimeError("Missing or repeated pagination cursor")
                seen.add(key)
                cursor = {"last_id": next_id, "last_date": next_date}
    print(json.dumps({"sessionId": args.session, "chatId": pages[0]["chatId"], "pages": pages}, ensure_ascii=True))


if __name__ == "__main__":
    asyncio.run(main())
