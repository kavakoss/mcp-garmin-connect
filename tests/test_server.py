import asyncio

from mcp_garmin_connect.annotations import TOOL_ANNOTATIONS
from mcp_garmin_connect.prompts import PROMPT_SPECS
from mcp_garmin_connect.server import INSTRUCTIONS, create_server, list_capabilities
from mcp_garmin_connect.tools import TOOL_SPECS


def test_create_server() -> None:
    assert create_server() is not None


def test_list_capabilities() -> None:
    capabilities = list_capabilities()
    # Assert against the registry instead of a magic number, so adding a tool does
    # not require editing this test.
    assert len(capabilities["tools"]) == len(TOOL_SPECS)
    assert len(capabilities["prompts"]) == 4


def test_every_tool_has_annotations_and_no_entry_is_stale() -> None:
    assert set(TOOL_ANNOTATIONS) == {spec.name for spec in TOOL_SPECS}


def test_registered_tools_carry_title_and_hints() -> None:
    tools = {tool.name: tool for tool in asyncio.run(create_server().list_tools())}
    assert set(tools) == {spec.name for spec in TOOL_SPECS}

    titles = [tool.title for tool in tools.values()]
    assert all(titles)
    assert len(set(titles)) == len(titles)

    for name, tool in tools.items():
        assert tool.annotations is not None
        assert tool.annotations.title == tool.title
        assert tool.annotations.openWorldHint is True
        assert tool.annotations.readOnlyHint is (name != "download_activity_file")

    # The download replaces whatever already exists at the path it is given.
    assert tools["download_activity_file"].annotations.destructiveHint is True


def test_prompts_take_no_arguments_and_serve_their_template() -> None:
    server = create_server()
    prompts = {prompt.name: prompt for prompt in asyncio.run(server.list_prompts())}
    for spec in PROMPT_SPECS:
        assert not prompts[spec.name].arguments
        served = asyncio.run(server.get_prompt(spec.name))
        assert [message.content.text for message in served.messages] == [spec.template]


def test_instructions_reach_the_client_and_name_real_tools() -> None:
    assert create_server().instructions == INSTRUCTIONS
    assert "newest-first" in INSTRUCTIONS
    assert "null means the value is not available, not zero" in INSTRUCTIONS
    words = set(INSTRUCTIONS.replace(",", " ").replace(".", " ").replace(":", " ").split())
    mentioned = {word for word in words if word.startswith(("get_", "download_"))}
    assert mentioned <= {spec.name for spec in TOOL_SPECS}
