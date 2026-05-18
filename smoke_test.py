from __future__ import annotations

from main import agent_chat
from models import AgentChatRequest


def ask(message: str) -> None:
    res = agent_chat(AgentChatRequest(customer_id="demo_user", message=message))
    print(f"> {message}")
    print(f"intent: {res['intent']}")
    print(f"reply: {res['reply']}")
    print()


if __name__ == "__main__":
    ask("帮我加入牛奶")
    ask("再加一个薯片")
    ask("购物车里有什么")
    ask("推荐一个饮料")
    ask("我在E区，牛奶在哪里")
    ask("现在结账")
    ask("我今天花了多少钱")
