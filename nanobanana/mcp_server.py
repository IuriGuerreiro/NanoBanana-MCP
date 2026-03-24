"""MCP server entrypoint for NanoBanana."""

from __future__ import annotations

from .app import AppService, create_app_service


def build_server(app_service: AppService):
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("nanobanana")

    @mcp.tool(description="Generate Gemini images using the saved NanoBanana session. Requires a valid Google Gemini login.")
    async def generate_image(
        prompt: str,
        output_dir: str | None = None,
        model: str | None = None,
        tool: str | None = None,
        headless: bool | None = None,
        debug: bool | None = None,
    ) -> dict:
        request = {"prompt": prompt}
        if output_dir is not None:
            request["output_dir"] = output_dir
        if model is not None:
            request["model"] = model
        if tool is not None:
            request["tool"] = tool
        if headless is not None:
            request["headless"] = headless
        if debug is not None:
            request["debug"] = debug
        return await app_service.generate_image(request)

    @mcp.tool(description="Open a visible browser window so a human can log into Google Gemini and save the session.")
    async def login(force: bool = True) -> dict:
        return await app_service.login(force=force, headless=False)

    return mcp


def run_server(
    *,
    settings_path: str | None = None,
    output_dir: str | None = None,
    model: str | None = None,
    tool: str | None | object = ...,
    headless: bool | None = None,
    debug: bool | None = None,
) -> None:
    app_service = create_app_service(
        settings_path=settings_path,
        output_dir=output_dir,
        model=model,
        tool=tool,
        headless=headless,
        debug=debug,
    )
    server = build_server(app_service)
    server.run(transport="stdio")

