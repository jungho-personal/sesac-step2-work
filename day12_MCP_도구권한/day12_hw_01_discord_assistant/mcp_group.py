"""mcp.json 에 적은 MCP 서버들을 ClientGroup 으로 묶습니다. 테스트 파일과 그래프가 가져와 씁니다.

묶으면 도구 이름 앞에 서버 이름이 붙습니다(assistant_search_stories, discord_discord_read_messages).
디스코드 봇 토큰은 mcp.json 에 적지 않습니다. 저장소 맨 위 .env 의 DISCORD_TOKEN 을 읽어 디스코드 서버의 환경 변수로만 넘깁니다.
"""

import json
import os
from pathlib import Path

from dotenv import dotenv_values
from fastmcp import Client
from fastmcp.client.group import ClientGroup
from fastmcp.client.transports import StdioTransport

HERE = Path(__file__).resolve().parent  # 이 과제 폴더. 실행한 위치가 아니라 이 파일 위치를 기준으로 삼습니다
LOG_FILE = HERE / "mcp_server.log"  # 서버들이 표준 오류에 쓰는 기록을 모으는 파일
TOKEN_SERVERS = {"discord": "DISCORD_TOKEN"}  # 서버 이름: .env 에서 읽어 그 서버에만 넘길 키 이름


def load_env():
    """이 폴더에서 위로 올라가며 .env 와 pyproject.toml 이 함께 있는 저장소 맨 위 폴더를 찾아 그 .env 를 환경 변수로 둡니다."""
    folders = [HERE, *HERE.parents]
    tops = [folder for folder in folders if (folder / ".env").is_file() and (folder / "pyproject.toml").is_file()]
    nearest = [folder for folder in folders if (folder / ".env").is_file()]
    for folder in (tops or nearest)[:1]:
        for key, value in dotenv_values(folder / ".env").items():
            if value:  # 빈 값은 쓰지 않습니다
                os.environ[key] = value


def server_transport(name, extra_env=None):
    """mcp.json 에 적은 서버 설정으로 stdio 연결을 만듭니다. extra_env 로 환경 변수를 더할 수 있습니다(테스트의 새 DB 경로 등)."""
    config = json.loads((HERE / "mcp.json").read_text(encoding="utf-8"))["mcpServers"][name]  # command, args, env
    env = {**config.get("env", {}), **(extra_env or {})}
    if name in TOKEN_SERVERS:  # 토큰은 mcp.json 이 아니라 .env 에서 읽어 넣습니다
        env[TOKEN_SERVERS[name]] = os.environ[TOKEN_SERVERS[name]]
    return StdioTransport(command=config["command"], args=config["args"], env=env,
                          cwd=str(HERE),  # args 의 상대 경로(assistant_server.py)를 이 폴더 기준으로 찾습니다
                          log_file=LOG_FILE)


def make_group(extra_env=None):
    """mcp.json 의 서버를 모두 묶은 ClientGroup 을 만듭니다. extra_env 는 서버 이름: 더할 환경 변수 꼴입니다."""
    load_env()
    names = json.loads((HERE / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    return ClientGroup({name: Client(server_transport(name, (extra_env or {}).get(name)), timeout=300)  # timeout: 요청 하나를 기다리는 최대 시간(초)
                        for name in names})
